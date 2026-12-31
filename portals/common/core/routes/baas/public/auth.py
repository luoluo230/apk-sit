# -*- coding: utf-8 -*-
"""BaaS public routes: auth."""

from routes.baas.public._deps import *  # noqa: F401,F403


def _requested_realm(body):
    return str(body.get("realm_id") or request.headers.get("X-Baas-Realm-Id") or "").strip()


def _login(service_id, body, authenticate, **kwargs):
    from models.db import get_cursor
    from services.baas import realm_service

    # Account creation/token rotation and realm binding commit or roll back together.
    with get_cursor():
        data = authenticate(service_id, **kwargs)
        player = data["player_id"]
        rid = _requested_realm(body) or realm_service.get_player_realm(service_id, player)
        realm_service.assign_player_realm(service_id, player, rid)
        data["realm_id"] = rid
    return jsonify({"ok": True, "data": data})


def register(target):
    prefix = "/api/baas/v1/<service_id>"

    @target.route(f"{prefix}/auth/guest", methods=["POST"])
    def baas_auth_guest(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        body = request.get_json(silent=True) or {}
        try:
            return _login(
                service_id, body, auth_service.guest_login,
                display_name=str(body.get("display_name") or ""),
                guest_id=str(body.get("guest_id") or ""),
            )
        except ValueError as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/auth/register", methods=["POST"])
    def baas_auth_register(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        limited = _password_auth_rate_limit()
        if limited:
            return limited
        body = request.get_json(silent=True) or {}
        try:
            return _login(service_id, body, auth_service.register_password, username=body.get("username"),
                          password=body.get("password"), display_name=body.get("display_name"))
        except ValueError as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/auth/bind-password", methods=["POST"])
    def baas_auth_bind_password(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        limited = _password_auth_rate_limit()
        if limited:
            return limited
        player, perr = _player_auth(service_id)
        if perr:
            return perr
        body = request.get_json(silent=True) or {}
        try:
            data = auth_service.bind_password(
                service_id,
                player_id=str(player.get("player_id") or ""),
                username=body.get("username"),
                password=body.get("password"),
                display_name=body.get("display_name"),
            )
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/auth/login", methods=["POST"])
    def baas_auth_login(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        limited = _password_auth_rate_limit()
        if limited:
            return limited
        body = request.get_json(silent=True) or {}
        try:
            return _login(service_id, body, auth_service.password_login,
                          username=body.get("username"), password=body.get("password"))
        except ValueError as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/auth/logout", methods=["POST"])
    def baas_auth_logout(service_id: str):
        _, err = _service_auth(service_id)
        if err:
            return err
        from services.baas.helpers import parse_bearer_token

        try:
            auth_service.logout(service_id, request.headers.get("X-Baas-Player-Id") or "",
                                parse_bearer_token(request.headers.get("Authorization") or ""))
            return jsonify({"ok": True, "data": {"logged_out": True}})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/auth/provider", methods=["POST"])
    def baas_provider_login(service_id):
        from services.baas import provider_service
        _, err = _service_auth(service_id)
        if err:
            return err
        limited = _password_auth_rate_limit()
        if limited:
            return limited
        body = request.get_json(silent=True) or {}
        try:
            return _login(service_id, body, provider_service.login, channel=str(body.get("channel") or ""),
                          proof=str(body.get("proof") or ""))
        except ValueError as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/ads/claim", methods=["POST"])
    def baas_ad_claim(service_id):
        from services.baas import provider_service
        _, err = _service_auth(service_id)
        if err:
            return err
        player, err = _player_auth(service_id)
        if err:
            return err
        body = request.get_json(silent=True) or {}
        try:
            result = provider_service.reward_ad(service_id, player["player_id"], str(body.get("channel") or ""),
                                                str(body.get("placement") or ""), str(body.get("proof") or ""))
            return jsonify({"ok": True, "data": result})
        except ValueError as exc:
            return baas_fail_exc(exc)
