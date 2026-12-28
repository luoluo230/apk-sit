# -*- coding: utf-8 -*-
"""Authorization shared by the integrated and standalone BaaS management APIs."""

from functools import wraps
from urllib.parse import parse_qs, unquote, urlsplit

from flask import g, request, session

from models.data import can_edit_project, can_view_project, projects_db
from routes.project_scope import request_selection
from services.authz import admin_required
from services.baas.errors import baas_fail_exc
from services.baas.service_crud import list_services
from services.baas.service_scope import resolve_service
from services.release.env_registry import require_environment


def project_access_required(view):
    @admin_required("projects")
    @wraps(view)
    def checked(project_id, **kwargs):
        if project_id not in projects_db:
            return baas_fail_exc(LookupError("项目不存在"), http_status=404)
        user = session["user"]
        write = request.method not in ("GET", "HEAD")
        if not can_view_project(project_id, user) or (write and not can_edit_project(project_id, user)):
            return baas_fail_exc(PermissionError("无权限"), http_status=403)
        try:
            g.service_id, g.env_key = request_selection(
                project_id, kwargs.get("service_id", ""), include_body=True
            )
        except ValueError as exc:
            return baas_fail_exc(exc, http_status=400)
        return view(project_id, **kwargs)

    return checked


def _implicit_selection(project_id: str) -> tuple[str, str]:
    # The legacy hub fetches runtime status without its query string. Never use
    # a session-wide environment: two browser tabs can monitor different targets.
    if request.method == "GET" and request.referrer:
        source = urlsplit(request.referrer)
        if (source.scheme, source.netloc) == (request.scheme, request.host) and (
            unquote(source.path) == f"/admin/projects/{project_id}/server-management"
        ):
            query = parse_qs(source.query, keep_blank_values=True)
            envs = {require_environment(v, project_id=project_id) for v in query.get("env_key", ["development"])}
            if len(envs) == 1:
                return "", envs.pop()
            raise ValueError("环境选择不一致")
    rows = list_services(project_id)
    if len(rows) != 1:
        raise ValueError("请指定服务或环境")
    return rows[0]["service_id"], ""


def baas_service_required(view):
    @project_access_required
    @wraps(view)
    def checked(project_id, **kwargs):
        try:
            sid, env = g.service_id, g.env_key
            if not sid and not env:
                sid, env = _implicit_selection(project_id)
            g.baas_service = resolve_service(project_id, sid, env)
        except LookupError as exc:
            return baas_fail_exc(exc, http_status=404)
        except ValueError as exc:
            return baas_fail_exc(exc, http_status=400)
        return view(project_id, **kwargs)

    return checked
