"""Admin project route adapters."""

from __future__ import annotations

from flask import jsonify, request

from models.data import can_edit_project, can_view_project, get_system_config, projects_db
from services.authz import admin_required
from services.admin import project_service


def projects_create_response(created_by: str, tenant_id: str):
    payload, status = project_service.create_project(request.get_json(force=True, silent=True) or {}, created_by, tenant_id)
    return jsonify(payload), status


def projects_generate_credentials_response(project_id: str):
    payload, status = project_service.generate_credentials(project_id)
    return jsonify(payload), status


def projects_get_response(project_id: str, *, can_edit: bool):
    payload, status = project_service.get_project(project_id, can_edit=can_edit, members_only=request.args.get("view") == "members")
    return jsonify(payload), status


def projects_update_response():
    payload, status = project_service.update_project(request.get_json(force=True, silent=True) or {})
    return jsonify(payload), status


def projects_import_csv_response(created_by: str, tenant_id: str):
    data = request.get_json(force=True, silent=True) or {}
    csv_text = str(data.get("csv") or data.get("content") or "").strip()
    if "preview" in data and type(data["preview"]) is not bool:
        return jsonify({"error": "预检标志必须是布尔值"}), 400
    payload, status = project_service.import_projects_csv(
        csv_text, created_by, tenant_id, preview=data.get("preview", False),
        retry_rows=data.get("retry_rows"),
    )
    return jsonify(payload), status


def projects_channels_add_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    cid = (data.get("channel_id") or data.get("channel") or "").strip()
    payload, status = project_service.add_channel(project_id, cid)
    return jsonify(payload), status


def projects_channels_remove_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    cid = (data.get("channel_id") or data.get("channel") or "").strip()
    payload, status = project_service.remove_channel(project_id, cid)
    return jsonify(payload), status


def projects_channels_disable_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    cid = (data.get("channel_id") or data.get("channel") or "").strip()
    payload, status = project_service.disable_channel(project_id, cid)
    return jsonify(payload), status


def projects_channels_enable_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    cid = (data.get("channel_id") or data.get("channel") or "").strip()
    payload, status = project_service.enable_channel(project_id, cid)
    return jsonify(payload), status


def projects_platforms_add_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    pid = (data.get("platform_id") or data.get("platform") or "").strip().lower()
    payload, status = project_service.add_platform(project_id, pid)
    return jsonify(payload), status


def projects_platforms_remove_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    pid = (data.get("platform_id") or data.get("platform") or "").strip().lower()
    payload, status = project_service.remove_platform(project_id, pid)
    return jsonify(payload), status


def projects_platforms_disable_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    pid = (data.get("platform_id") or data.get("platform") or "").strip().lower()
    payload, status = project_service.disable_platform(project_id, pid)
    return jsonify(payload), status


def projects_platforms_enable_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    pid = (data.get("platform_id") or data.get("platform") or "").strip().lower()
    payload, status = project_service.enable_platform(project_id, pid)
    return jsonify(payload), status


def projects_archive_response(project_id: str):
    data = request.get_json(silent=True) or {}
    payload, status = project_service.set_archive(project_id, bool(data.get("archive", True)))
    return jsonify(payload), status


def projects_delete_response(project_id: str, require_approval_for_delete: bool):
    payload, status = project_service.delete_project(project_id, require_approval_for_delete)
    return jsonify(payload), status


def projects_channel_bindings_list_response(project_id: str):
    payload, status = project_service.list_channel_bindings(project_id)
    return jsonify(payload), status


def projects_channel_bindings_update_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    cid = (data.get("channel_id") or data.get("channel") or "").strip()
    binding = data.get("binding") if isinstance(data.get("binding"), dict) else {
        k: data.get(k) for k in ("jenkins_job", "package_suffix", "signing_ref", "notes")
    }
    payload, status = project_service.update_channel_binding(project_id, cid, binding or {})
    return jsonify(payload), status


def projects_channel_bindings_delete_response(project_id: str):
    data = request.get_json(force=True, silent=True) or {}
    cid = (data.get("channel_id") or data.get("channel") or "").strip()
    payload, status = project_service.delete_channel_binding(project_id, cid)
    return jsonify(payload), status


