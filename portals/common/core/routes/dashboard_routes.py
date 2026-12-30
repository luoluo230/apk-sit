# -*- coding: utf-8 -*-
"""数据分析：下载趋势、版本/来源/地域与导出。"""

import csv
import io
import json
import os
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta
from urllib.parse import quote as url_quote

from flask import Blueprint, Response, abort, jsonify, render_template, request, session

from data._store import DOWNLOAD_EVENTS_MAX_DAYS

from models.data import (
    download_stats,
    extract_version_from_filename,
    iter_package_files,
    load_download_events,
)
from services.authz import admin_required
from services.admin.report_scope import ReportScope

bp = Blueprint("dashboard_routes", __name__, url_prefix="")

_region_cache = {}


def _ip_to_country(ip):
    if not ip or ip in ("127.0.0.1", "localhost"):
        return "本地"
    if ip not in _region_cache:
        try:
            req = urllib.request.Request(
                "http://ip-api.com/json/" + ip + "?fields=country",
                headers={"User-Agent": "APK-Site/1.0"},
            )
            with urllib.request.urlopen(req, timeout=2) as response:
                data = json.loads(response.read().decode())
                _region_cache[ip] = data.get("country", "未知")
        except Exception:
            _region_cache[ip] = "未知"
    return _region_cache[ip]


def _scope():
    if len(request.args.getlist("project")) > 1:
        abort(400, "请只选择一个项目")
    return ReportScope(session["user"], request.args.get("project"))


def _events():
    return _scope().events(load_download_events())


def _oldest_event_date():
    return (datetime.now().date() - timedelta(days=DOWNLOAD_EVENTS_MAX_DAYS)).isoformat()


def _interval_events(scope, start, end):
    rows = scope.events(load_download_events())
    return (event for event in rows if start <= (event.get("date") or "")[:10] <= end)


def _filtered_events(scope):
    if "from" not in request.args and "to" not in request.args:
        return scope.events(load_download_events())
    _, _, start, end = _parse_date_range()
    return _interval_events(scope, start, end)


def _parse_date_range():
    if any(len(request.args.getlist(key)) > 1 for key in ("from", "to")):
        abort(400, "请只选择一组起止日期")
    now = datetime.now()
    from_date = (request.args.get("from") or "").strip()
    to_date = (request.args.get("to") or "").strip()
    if not to_date:
        to_date = now.strftime("%Y-%m-%d")
    if not from_date:
        from_date = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    try:
        from_d = datetime.strptime(from_date, "%Y-%m-%d").date()
        to_d = datetime.strptime(to_date, "%Y-%m-%d").date()
    except ValueError:
        abort(400, "请选择有效的起止日期")
    if from_d > to_d:
        from_d, to_d = to_d, from_d
        from_date, to_date = from_d.strftime("%Y-%m-%d"), to_d.strftime("%Y-%m-%d")
    return from_d, to_d, from_d.isoformat(), to_d.isoformat()


@bp.route("/api/analytics/downloads-by-date")
@admin_required("dashboard")
def api_downloads_by_date():
    scope = _scope()
    project = scope.selected
    from_d, to_d, from_date, to_date = _parse_date_range()
    group_by = (request.args.get("group_by") or "day").strip().lower()
    if group_by not in ("day", "week"):
        group_by = "day"
    if not project:
        return jsonify({"error": "missing project"}), 400

    buckets = {}
    if group_by == "week":
        current = from_d - timedelta(days=from_d.weekday())
        while current <= to_d:
            buckets[current.strftime("%Y-%m-%d")] = 0
            current += timedelta(days=7)
    else:
        current = from_d
        while current <= to_d:
            buckets[current.strftime("%Y-%m-%d")] = 0
            current += timedelta(days=1)

    for event in scope.events(load_download_events()):
        date_str = event.get("date") or ""
        try:
            event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        if not (from_d <= event_date <= to_d):
            continue
        key = date_str
        if group_by == "week":
            key = (event_date - timedelta(days=event_date.weekday())).strftime("%Y-%m-%d")
        if key in buckets:
            buckets[key] += 1

    labels = sorted(buckets.keys())
    return jsonify({"labels": labels, "data": [buckets[label] for label in labels]})


