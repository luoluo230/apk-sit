# -*- coding: utf-8 -*-
"""Casual BaaS admin console pages."""

from __future__ import annotations

from flask import abort, session

from models.data import can_edit_project, can_view_project, projects_db
from routes.baas.layout import render_baas_page as _page
from routes.project_scope import request_selection
from services.authz import admin_required
from services.baas.registry import list_catalog
from services.baas.server_mode_route_guard import redirect_if_server_mode_blocks_page
from services.baas.service_scope import resolve_service


def _console(project_id: str, service_id: str, page: str):
    if project_id not in projects_db:
        abort(404)
    username = session["user"]
    if not can_view_project(project_id, username):
        abort(403)
    can_edit = can_edit_project(project_id, username)
    try:
        sid, env = request_selection(project_id, service_id)
        blocked = redirect_if_server_mode_blocks_page(project_id, page, env)
        if blocked is not None:
            return blocked
        svc = resolve_service(project_id, sid, env, bootstrap_actor=username if can_edit else "")
    except LookupError:
        abort(404)
    except ValueError as exc:
        abort(400, description=str(exc))
    context = {"service_id": svc["service_id"], "env_key": svc["env_key"], "can_edit": can_edit}
    if page == "casual-services":
        return _page("casual_services_console.html", "休闲服务", project_id, page, catalog=list_catalog(), **context)
    return _page("baas_gm_console.html", "BaaS GM 运维", project_id, page, **context)


def register_baas_pages(bp) -> None:
    @bp.route("/admin/projects/<project_id>/casual-services")
    @bp.route("/admin/projects/<project_id>/casual-services/<service_id>")
    @admin_required("projects")
    def casual_services_console_page(project_id: str, service_id: str = ""):
        return _console(project_id, service_id, "casual-services")

    @bp.route("/admin/projects/<project_id>/baas-gm")
    @bp.route("/admin/projects/<project_id>/baas-gm/<service_id>")
    @admin_required("projects")
    def baas_gm_console_page(project_id: str, service_id: str = ""):
        return _console(project_id, service_id, "baas-gm")
