from __future__ import annotations
from services.release.release_order_service import resolve_release_order_next_action
from flask import jsonify, request
from models.data import projects_db
from routes.delivery.project_access import delivery_access


def register_catalog_routes(bp) -> None:
    @bp.route("/api/projects/<project_id>/ship-choices")
    @delivery_access
    def ship_choices_api(project_id: str):
        if project_id not in projects_db:
            return jsonify({"ok": False, "error": "项目不存在"}), 404
        from services.release.completed_task_catalog import list_ship_choices

        data = list_ship_choices(
            project_id,
            env_key=request.args.get("env_key") or "",
            channel_id=request.args.get("channel_id") or "",
            platform=request.args.get("platform") or "",
            release_state=request.args.get("release_state") or "",
        )
        return jsonify({"ok": True, "data": data})

    @bp.route("/api/projects/<project_id>/download-catalog")
    @delivery_access
    def download_catalog_api(project_id: str):
        if project_id not in projects_db:
            return jsonify({"ok": False, "error": "项目不存在"}), 404
        from services.release.project_download_catalog import list_download_entries

        return jsonify({"ok": True, "data": list_download_entries(project_id)})

    @bp.route("/api/projects/<project_id>/release-orders/<order_id>/next-action")
    @delivery_access
    def release_order_next_action_api(project_id: str, order_id: str):
        try:
            if project_id not in projects_db:
                return jsonify({"ok": False, "error": "项目不存在"}), 404
            return jsonify({"ok": True, "data": resolve_release_order_next_action(project_id, order_id)})
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
