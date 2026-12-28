# -*- coding: utf-8 -*-
"""Public realm list / enter (Wave C 选服)."""

from routes.baas.public._deps import *  # noqa: F401,F403


def register(target):
    prefix = "/api/baas/v1/<service_id>"

    @target.route(f"{prefix}/realms", methods=["GET"])
    def baas_public_realms(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        from services.baas import realm_service

        realm_service.ensure_default_realm(service_id)
        from services.baas import realm_capacity

        raw = realm_service.list_realms(service_id, include_closed=False)
        items = realm_capacity.enrich_realms(raw, fallback_listen=realm_capacity.default_listen(), probe=True)
        return jsonify({
            "ok": True,
            "data": {
                "items": [
                    {
                        "realm_id": r.get("realm_id"),
                        "name": r.get("name"),
                        "status": r.get("status"),
                        "display_status": r.get("display_status"),
                        "display_status_zh": r.get("display_status_zh"),
                        "open_at": r.get("open_at"),
                        "entry_host": r.get("entry_host") or "",
                        "entry_port": int(r.get("entry_port") or 0),
                        "remark": r.get("remark") or "",
                        "max_registrations": int(r.get("max_registrations") or 0),
                        "max_online": int(r.get("max_online") or 0),
                        "registered_count": int(r.get("registered_count") or 0),
                        "online_count": int(r.get("online_count") or 0),
                        "accepts_register": bool(r.get("accepts_register")),
                        "runtime_ok": bool((r.get("runtime") or {}).get("ok")),
                    }
                    for r in items
                ],
                "realm_header": "X-Baas-Realm-Id",
                "online_window_sec": realm_capacity.ONLINE_WINDOW_SEC,
            },
        })

    @target.route(f"{prefix}/realms/enter", methods=["POST"])
    def baas_public_realm_enter(service_id: str):
        sid, err = _service_auth(service_id)
        if err:
            return err
        player, perr = _player_auth(service_id)
        if perr:
            return perr
        body = request.get_json(silent=True) or {}
        realm_id = str(body.get("realm_id") or request.headers.get("X-Baas-Realm-Id") or "").strip()
        if not realm_id:
            return baas_fail_exc(ValueError("realm_id 必填"))
        from services.baas import realm_service

        try:
            data = realm_service.assign_player_realm(
                service_id,
                str(player.get("player_id") or ""),
                realm_id,
            )
            return jsonify({"ok": True, "data": data})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @target.route(f"{prefix}/realms/presence", methods=["POST"])
    def baas_public_realm_presence(service_id: str):
        """客户端在线心跳：刷新 presence，供最大在线数统计。"""
        sid, err = _service_auth(service_id)
        if err:
            return err
        player, perr = _player_auth(service_id)
        if perr:
            return perr
        body = request.get_json(silent=True) or {}
        from services.baas import realm_capacity, realm_service

        rid = str(body.get("realm_id") or request.headers.get("X-Baas-Realm-Id") or "").strip()
        pid = str(player.get("player_id") or "")
        if not rid:
            rid = realm_service.get_player_realm(service_id, pid)
        try:
            realm_capacity.assert_can_online(service_id, rid)
        except ValueError as exc:
            return baas_fail_exc(exc)
        realm_capacity.touch_presence(service_id, pid, rid)
        snap = realm_capacity.enrich_realm(
            {"service_id": service_id, "realm_id": rid, **(realm_service.get_realm(service_id, rid) or {})},
            fallback_listen=realm_capacity.default_listen(),
            probe=False,
            sync=True,
        )
        return jsonify({
            "ok": True,
            "data": {
                "realm_id": rid,
                "online_count": snap.get("online_count"),
                "max_online": snap.get("max_online"),
                "display_status": snap.get("display_status"),
                "display_status_zh": snap.get("display_status_zh"),
            },
        })
