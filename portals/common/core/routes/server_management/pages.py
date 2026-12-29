# -*- coding: utf-8 -*-
"""Server management hub pages."""

from __future__ import annotations

from flask import abort, request, session

from models.data import can_edit_project, can_view_project, projects_db
from routes.project_scope import page_environment
from services.authz import admin_required
from services.ops.helpers import _render_local_template, _render_ops_page
from server_frameworks.registry import is_module_enabled


def _hub_page_context(locked_project_id: str = ""):
    locked = str(locked_project_id or "").strip()
    from services.baas.project_nav_policy import hub_tab_flags
    from services.server_mode import is_topology_project

    flags = hub_tab_flags(locked)
    show_topology = bool(flags.get("show_topology_tab")) and is_module_enabled("topology_server")
    show_baas = bool(flags.get("show_baas_tab")) and is_module_enabled("casual_baas_server")
    if locked:
        tab = str(flags.get("default_tab") or "topology")
    else:
        tab = "topology" if show_topology else "baas"
    return {
        "locked_project_id": locked,
        "can_edit_realms": bool(locked and can_edit_project(locked, session["user"])),
        "default_tab": tab,
        "show_topology_tab": show_topology,
        "show_baas_tab": show_baas,
        "server_mode": flags.get("server_mode") or "",
        "monitor_only": bool(flags.get("monitor_only")),
        "filter_project_id": locked or str(request.args.get("project_id") or "").strip(),
        "filter_env_key": page_environment(locked) if locked else str(request.args.get("env_key") or "").strip(),
        "filter_status": str(request.args.get("status") or "").strip(),
        "filter_query": str(request.args.get("q") or "").strip(),
        "projects_json": [
            {"id": pid, "name": str(row.get("name") or pid),
             "can_manage": bool(can_edit_project(pid, session["user"]) and is_topology_project(pid))}
            for pid, row in sorted((projects_db or {}).items(), key=lambda x: str((x[1] or {}).get("name") or x[0]))
            if (not locked or locked == pid) and can_view_project(pid, session["user"])
        ],
    }


def register_server_management_page_routes(bp) -> None:
    @bp.route("/admin/server-management")
    @admin_required("gm_ops")
    def server_management_global_page():
        ctx = _hub_page_context("")
        content = _render_local_template("server_management_hub.html", **ctx)
        css = '<link rel="stylesheet" href="/static/project_environment_detail.css?v=20260724-sm2">'
        css += '<link rel="stylesheet" href="/static/server_management_hub.css?v=20261229-realms2">'
        js = (
            '<script src="/static/server_management_qualify.js?v=20261229-realms2"></script>'
            '<script src="/static/server_management_hub.js?v=20261229-realms2"></script>'
        )
        return _render_ops_page(
            content,
            "服务器管理",
            active_page="server-management",
            breadcrumb_module="运行管理",
            extra_css=css,
            extra_js=js,
        )

    @bp.route("/admin/projects/<project_id>/server-management")
    @admin_required("gm_ops")
    def server_management_project_page(project_id: str):
        pid = str(project_id or "").strip()
        if pid not in projects_db:
            abort(404)
        if not can_view_project(pid, session["user"]):
            abort(403)
        ctx = _hub_page_context(pid)
        content = _render_local_template("server_management_hub.html", **ctx)
        css = '<link rel="stylesheet" href="/static/project_environment_detail.css?v=20260724-sm2">'
        css += '<link rel="stylesheet" href="/static/server_management_hub.css?v=20261229-realms2">'
        js = (
            '<script src="/static/server_management_qualify.js?v=20261229-realms2"></script>'
            '<script src="/static/server_management_hub.js?v=20261229-realms2"></script>'
        )
        return _render_ops_page(
            content,
            "服务器管理",
            active_page="server-management",
            project_id=pid,
            env_key=ctx["filter_env_key"],
            breadcrumb_module="运行管理",
            extra_css=css,
            extra_js=js,
        )
