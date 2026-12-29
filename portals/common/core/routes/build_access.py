"""Resolve project ownership before reading or changing an individual Jenkins build."""
from flask import jsonify, session

from models.data import can_edit_project, can_view_project, projects_db
from services.authz import can_access_module


def project_denial(project_id, *, write=False):
    if project_id not in projects_db:
        return jsonify(ok=False, success=False, error="项目不存在"), 404
    check = can_edit_project if write else can_view_project
    if not check(project_id, session.get("user") or ""):
        return jsonify(ok=False, success=False, error="无权限访问该项目的构建记录"), 403
    return None


def build_denial(instance_id, build_number, project_id="", *, write=False):
    from services.build_history_service import find_record

    if not instance_id or build_number <= 0:
        return jsonify(ok=False, success=False, error="缺少构建实例或有效任务编号"), 400
    record = find_record(instance_id, build_number)
    owner = (record or {}).get("project_id") or ""
    if project_id and owner != project_id:
        return jsonify(ok=False, success=False, error="构建不存在"), 404
    if owner:
        return project_denial(owner, write=write)
    if not can_access_module("build"):
        return jsonify(ok=False, success=False, error="无权限访问独立构建"), 403
    return None
