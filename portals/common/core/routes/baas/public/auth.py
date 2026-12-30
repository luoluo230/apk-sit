# -*- coding: utf-8 -*-
"""BaaS public routes: auth."""

from routes.baas.public._deps import *  # noqa: F401,F403


def _requested_realm(body):
    return str(body.get("realm_id") or request.headers.get("X-Baas-Realm-Id") or "").strip()


def _attach_realm(service_id, data, body):
    from services.baas import realm_service

    player = str(data.get("player_id") or "")
    if not player:
        return
    requested = _requested_realm(body)
    if requested:
        realm_service.assign_player_realm(service_id, player, requested)
        data["realm_id"] = requested
    else:
        data["realm_id"] = realm_service.get_player_realm(service_id, player)


def register(target):
    prefix = "/api/baas/v1/<service_id>"

    @target.route(f"{prefix}/auth/guest", methods=["POST"])
    def baas_auth_guest(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        body = request.get_json(silent=True) or {}
        try:
            data = auth_service.guest_login(
                service_id,
                display_name=str(body.get("display_name") or ""),
                guest_id=str(body.get("guest_id") or ""),
            )
            _attach_realm(service_id, data, body)
            return jsonify({"ok": True, "data": data})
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
            realm_id = _requested_realm(body)
            if realm_id:
                from services.baas import realm_capacity, realm_service

                if not realm_service.get_realm(service_id, realm_id):
                    raise ValueError("区服不可进入")
                realm_capacity.assert_can_register(service_id, realm_id)
            data = auth_service.register_password(service_id, username=body.get("username"), password=body.get("password"), display_name=body.get("display_name"))
            _attach_realm(service_id, data, body)
            return jsonify({"ok": True, "data": data})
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
            data = auth_service.password_login(service_id, username=body.get("username"), password=body.get("password"))
            _attach_realm(service_id, data, body)
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)
