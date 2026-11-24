# -*- coding: utf-8 -*-
"""BaaS public routes: clock, remote-config, telemetry."""

from routes.baas.public._deps import *  # noqa: F401,F403


def register(target):
    prefix = "/api/baas/v1/<service_id>"

    @target.route(f"{prefix}/time", methods=["GET"])
    def baas_server_time(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        from services.baas import clock_service

        return jsonify({"ok": True, "data": clock_service.now_payload()})

    @target.route(f"{prefix}/remote-config", methods=["GET"])
    def baas_remote_config(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        from services.baas import remote_config_service

        since = request.args.get("since_version") or request.args.get("since") or 0
        try:
            data = remote_config_service.fetch_for_client(sid, since_version=int(since or 0))
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/telemetry/events", methods=["POST"])
    def baas_telemetry_events(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        from services.baas import telemetry_service

        body = request.get_json(silent=True) or {}
        player_id = ""
        realm_id = str(request.headers.get("X-Baas-Realm-Id") or body.get("realm_id") or "").strip()
        # Optional player binding: anonymous funnel is allowed with service key only.
        auth = str(request.headers.get("Authorization") or "")
        token_player = str(request.headers.get("X-Baas-Player-Id") or "").strip()
        if auth and token_player:
            player, perr = _player_auth(service_id)
            if not perr and isinstance(player, dict):
                player_id = str(player.get("player_id") or token_player)
        try:
            data = telemetry_service.ingest_events(
                sid,
                body.get("events") or [],
                player_id=player_id,
                realm_id=realm_id,
                ip=str(request.remote_addr or ""),
            )
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)