def register_routes(bp, current_username_getter, tenant_id_getter):
    @admin_required("projects")
    def _projects_create():
        created_by = current_username_getter()
        tenant_id = tenant_id_getter()
        return projects_create_response(created_by, tenant_id)

    @admin_required("projects")
    def _projects_generate_credentials():
        data = request.get_json(force=True, silent=True) or {}
        project_id = (data.get("id") or data.get("project_id") or "").strip() or "project"
        return projects_generate_credentials_response(project_id)

    @admin_required("projects")
    def _projects_get(project_id: str):
        if project_id not in projects_db:
            return jsonify({"error": "项目不存在"})
        if not can_view_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限查看该项目"}), 403
        return projects_get_response(project_id, can_edit=can_edit_project(project_id, current_username_getter()))

    @admin_required("projects")
    def _projects_update():
        data = request.get_json(force=True, silent=True) or {}
        project_id = (data.get("id") or "").strip()
        if not project_id or project_id not in projects_db:
            return jsonify({"error": "项目不存在"})
        if not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限编辑该项目"}), 403
        return projects_update_response()

    @admin_required("projects")
    def _projects_channels_add(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_channels_add_response(project_id)

    @admin_required("projects")
    def _projects_channels_remove(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_channels_remove_response(project_id)

    @admin_required("projects")
    def _projects_channels_disable(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_channels_disable_response(project_id)

    @admin_required("projects")
    def _projects_channels_enable(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_channels_enable_response(project_id)

    @admin_required("projects")
    def _projects_platforms_add(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_platforms_add_response(project_id)

    @admin_required("projects")
    def _projects_platforms_remove(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_platforms_remove_response(project_id)

    @admin_required("projects")
    def _projects_platforms_disable(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_platforms_disable_response(project_id)

    @admin_required("projects")
    def _projects_platforms_enable(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_platforms_enable_response(project_id)

    @admin_required("projects")
    def _projects_archive(project_id: str):
        if project_id not in projects_db:
            return jsonify({"ok": False, "error": "项目不存在", "error_text": "项目不存在", "error_legacy": "项目不存在"}), 404
        if not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限操作"}), 403
        return projects_archive_response(project_id)

    @admin_required("projects")
    def _projects_channel_bindings_list(project_id: str):
        if project_id not in projects_db or not can_view_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_channel_bindings_list_response(project_id)

    @admin_required("projects")
    def _projects_channel_bindings_update(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_channel_bindings_update_response(project_id)

    @admin_required("projects")
    def _projects_channel_bindings_delete(project_id: str):
        if project_id not in projects_db or not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限"}), 403
        return projects_channel_bindings_delete_response(project_id)

    @admin_required("projects")
    def _projects_delete(project_id: str):
        if project_id not in projects_db:
            return jsonify({"error": "项目不存在"})
        if not can_edit_project(project_id, current_username_getter()):
            return jsonify({"error": "无权限删除该项目"}), 403
        require_approval = str(get_system_config("REQUIRE_APPROVAL_FOR_DELETE") or "").lower() in ("true", "1", "yes")
        return projects_delete_response(project_id, require_approval)

    bp.add_url_rule("/admin/projects/create", endpoint="admin_projects_create", view_func=_projects_create, methods=["POST"])
    bp.add_url_rule(
        "/admin/projects/generate-credentials",
        endpoint="admin_projects_generate_credentials",
        view_func=_projects_generate_credentials,
        methods=["POST"],
    )
    bp.add_url_rule("/admin/projects/get/<project_id>", endpoint="admin_projects_get", view_func=_projects_get)
    bp.add_url_rule("/admin/projects/update", endpoint="admin_projects_update", view_func=_projects_update, methods=["POST"])

    @admin_required("projects")
    def _projects_import_csv():
        return projects_import_csv_response(current_username_getter(), tenant_id_getter())

    bp.add_url_rule("/admin/projects/import-csv", endpoint="admin_projects_import_csv", view_func=_projects_import_csv, methods=["POST"])
    bp.add_url_rule(
        "/admin/projects/<project_id>/channels/add",
        endpoint="admin_projects_channels_add",
        view_func=_projects_channels_add,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/channels/remove",
        endpoint="admin_projects_channels_remove",
        view_func=_projects_channels_remove,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/channels/disable",
        endpoint="admin_projects_channels_disable",
        view_func=_projects_channels_disable,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/channels/enable",
        endpoint="admin_projects_channels_enable",
        view_func=_projects_channels_enable,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/platforms/add",
        endpoint="admin_projects_platforms_add",
        view_func=_projects_platforms_add,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/platforms/remove",
        endpoint="admin_projects_platforms_remove",
        view_func=_projects_platforms_remove,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/platforms/disable",
        endpoint="admin_projects_platforms_disable",
        view_func=_projects_platforms_disable,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/platforms/enable",
        endpoint="admin_projects_platforms_enable",
        view_func=_projects_platforms_enable,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/archive",
        endpoint="admin_projects_archive",
        view_func=_projects_archive,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/channel-bindings",
        endpoint="admin_projects_channel_bindings_list",
        view_func=_projects_channel_bindings_list,
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/channel-bindings/update",
        endpoint="admin_projects_channel_bindings_update",
        view_func=_projects_channel_bindings_update,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/admin/projects/<project_id>/channel-bindings/delete",
        endpoint="admin_projects_channel_bindings_delete",
        view_func=_projects_channel_bindings_delete,
        methods=["POST", "DELETE"],
    )
    bp.add_url_rule(
        "/admin/projects/delete/<project_id>",
        endpoint="admin_projects_delete",
        view_func=_projects_delete,
        methods=["DELETE"],
    )
