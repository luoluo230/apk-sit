# -*- coding: utf-8 -*-
"""BaaS GM GameServer 桥接与房间对战运维路由。"""

from __future__ import annotations

from flask import jsonify, request, session

from routes.baas.access import baas_service_required
from services.baas.errors import baas_fail_exc
from services.baas import gameserver_bridge_service
from services.baas.gm_service import (
    close_room_admin,
    finish_room_battle_admin,
    get_room_admin,
    kick_room_player_admin,
    list_room_replays_admin,
    list_rooms_admin,
    resolve_player_session_token,
)


def _actor() -> str:
    return str(session.get("user") or "admin")


def register_baas_gm_runtime_routes(bp, prefix: str) -> None:
    @bp.route(f"{prefix}/gameserver/health", methods=["GET"])
    @baas_service_required
    def baas_gm_gameserver_health(project_id: str, service_id: str):
        if not gameserver_bridge_service.is_bound_service(service_id):
            return baas_fail_exc(ValueError("运维网关未绑定当前服务"), http_status=409)
        data = gameserver_bridge_service.ops_health(actor=_actor())
        if not data.get("success"):
            return baas_fail_exc(ValueError(data["message"]), http_status=503)
        return jsonify(ok=True, data=data)

    @bp.route(f"{prefix}/gameserver/kick", methods=["POST"])
    @baas_service_required
    def baas_gm_gameserver_kick(project_id: str, service_id: str):
        if not gameserver_bridge_service.is_bound_service(service_id):
            return baas_fail_exc(ValueError("运维网关未绑定当前服务"), http_status=409)
        body = request.get_json(silent=True) or {}
        try:
            token = str(body.get("session_token") or body.get("token") or "").strip()
            if not token and body.get("player_id"):
                token = resolve_player_session_token(service_id, str(body.get("player_id")))
            if not token:
                raise ValueError("player_id 或 session_token 必填")
            data = gameserver_bridge_service.kick_session(token, actor=_actor())
            from models.db import log_audit_db

            log_audit_db("default", _actor(), "baas_gm_kick_online", f"{service_id}/{body.get('player_id') or token[:8]}", "")
            ok = data.get("success") is True
            return jsonify({"ok": ok, "data": data}), (200 if ok else 502)
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/gameserver/maintenance", methods=["POST"])
    @baas_service_required
    def baas_gm_gameserver_maintenance(project_id: str, service_id: str):
        if not gameserver_bridge_service.is_bound_service(service_id):
            return baas_fail_exc(ValueError("运维网关未绑定当前服务"), http_status=409)
        body = request.get_json(silent=True) or {}
        message = body.get("message") if isinstance(body, dict) else None
        if (not isinstance(message, str) or not message.strip()
                or len(message.strip().encode("utf-16-le", errors="replace")) > 1000):
            return baas_fail_exc(ValueError("广播内容不能为空或超过 500 个字符"), http_status=400)
        if not gameserver_bridge_service.gateway_id():
            return baas_fail_exc(ValueError("未指定唯一的运维网关"), http_status=409)
        if isinstance(body, dict) and body.get("gateway_id", gameserver_bridge_service.gateway_id()) != gameserver_bridge_service.gateway_id():
            return baas_fail_exc(ValueError("网关已变更，请重新选择"), http_status=409)
        data = gameserver_bridge_service.trigger_maintenance(message.strip(), actor=_actor())
        from models.db import log_audit_db

        ok = data.get("success") is True
        target = gameserver_bridge_service.gateway_id()
        details = f"{service_id} gateway={target} sent={data.get('sent', '-')} {message.strip()[:80]}"
        action = "baas_gm_maintenance_broadcast" if ok else "baas_gm_maintenance_broadcast_failed"
        log_audit_db("default", _actor(), action, details, "")
        if not ok:
            return baas_fail_exc(ValueError(data["message"]), http_status=502)
        return jsonify(ok=True, data=data)

    @bp.route(f"{prefix}/rooms/replays", methods=["GET"])
    @baas_service_required
    def baas_gm_room_replays(project_id: str, service_id: str):
        limit = int(request.args.get("limit") or 20)
        return jsonify({"ok": True, "data": list_room_replays_admin(service_id, limit=limit)})

    @bp.route(f"{prefix}/rooms", methods=["GET"])
    @baas_service_required
    def baas_gm_rooms(project_id: str, service_id: str):
        status = str(request.args.get("status") or "")
        limit = int(request.args.get("limit") or 50)
        return jsonify({"ok": True, "data": list_rooms_admin(service_id, status=status, limit=limit)})

    @bp.route(f"{prefix}/rooms/<room_id>", methods=["GET"])
    @baas_service_required
    def baas_gm_room_detail(project_id: str, service_id: str, room_id: str):
        try:
            return jsonify({"ok": True, "data": get_room_admin(service_id, room_id)})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/rooms/<room_id>/close", methods=["POST"])
    @baas_service_required
    def baas_gm_room_close(project_id: str, service_id: str, room_id: str):
        body = request.get_json(silent=True) or {}
        try:
            data = close_room_admin(service_id, room_id, reason=str(body.get("reason") or "gm"), actor=_actor())
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/rooms/<room_id>/kick", methods=["POST"])
    @baas_service_required
    def baas_gm_room_kick(project_id: str, service_id: str, room_id: str):
        body = request.get_json(silent=True) or {}
        target = str(body.get("player_id") or body.get("target_id") or "").strip()
        if not target:
            return baas_fail_exc(Exception("player_id 必填"))
        try:
            data = kick_room_player_admin(service_id, room_id, target, actor=_actor())
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/rooms/<room_id>/finish", methods=["POST"])
    @baas_service_required
    def baas_gm_room_finish(project_id: str, service_id: str, room_id: str):
        body = request.get_json(silent=True) or {}
        try:
            data = finish_room_battle_admin(service_id, room_id, result=body.get("result") if isinstance(body.get("result"), dict) else None, actor=_actor())
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/gameserver/stop", methods=["POST"])
    @baas_service_required
    def baas_gm_gameserver_stop(project_id: str, service_id: str):
        if not gameserver_bridge_service.is_bound_service(service_id):
            return baas_fail_exc(ValueError("运维网关未绑定当前服务"), http_status=409)
        body = request.get_json(silent=True) or {}
        if not gameserver_bridge_service.gateway_id():
            return baas_fail_exc(ValueError("未指定唯一的运维网关"), http_status=409)
        if isinstance(body, dict) and body.get("gateway_id", gameserver_bridge_service.gateway_id()) != gameserver_bridge_service.gateway_id():
            return baas_fail_exc(ValueError("网关已变更，请重新选择"), http_status=409)
        message = body.get("message") if isinstance(body, dict) else None
        if (not isinstance(message, str) or not message.strip()
                or len(message.strip().encode("utf-16-le", errors="replace")) > 1000):
            return baas_fail_exc(ValueError("断线通知不能为空或超过 500 个字符"), http_status=400)
        data = gameserver_bridge_service.stop_gateway(message.strip(), actor=_actor())
        from models.db import log_audit_db

        ok = data.get("success") is True
        action = "baas_gm_stop_gateway" if ok else "baas_gm_stop_gateway_failed"
        log_audit_db("default", _actor(), action, f"{service_id} gateway={gameserver_bridge_service.gateway_id()} {message[:80]}", "")
        if not ok:
            return baas_fail_exc(ValueError(data["message"]), http_status=502)
        return jsonify(ok=True, data=data)
