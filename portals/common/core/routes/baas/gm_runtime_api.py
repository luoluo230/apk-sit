# -*- coding: utf-8 -*-
"""BaaS GM GameServer 桥接与房间对战运维路由。"""

from __future__ import annotations

from flask import jsonify, request, session

from models.data import can_edit_project
from services.authz import admin_required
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
from services.baas.service_crud import get_service


def _actor() -> str:
    return str(session.get("user") or "admin")


def register_baas_gm_runtime_routes(bp, prefix: str) -> None:
    @bp.route(f"{prefix}/gameserver/health", methods=["GET"])
    @admin_required("projects")
    def baas_gm_gameserver_health(project_id: str, service_id: str):
        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        data = gameserver_bridge_service.ops_health(actor=_actor())
        ok = data.get("success") is True or data.get("reachable") is not False
        return jsonify({"ok": ok, "data": data})

    @bp.route(f"{prefix}/gameserver/kick", methods=["POST"])
    @admin_required("projects")
    def baas_gm_gameserver_kick(project_id: str, service_id: str):
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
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
    @admin_required("projects")
    def baas_gm_gameserver_maintenance(project_id: str, service_id: str):
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        message = str(body.get("message") or "服务器维护中，请稍后再试")
        data = gameserver_bridge_service.trigger_maintenance(message, actor=_actor())
        from models.db import log_audit_db

        log_audit_db("default", _actor(), "baas_gm_maintenance", f"{service_id} {message[:80]}", "")
        ok = data.get("success") is True
        return jsonify({"ok": ok, "data": data}), (200 if ok else 502)

    @bp.route(f"{prefix}/rooms/replays", methods=["GET"])
    @admin_required("projects")
    def baas_gm_room_replays(project_id: str, service_id: str):
        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        limit = int(request.args.get("limit") or 20)
        return jsonify({"ok": True, "data": list_room_replays_admin(service_id, limit=limit)})

    @bp.route(f"{prefix}/rooms", methods=["GET"])
    @admin_required("projects")
    def baas_gm_rooms(project_id: str, service_id: str):
        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        status = str(request.args.get("status") or "")
        limit = int(request.args.get("limit") or 50)
        return jsonify({"ok": True, "data": list_rooms_admin(service_id, status=status, limit=limit)})

    @bp.route(f"{prefix}/rooms/<room_id>", methods=["GET"])
    @admin_required("projects")
    def baas_gm_room_detail(project_id: str, service_id: str, room_id: str):
        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        try:
            return jsonify({"ok": True, "data": get_room_admin(service_id, room_id)})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/rooms/<room_id>/close", methods=["POST"])
    @admin_required("projects")
    def baas_gm_room_close(project_id: str, service_id: str, room_id: str):
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        try:
            data = close_room_admin(service_id, room_id, reason=str(body.get("reason") or "gm"), actor=_actor())
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/rooms/<room_id>/kick", methods=["POST"])
    @admin_required("projects")
    def baas_gm_room_kick(project_id: str, service_id: str, room_id: str):
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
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
    @admin_required("projects")
    def baas_gm_room_finish(project_id: str, service_id: str, room_id: str):
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        try:
            data = finish_room_battle_admin(service_id, room_id, result=body.get("result") if isinstance(body.get("result"), dict) else None, actor=_actor())
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/gameserver/stop", methods=["POST"])
    @admin_required("projects")
    def baas_gm_gameserver_stop(project_id: str, service_id: str):
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        message = str(body.get("message") or "服务器维护中，请稍后再试")
        data = gameserver_bridge_service.stop_gateway(message, actor=_actor())
        from models.db import log_audit_db

        log_audit_db("default", _actor(), "baas_gm_stop_gateway", f"{service_id} {message[:80]}", "")
        ok = data.get("success") is True
        return jsonify({"ok": ok, "data": data}), (200 if ok else 502)
