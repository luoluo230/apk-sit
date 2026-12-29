"""Project boundaries for delivery APIs that share the projects module."""
from functools import wraps

from flask import abort, jsonify, request, session

from models.data import can_edit_project, can_view_project, projects_db
from routes.project_scope import request_selection
from services.release.env_registry import require_environment
from services.authz import admin_required, has_scope


def delivery_page_access(handler):
    """Check the project before any page context, draft or redirect is built."""
    @admin_required("projects")
    @wraps(handler)
    def checked(project_id, *args, **kwargs):
        if project_id not in projects_db:
            abort(404)
        if not can_view_project(project_id, session.get("user")):
            abort(403)
        try:
            _, requested = request_selection(project_id)
            if "env_key" in kwargs:
                actual = require_environment(kwargs["env_key"], project_id=project_id)
                if requested and requested != actual:
                    raise ValueError("所选环境与页面不一致")
                kwargs["env_key"] = actual
        except ValueError as exc:
            abort(400, description=str(exc))
        return handler(project_id, *args, **kwargs)

    return checked


def delivery_access(handler):
    @admin_required("projects")
    @wraps(handler)
    def checked(project_id, *args, **kwargs):
        actor = session.get("user")
        read = request.method in {"GET", "HEAD"}
        allowed = can_view_project if read else can_edit_project
        if not allowed(project_id, actor):
            return jsonify(ok=False, error="无项目访问权限" if read else "无项目编辑权限"), 403
        if not read and request.endpoint.rsplit(".", 1)[-1] in {
            "version_quick_build_api", "release_order_build", "release_batch_build_api"
        } and not has_scope("build.trigger"):
            return jsonify(ok=False, error="无构建权限"), 403
        return handler(project_id, *args, **kwargs)

    return checked
