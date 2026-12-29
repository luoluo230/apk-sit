"""Report APIs service."""

from __future__ import annotations

import csv as csv_module
import io
import uuid
from datetime import datetime
from typing import Any, Dict, Tuple

from flask import send_file

from repositories.admin import reports_repo
from services.admin.report_scope import ReportScope
from data.projects import can_view_project, has_project


def template_scope(item, catalogue=None):
    config = item.get("config")
    nested = config.get("project_id") if isinstance(config, dict) else ""
    top = str(item.get("project_id") or "").strip()
    nested = str(nested or "").strip()
    if top and nested and top != nested:
        return None
    project_id = top or nested
    if not project_id:
        return ""
    exists = project_id in catalogue if catalogue is not None else has_project(project_id)
    return project_id if exists else None


def create_template(username: str, data: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    if (not isinstance(data, dict) or not isinstance(data.get("name", ""), str)
            or not isinstance(data.get("description", ""), str) or not isinstance(data.get("config", {}), dict)
            or not isinstance(data.get("project_id", ""), str)
            or not isinstance(data.get("config", {}).get("project_id", ""), str)):
        return {"error": "请检查模板名称、说明和项目"}, 400
    name = data.get("name", "").strip()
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


def _compute_gate_pass_rate(scope):
    from services.build_history_service import _load_records, _resolve_build_status

    records = [r for r in _load_records() if scope.allows(r.get("project_id"))][-80:]
    cache: dict = {}
    passed = total = 0
    for rec in records:
        status = str(_resolve_build_status(rec, cache).get("result") or "").upper()
        if status not in {"SUCCESS", "FAILURE", "ABORTED", "UNSTABLE"}:
            continue
        total += 1
        if status == "SUCCESS":
            passed += 1
    return round(passed / total, 3) if total else None


def _compute_cluster_health(scope):
    from services.ops.heartbeat_samples import current_heartbeat
    try:
        from services.ops.storage import _load_agent_registry_v2

        reg = _load_agent_registry_v2()
        total = online = 0
        for key, row in (reg or {}).items():
            if not isinstance(row, dict) or not scope.allows(row.get("project_id")):
                continue
            total += 1
            if current_heartbeat(row.get("project_id"), row.get("env_key"), row.get("agent_id") or key):
                online += 1
        return online, total
    except Exception:
        return None, None


def dashboard_catalog(username: str, project_id="") -> Tuple[Dict[str, Any], int]:
    scope = ReportScope(username, project_id)
    download_total = sum(scope.stats(reports_repo.download_stats_items()).values())
    gate_pass_rate = _compute_gate_pass_rate(scope)
    cluster_online, cluster_total = _compute_cluster_health(scope)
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
            "project_id": sorted(scope.visible),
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
    scope = ReportScope(username, template_project_id)
    stats = scope.stats(reports_repo.download_stats_items())

    buf = io.StringIO()
    w = csv_module.writer(buf)
    w.writerow(["文件名", "项目", "版本", "下载次数", "统计时间"])

    for fname, count in sorted(stats.items(), key=lambda x: -x[1]):
        w.writerow([fname, scope.project(fname) or "未归属", reports_repo.parse_version(fname), count, datetime.now().strftime("%Y-%m-%d %H:%M")])

    buf.write("\n下载事件明细（最近）\n")
    w.writerow(["日期", "文件名", "来源", "IP"])
    for e in list(scope.events(reports_repo.load_events()))[-5000:]:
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
