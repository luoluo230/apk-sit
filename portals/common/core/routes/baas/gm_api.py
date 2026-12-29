# -*- coding: utf-8 -*-
"""BaaS GM admin API."""

from __future__ import annotations

from flask import jsonify, request, session

from routes.baas.access import baas_service_required
from services.baas.errors import baas_fail_exc
from services.baas.gm_service import (
    admin_leaderboard,
    adjust_wallet,
    ban_ip,
    ban_player,
    broadcast_mail,
    delete_mail_template,
    get_player_detail,
    gm_dashboard,
    grant_items,
    inspect_cloudsave,
    list_activities,
    list_announcements,
    list_bans,
    list_gift_codes,
    list_gm_audit,
    list_mail_templates,
    list_players,
    mute_player,
    reset_leaderboard,
    save_activity,
    save_announcement,
    save_mail_template,
    set_cloudsave,
    unban_ip,
    unban_player,
    unmute_player,
    upsert_gift_code,
)


def _actor() -> str:
    return str(session.get("user") or "admin")


def register_baas_gm_routes(bp) -> None:
    prefix = "/api/projects/<project_id>/baas/services/<service_id>/gm"

    @bp.route(f"{prefix}/dashboard", methods=["GET"])
    @baas_service_required
    def baas_gm_dashboard(project_id: str, service_id: str):
        return jsonify({"ok": True, "data": gm_dashboard(service_id)})

    @bp.route(f"{prefix}/players", methods=["GET"])
    @baas_service_required
    def baas_gm_players(project_id: str, service_id: str):
        q = str(request.args.get("q") or request.args.get("query") or "")
        limit = int(request.args.get("limit") or 50)
        return jsonify({"ok": True, "data": list_players(service_id, query=q, limit=limit)})

    @bp.route(f"{prefix}/players/<player_id>", methods=["GET"])
    @baas_service_required
    def baas_gm_player_detail(project_id: str, service_id: str, player_id: str):
        try:
            return jsonify({"ok": True, "data": get_player_detail(service_id, player_id)})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/wallet", methods=["POST"])
    @baas_service_required
    def baas_gm_wallet(project_id: str, service_id: str):
        body = request.get_json(silent=True) or {}
        try:
            if not isinstance(body, dict) or not isinstance(body.get("reason"), str):
                raise ValueError("请填写调整原因")
            data = adjust_wallet(
                service_id,
                str(body.get("player_id") or ""),
                str(body.get("currency_id") or "gold"),
                body.get("delta"),
                actor=_actor(),
                reason=str(body.get("reason") or ""),
            )
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/mail/broadcast", methods=["POST"])
    @baas_service_required
    def baas_gm_mail_broadcast(project_id: str, service_id: str):
        try:
            data = broadcast_mail(service_id, request.get_json(silent=True) or {}, actor=_actor())
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/gift-codes", methods=["GET", "POST"])
    @baas_service_required
    def baas_gm_gift_codes(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": list_gift_codes(service_id)})
        try:
            row = upsert_gift_code(service_id, request.get_json(silent=True) or {}, actor=_actor())
            return jsonify({"ok": True, "data": row})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/bans", methods=["GET", "POST", "DELETE"])
    @baas_service_required
    def baas_gm_bans(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": list_bans(service_id)})
        body = request.get_json(silent=True) or {}
        try:
            if request.method == "DELETE":
                if body.get("ip_pattern"):
                    return jsonify({"ok": True, "data": unban_ip(service_id, str(body.get("ip_pattern")), actor=_actor())})
                return jsonify({"ok": True, "data": unban_player(service_id, str(body.get("player_id") or ""), actor=_actor())})
            if body.get("ip_pattern"):
                data = ban_ip(
                    service_id,
                    str(body.get("ip_pattern")),
                    reason=str(body.get("reason") or ""),
                    expires_at=str(body.get("expires_at") or ""),
                    actor=_actor(),
                )
            else:
                data = ban_player(
                    service_id,
                    str(body.get("player_id") or ""),
                    reason=str(body.get("reason") or ""),
                    expires_at=str(body.get("expires_at") or ""),
                    actor=_actor(),
                )
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/mutes", methods=["POST", "DELETE"])
    @baas_service_required
    def baas_gm_mutes(project_id: str, service_id: str):
        body = request.get_json(silent=True) or {}
        try:
            if request.method == "DELETE":
                return jsonify({"ok": True, "data": unmute_player(service_id, str(body.get("player_id") or ""), actor=_actor())})
            return jsonify({
                "ok": True,
                "data": mute_player(
                    service_id,
                    str(body.get("player_id") or ""),
                    hours=int(body.get("hours") or 0),
                    reason=str(body.get("reason") or ""),
                    actor=_actor(),
                ),
            })
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/announcements", methods=["GET", "POST"])
    @baas_service_required
    def baas_gm_announcements(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": list_announcements(service_id)})
        try:
            return jsonify({"ok": True, "data": save_announcement(service_id, request.get_json(silent=True) or {}, actor=_actor())})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/activities", methods=["GET", "POST"])
    @baas_service_required
    def baas_gm_activities(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": list_activities(service_id)})
        try:
            return jsonify({"ok": True, "data": save_activity(service_id, request.get_json(silent=True) or {}, actor=_actor())})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/leaderboards/<board_id>", methods=["GET", "DELETE"])
    @baas_service_required
    def baas_gm_leaderboard(project_id: str, service_id: str, board_id: str):
        period_key = request.args.get("period_key")
        if request.method in ("GET", "HEAD"):
            return jsonify(
                {
                    "ok": True,
                    "data": admin_leaderboard(
                        service_id,
                        board_id,
                        period_key=period_key if period_key is not None else None,
                    ),
                }
            )
        return jsonify(
            {
                "ok": True,
                "data": reset_leaderboard(
                    service_id,
                    board_id,
                    actor=_actor(),
                    period_key=period_key if period_key is not None else None,
                ),
            }
        )

    @bp.route(f"{prefix}/cloudsave/<player_id>", methods=["GET"])
    @bp.route(f"{prefix}/cloudsave/<player_id>/<key>", methods=["GET", "PUT"])
    @baas_service_required
    def baas_gm_cloudsave(project_id: str, service_id: str, player_id: str, key: str = ""):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": inspect_cloudsave(service_id, player_id, key)})
        body = request.get_json(silent=True) or {}
        try:
            data = set_cloudsave(
                service_id,
                player_id,
                key or str(body.get("key") or ""),
                body.get("value"),
                actor=_actor(),
            )
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/audit", methods=["GET"])
    @baas_service_required
    def baas_gm_audit(project_id: str, service_id: str):
        limit = int(request.args.get("limit") or 80)
        return jsonify({"ok": True, "data": list_gm_audit(service_id, limit=limit)})

    @bp.route(f"{prefix}/mail-templates", methods=["GET", "POST", "DELETE"])
    @baas_service_required
    def baas_gm_mail_templates(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": list_mail_templates(service_id)})
        body = request.get_json(silent=True) or {}
        try:
            if request.method == "DELETE":
                return jsonify({"ok": True, "data": delete_mail_template(service_id, str(body.get("template_id") or ""), actor=_actor())})
            return jsonify({"ok": True, "data": save_mail_template(service_id, body, actor=_actor())})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/grant-items", methods=["POST"])
    @baas_service_required
    def baas_gm_grant_items(project_id: str, service_id: str):
        body = request.get_json(silent=True) or {}
        try:
            data = grant_items(
                service_id,
                str(body.get("player_id") or ""),
                body.get("items") if isinstance(body.get("items"), list) else [],
                title=str(body.get("title") or ""),
                body=str(body.get("body") or ""),
                actor=_actor(),
            )
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    from routes.baas.gm_afk_retention_api import register_baas_gm_afk_retention_routes

    register_baas_gm_afk_retention_routes(bp, prefix)

    from routes.baas.gm_runtime_api import register_baas_gm_runtime_routes

    register_baas_gm_runtime_routes(bp, prefix)

    from routes.baas.gm_ops_infra_api import register_baas_gm_ops_infra_routes

    register_baas_gm_ops_infra_routes(bp, prefix)
