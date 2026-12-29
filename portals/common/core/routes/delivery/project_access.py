"""Project boundaries for delivery APIs that share the projects module."""
from functools import wraps

from flask import jsonify, request, session

from models.data import can_edit_project, can_view_project
from services.authz import admin_required, has_scope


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
