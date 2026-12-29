"""Admin approval route adapters."""

from __future__ import annotations

from flask import jsonify, request

from models.data import can_view_project
from repositories.admin.projects_repo import get_project
from services.authz import admin_required, has_scope
from services.admin import approval_service


def approval_create_response(username: str, project_id: str, data):
    payload, status = approval_service.create_approval_request(data, username, project_id=project_id)
    return jsonify(payload), status


def approval_do_response(aid: str, action: str, username: str):
    data = request.get_json(silent=True)
    if data is None and not request.get_data():
        data = {}
    if not isinstance(data, dict) or not isinstance(data.get("comment", ""), str):
        return jsonify(error="请检查审批意见"), 400
    payload, status = approval_service.decide_approval(aid, action, username, str(data.get("comment") or "").strip())
    return jsonify(payload), status


def register_routes(bp, current_username_getter):
    @admin_required("approval")
    def _approval_create():
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("project_id", ""), str):
            return jsonify(error="请检查申请内容和所属项目"), 400
        project_id = str(data.get("project_id") or "").strip()
        username = current_username_getter()
        if project_id and not get_project(project_id):
            return jsonify(error="项目已失效，请重新选择"), 404
        if project_id and not can_view_project(project_id, username):
            return jsonify(error="无权限查看该项目"), 403
        return approval_create_response(username, project_id, data)

    @admin_required("approval")
    def _approval_do(aid: str, action: str):
        if action not in ("approve", "reject"):
            return jsonify({"error": "无效操作"}), 400
        if not has_scope("approval.manage"):
            return jsonify({"error": "无权限执行审批操作"}), 403
        return approval_do_response(aid, action, current_username_getter())

    bp.add_url_rule("/admin/approval/create", endpoint="admin_approval_create", view_func=_approval_create, methods=["POST"])
    bp.add_url_rule(
        "/admin/approval/<aid>/<action>",
        endpoint="admin_approval_do",
        view_func=_approval_do,
        methods=["POST"],
    )