@bp.route("/api/analytics/trends")
@admin_required("dashboard")
def api_trends():
    events = _events()
    today = datetime.now().date()
    week_counts = {}
    for index in range(8):
        week_start = today - timedelta(days=today.weekday() + index * 7)
        week_counts[week_start.strftime("%Y-%m-%d")] = 0
    for event in events:
        date_str = event.get("date")
        if not date_str:
            continue
        try:
            event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        week_start = event_date - timedelta(days=event_date.weekday())
        key = week_start.strftime("%Y-%m-%d")
        if key in week_counts:
            week_counts[key] += 1
    labels = sorted(week_counts.keys(), reverse=True)[:8]
    labels.reverse()
    data = [week_counts[key] for key in labels]
    this_week = data[-1] if data else 0
    last_week = data[-2] if len(data) >= 2 else 0
    wow = round((this_week - last_week) / last_week * 100, 1) if last_week else None
    return jsonify(
        {
            "labels": labels,
            "data": data,
            "this_week": this_week,
            "last_week": last_week,
            "week_over_week_pct": wow,
        }
    )


@bp.route("/api/analytics/version-stats")
@admin_required("dashboard")
def api_version_stats():
    by_project_version = defaultdict(lambda: {"downloads": 0})
    scope = _scope()
    for filename, count in scope.stats(download_stats.items()).items():
        project = (scope.project(filename) or "未归属")
        version = extract_version_from_filename(filename) or "未知"
        by_project_version[(project, version)]["downloads"] += count
    items = [
        {"project": project, "version": version, "downloads": data["downloads"]}
        for (project, version), data in by_project_version.items()
    ]
    total = sum(item["downloads"] for item in items)
    for item in items:
        item["pct"] = round(item["downloads"] / total * 100, 1) if total else 0
    items.sort(key=lambda item: (-item["downloads"], item["project"], item["version"]))
    return jsonify({"items": items, "total_downloads": total})


@bp.route("/api/analytics/source-stats")
@admin_required("dashboard")
def api_source_stats():
    counts = {"site": 0, "qr": 0, "direct": 0}
    for event in _filtered_events(_scope()):
        source = (event.get("source") or "site").strip().lower()
        key = source if source in ("site", "qr", "direct") else "other"
        counts[key] = counts.get(key, 0) + 1
    total = sum(counts.values())
    items = [
        {
            "label": "站内",
            "count": counts.get("site", 0),
            "pct": round(counts.get("site", 0) / total * 100, 1) if total else 0,
        },
        {
            "label": "扫码",
            "count": counts.get("qr", 0),
            "pct": round(counts.get("qr", 0) / total * 100, 1) if total else 0,
        },
        {
            "label": "直链",
            "count": counts.get("direct", 0),
            "pct": round(counts.get("direct", 0) / total * 100, 1) if total else 0,
        },
    ]
    if counts.get("other"):
        items.append({"label": "其他", "count": counts["other"], "pct": round(counts["other"] / total * 100, 1)})
    return jsonify({"items": items, "total": total})


@bp.route("/api/analytics/region-stats")
@admin_required("dashboard")
def api_region_stats():
    cutoff = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
    by_country = defaultdict(int)
    for event in _events():
        if (event.get("date") or "") < cutoff:
            continue
        ip = (event.get("ip") or "").strip()
        if ip:
            by_country[_ip_to_country(ip)] += 1
    items = [{"country": country, "count": count} for country, count in sorted(by_country.items(), key=lambda item: -item[1])]
    return jsonify({"items": items})


@bp.route("/api/analytics/retention")
@admin_required("dashboard")
def api_retention():
    scope = _scope()
    total = identified = 0
    ips = set()
    for event in _filtered_events(scope):
        total += 1
        ip = (event.get("ip") or "").strip()
        if ip:
            identified += 1
            ips.add(ip)
    distinct = len(ips)
    avg = round(identified / distinct, 1) if distinct else None
    return jsonify(
        {
            "total_downloads": total,
            "distinct_ips": distinct,
            "downloads_with_ip": identified,
            "avg_per_ip": avg,
            "total_all_time": sum(scope.stats(download_stats.items()).values()),
        }
    )


def _inventory_size(size):
    for exponent, unit in ((3, "GB"), (2, "MB"), (1, "KB")):
        factor = 1024 ** exponent
        if size >= factor:
            return f"{size / factor:.1f} {unit}"
    return f"{size} B"


