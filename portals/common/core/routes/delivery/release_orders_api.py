# -*- coding: utf-8 -*-
"""Release order API routes."""

from __future__ import annotations

from routes.delivery.catalog_api import register_catalog_routes

from flask import jsonify, request
from routes.delivery.project_access import delivery_access
from services.release.order_publish_lifecycle import validate_rollout_ratio
from services.release.release_order_service import (
    approve_release_order,
    build_observation,
    cancel_release_order,
    create_release_order,
    expand_gray_rollout,
    get_release_order,
    list_release_orders,
    precheck_release_order,
    publish_release_order,
    request_build,
    rollback_release_order,
    pause_server_for_release_order,
    sync_release_order_announcement,
    update_release_order,
    verify_release_order,
)

from routes.delivery.helpers import actor as _actor, filters as _filters


def register_release_order_routes(bp) -> None:
    register_catalog_routes(bp)

    @bp.route("/api/projects/<project_id>/release-orders", methods=["GET", "POST"])
    @delivery_access
    def release_orders_api(project_id: str):
        try:
            if request.method == "GET":
                return jsonify({"ok": True, "data": list_release_orders(project_id, _filters())})
            row = create_release_order(project_id, request.get_json(silent=True) or {}, _actor())
            return jsonify({"ok": True, "data": row}), 201
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @bp.route("/api/projects/<project_id>/release-orders/<order_id>", methods=["GET", "PATCH"])
    @delivery_access
    def release_order_api(project_id: str, order_id: str):
        try:
            if request.method == "PATCH":
                return jsonify({
                    "ok": True,
                    "data": update_release_order(
                        project_id, order_id, request.get_json(silent=True) or {}, _actor()
                    ),
                })
            loader = build_observation if request.args.get("view") == "build" else get_release_order
            row = loader(project_id, order_id)
            if not row:
                return jsonify({"ok": False, "error": "发布单不存在"}), 404
            return jsonify({"ok": True, "data": row})
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    def _order_action(project_id: str, order_id: str, action: str):
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return jsonify(ok=False, error="请求体应为对象"), 400
        reason = str(payload.get("reason") or "").strip()
        if action == "expand-gray":
            fields = [key for key in ("target_ratio", "rollout_percentage") if key in payload]
            if len(fields) != 1:
                return jsonify(ok=False, error="请明确指定一个目标灰度比例"), 400
            try:
                ratio = validate_rollout_ratio(payload[fields[0]])
            except ValueError as exc:
                return jsonify(ok=False, error=str(exc)), 400
        auto_flag = request.args.get("auto_ensure_runtime")
        auto_ensure = auto_flag in ("1", "true", "yes") or bool(payload.get("auto_ensure_runtime"))
        handlers = {
            "build": lambda: request_build(project_id, order_id, _actor()),
            "precheck": lambda: precheck_release_order(
                project_id, order_id, _actor(), auto_ensure_runtime=auto_ensure,
            ),
            "approve": lambda: approve_release_order(
                project_id, order_id, _actor(), str(payload.get("note") or reason)
            ),
            "publish": lambda: publish_release_order(project_id, order_id, _actor(), reason=reason, expected_live=payload.get("expected_live")),
            "verify": lambda: verify_release_order(
                project_id, order_id, _actor(), bool(payload.get("ok", True))
            ),
            "rollback": lambda: rollback_release_order(
                project_id, order_id, _actor(), reason=reason, expected_live=str(payload.get("expected_live") or ""),
            ),
            "cancel": lambda: cancel_release_order(project_id, order_id, _actor(), reason=reason),
            "expand-gray": lambda: expand_gray_rollout(
                project_id, order_id, _actor(), target_ratio=ratio,
            ),
            "sync-announcement": lambda: sync_release_order_announcement(project_id, order_id, _actor()),
            "server-maintenance": lambda: pause_server_for_release_order(
                project_id,
                order_id,
                _actor(),
                str(payload.get("message") or payload.get("server_maintenance_message") or ""),
            ),
        }
        try:
            return jsonify({"ok": True, "data": handlers[action]()})
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    for _action in ("build", "precheck", "approve", "publish", "verify", "rollback", "cancel", "expand-gray", "sync-announcement", "server-maintenance"):
        bp.add_url_rule(
            f"/api/projects/<project_id>/release-orders/<order_id>/{_action}",
            endpoint=f"release_order_{_action}",
            view_func=delivery_access(
                lambda project_id, order_id, action=_action: _order_action(project_id, order_id, action)
            ),
            methods=["POST"],
        )
