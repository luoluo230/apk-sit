"""Report APIs service."""

from __future__ import annotations

import csv as csv_module
import io
import uuid
from datetime import datetime
from typing import Any, Dict, Tuple

from flask import send_file

from repositories.admin import reports_repo, users_repo
from data.projects import can_view_project, has_project


def template_scope(item):
    config = item.get("config")
    nested = config.get("project_id") if isinstance(config, dict) else ""
    top = str(item.get("project_id") or "").strip()
    nested = str(nested or "").strip()
    if top and nested and top != nested:
        return None
    project_id = top or nested
    return project_id if not project_id or has_project(project_id) else None


def create_template(username: str, data: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    name = (data.get("name") or "").strip()
    if not name:
        return {"error": "模板名称不能为空"}, 400

    project_id = template_scope(data)
    if project_id is None:
        return {"error": "项目无效，请重新选择"}, 400
    if project_id and not can_view_project(project_id, username):
        return {"error": "无权查看该项目"}, 403
    config = dict(data["config"]) if isinstance(data.get("config"), dict) else {}
    if project_id:
        config["project_id"] = project_id

    tid = uuid.uuid4().hex[:16]
    reports_repo.append_template(
        {
            "id": tid,
            "name": name,
            "description": (data.get("description") or "").strip(),
            "project_id": project_id,
            "config": config,
            "created_by": username,
            "created_at": datetime.now().isoformat(),
        }
    )
    reports_repo.audit("report_template_create", name)
    return {"success": True, "id": tid}, 200


def _compute_gate_pass_rate() -> float:
    from services.build_history_service import _load_records, _resolve_build_status

    records = _load_records()[-80:]
    if not records:
        return 1.0
    cache: dict = {}
    passed = total = 0
    for rec in records:
        status = str(_resolve_build_status(rec, cache).get("result") or "").upper()
        if status not in {"SUCCESS", "FAILURE", "ABORTED", "UNSTABLE"}:
            continue
        total += 1
        if status == "SUCCESS":
            passed += 1
    return round(passed / total, 3) if total else 1.0


def _compute_cluster_health() -> tuple[int, int]:
    try:
        from services.ops.storage import _load_agent_registry_v2

        reg = _load_agent_registry_v2()
        total = online = 0
        for row in (reg or {}).values():
            if not isinstance(row, dict):
                continue
            total += 1
            st = str(row.get("effective_status") or row.get("status") or "").upper()
            if st in ("ONLINE", "RUNNING", "READY"):
                online += 1
        return online, total
    except Exception:
        return 0, 0


def dashboard_catalog(username: str) -> Tuple[Dict[str, Any], int]:
    """§11.3 dashboard: draggable cards, chart types, filters, scheduled email."""
    from repositories.admin import reports_repo

    download_total = sum(count for _, count in reports_repo.download_stats_items())
    gate_pass_rate = _compute_gate_pass_rate()
    cluster_online, cluster_total = _compute_cluster_health()
    cards = [
        {
            "id": "downloads",
            "title": "下载统计",
            "chart": "bar",
            "metric": "download_count",
            "layout": {"x": 0, "y": 0, "w": 4, "h": 2},
            "series": [{"label": "total", "value": download_total}],
        },
        {
            "id": "gates",
            "title": "门禁通过率",
            "chart": "line",
            "metric": "gate_pass_rate",
            "layout": {"x": 4, "y": 0, "w": 4, "h": 2},
            "series": [{"label": "pass_rate", "value": gate_pass_rate}],
        },
        {
            "id": "cluster",
            "title": "集群健康",
            "chart": "stat",
            "metric": "cluster_health_passing",
            "layout": {"x": 8, "y": 0, "w": 4, "h": 2},
            "series": [{"label": "passing", "value": cluster_online}, {"label": "total", "value": cluster_total}],
        },
        {
            "id": "heatmap",
            "title": "下载热力",
            "chart": "heatmap",
            "metric": "download_heatmap",
            "layout": {"x": 0, "y": 2, "w": 12, "h": 3},
            "series": [],
        },
    ]
    return {
        "ok": True,
        "cards": cards,
        "filters": {
            "time_range": ["7d", "30d", "90d"],
            "project_id": [],
            "channel": [],
        },
        "schedule": {
            "email_enabled": True,
            "cron": "0 8 * * 1",
            "recipients": [username],
        },
    }, 200


def run_template(username: str, template_id: str):
    tpl = reports_repo.find_template(template_id)
    if not tpl:
        return "模板不存在", 404

    template_project_id = template_scope(tpl)
    if template_project_id is None:
        return "报表项目已失效，请重新选择", 409
    if template_project_id and not can_view_project(template_project_id, username):
        return "无权查看该项目", 403
    admin = (users_repo.get_user(username) or {}).get("role") in ("admin", "super_admin")
    visibility = {}

    def includes(filename):
        project = reports_repo.parse_project(filename)
        if project not in visibility:
            pid = reports_repo.resolve_project(project)
            if template_project_id:
                visibility[project] = pid == template_project_id
            else:
                visibility[project] = admin or (bool(pid) and can_view_project(pid, username))
        return visibility[project]

    buf = io.StringIO()
    w = csv_module.writer(buf)
    w.writerow(["文件名", "项目", "版本", "下载次数", "统计时间"])

    for fname, count in sorted(reports_repo.download_stats_items(), key=lambda x: -x[1]):
        if not includes(fname):
            continue
        w.writerow([fname, reports_repo.parse_project(fname), reports_repo.parse_version(fname), count, datetime.now().strftime("%Y-%m-%d %H:%M")])

    buf.write("\n下载事件明细（最近）\n")
    w.writerow(["日期", "文件名", "来源", "IP"])
    for e in reports_repo.load_events()[-5000:]:
        if not includes(e.get("filename", "")):
            continue
        w.writerow([e.get("date", ""), e.get("filename", ""), e.get("source", ""), e.get("ip", "")])

    bin_buf = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
    bin_buf.seek(0)

    reports_repo.append_export_record(
        {
            "user": username,
            "template_id": template_id,
            "template_name": tpl.get("name", ""),
            "project_id": template_project_id,
            "params": tpl.get("config", {}),
            "exported_at": datetime.now().isoformat(),
            "format": "csv",
        }
    )
    reports_repo.audit("report_export", tpl.get("name", ""))

    fn = "report_%s_%s.csv" % (template_id[:8], datetime.now().strftime("%Y%m%d_%H%M"))
    return send_file(bin_buf, as_attachment=True, download_name=fn, mimetype="text/csv")