@bp.route("/dashboard")
@bp.route("/admin/dashboard")
@admin_required("dashboard")
def dashboard_page():
    from_d, to_d, from_date, to_date = _parse_date_range()
    scope = _scope()
    project_filter = scope.selected
    stats = scope.stats(download_stats.items())
    projects_db = scope.projects
    now = datetime.now()

    try:
        total_builds = scope.build_count()
        total_packages = 0
        total_size = 0
        counts = defaultdict(int)
        package_projects = set()
        for filename, filepath in iter_package_files():
            if not scope.allows(scope.project(filename)):
                continue
            package_projects.add(scope.project(filename))
            stat = os.stat(filepath)
            total_packages += 1
            total_size += stat.st_size

        for event in _interval_events(scope, from_date, to_date):
            counts[scope.project(event.get("filename")) or ""] += 1
        total_downloads = sum(counts.values())

        project_data = {
            project_id: {
                "name": projects_db.get(project_id, {}).get("name") or project_id or "未归属",
                "count": count,
            }
            for project_id, count in counts.items()
        }
        all_top = stats.items()
        top_rows = [
            {"rank": index, "filename": filename, "downloads": count}
            for index, (filename, count) in enumerate(sorted(all_top, key=lambda item: -item[1])[:10], 1)
        ]
        project_option_ids = scope.visible
        project_options = [
            {
                "id": project_id,
                "name": projects_db.get(project_id, {}).get("name", project_id),
                "selected": project_id == project_filter,
            }
            for project_id in sorted(project_option_ids, key=lambda item: (projects_db.get(item, {}).get("name", item), item))
        ]
        export_params = f"?from={from_date}&to={to_date}&project={url_quote(project_filter) if project_filter else ''}"
    except Exception:
        import traceback

        traceback.print_exc()
        from services.ops.helpers import _render_ops_page

        err_html = (
            '<section class="pm-page"><header class="pm-page-head"><div class="pm-page-head-text">'
            "<h1>数据分析</h1><p>数据加载出错，请查看控制台日志。</p></div></header>"
            '<div class="ops-workspace-empty"><strong>加载失败</strong><span>'
            '当前无法读取下载数据，请稍后重试。'
            '</span><a class="pm-btn pm-btn--primary pm-btn--compact" href="/admin">返回工作台</a></div></section>'
        )
        return _render_ops_page(err_html, "数据分析", active_page="dashboard", breadcrumb_module="工作室")

    from services.ops.helpers import _render_ops_page

    content = render_template(
        "admin_dashboard.html",
        export_params=export_params,
        from_date=from_date,
        project_count=len((package_projects | set(counts)) - {""}),
        project_data=project_data,
        project_options=project_options,
        server_today=now.strftime("%Y-%m-%d"),
        oldest_event_date=_oldest_event_date(),
        to_date=to_date,
        top_rows=top_rows,
        total_downloads=total_downloads,
        total_packages=total_packages,
        total_builds=total_builds,
        total_size=_inventory_size(total_size),
    )
    return _render_ops_page(content, "数据分析", active_page="dashboard", breadcrumb_module="工作室")


@bp.route("/dashboard/export")
@admin_required("dashboard")
def dashboard_export():
    _, _, from_date, to_date = _parse_date_range()
    scope = _scope()
    stats = scope.stats(download_stats.items())

    events = _interval_events(scope, from_date, to_date)
    timestamp = datetime.now()

    def lines():
        yield ["文件名", "项目", "版本", "累计下载次数", "统计时间"]
        for filename, count in sorted(stats.items(), key=lambda item: -item[1]):
            yield [filename, scope.project(filename) or "未归属", extract_version_from_filename(filename),
                   count, timestamp.strftime("%Y-%m-%d %H:%M")]
        yield []
        yield [f"下载事件明细（{from_date} 至 {to_date}）"]
        if from_date < _oldest_event_date():
            yield [f"明细仅保留 {_oldest_event_date()} 起的数据"]
        yield ["日期", "文件名", "来源", "IP"]
        for event in events:
            yield [event.get(field, "") for field in ("date", "filename", "source", "ip")]

    name = timestamp.strftime("apk_analytics_%Y%m%d_%H%M.csv")
    return Response(_csv_chunks(lines()), mimetype="text/csv", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store",
    })


def _csv_chunks(rows):
    # Bound the serialization buffer without dropping earlier rows.
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    for row in rows:
        writer.writerow(["'" + cell if isinstance(cell, str) and cell.lstrip().startswith(("=", "+", "-", "@"))
                         else cell for cell in row])
        if buffer.tell() >= 65536:
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
    if buffer.tell():
        yield buffer.getvalue()
