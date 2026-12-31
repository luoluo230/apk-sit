# -*- coding: utf-8 -*-
"""BaaS bootstrap payload for clients."""

from __future__ import annotations

from typing import Any, Dict, Optional

from models.data import projects_db
from services.baas.helpers import is_casual_baas_project, resolve_project_by_game_credentials
from services.baas.registry import list_catalog, public_endpoints_for_features
from services.baas.service_crud import ensure_service, get_service, list_services


def build_baas_bootstrap(
    *,
    game_id: str = "",
    game_key: str = "",
    project_id: str = "",
    env_key: str = "development",
    service_id: str = "",
) -> Dict[str, Any]:
    pid = str(project_id or "").strip()
    if not pid:
        pid = resolve_project_by_game_credentials(game_id=game_id, game_key=game_key) or ""
    if not pid or pid not in projects_db:
        raise ValueError("项目凭证无效")
    if not is_casual_baas_project(pid):
        raise ValueError("项目未启用轻度 BaaS 模式")
    ek = str(env_key or "development").strip() or "development"
    sid = str(service_id or "").strip()
    if sid:
        svc = get_service(sid)
        if not svc or svc.get("project_id") != pid or svc.get("env_key") != ek:
            raise ValueError("休闲服务不存在")
    else:
        services = list_services(pid, ek)
        if services:
            svc = get_service(services[0]["service_id"]) or {}
        else:
            svc, _secret = ensure_service(pid, ek)
    flags = dict(svc.get("feature_flags") or {})
    base = f"/api/baas/v1/{svc['service_id']}"
    from services.release.baas_bootstrap_contract import CONTRACT_VERSION
    from services.baas import clock_service, maintenance_service, realm_service, remote_config_service
    from services.baas.registry import default_feature_flags

    default_realm = realm_service.ensure_default_realm(svc["service_id"])
    realms = [
        {
            "realm_id": r.get("realm_id"),
            "name": r.get("name"),
            "status": r.get("status"),
            "open_at": r.get("open_at"),
        }
        for r in realm_service.list_realms(svc["service_id"], include_closed=False)
    ]

    # Merge catalog defaults so older services still advertise new core endpoints.
    merged_flags = default_feature_flags()
    merged_flags.update({k: bool(v) for k, v in flags.items()})
    from services.baas.projects import supports
    project = (svc.get("feature_configs", {}).get("project") or {}).get("pack")
    for key in ("hero", "pve", "arena", "idle", "tower"):
        merged_flags[key] = bool(merged_flags.get(key) and supports(project, key))
    import os
    from services.baas.service_crud import get_feature_config
    configured = bool(os.getenv("MA_PROVIDER_KEY") and os.getenv("MA_PROVIDER_URL", "").startswith("https://"))
    merged_flags["channel_login"] = configured and merged_flags.get("login", False)
    merged_flags["rewarded_ads"] = bool(configured and merged_flags.get("economy") and
                                        get_feature_config(svc["service_id"], "economy").get("ad_rewards"))
    login = get_feature_config(svc["service_id"], "login")
    for option in ("guest_login_enabled", "password_login_enabled"):
        merged_flags[option] = bool(merged_flags.get("login") and login.get(option, True))
    merged_flags["growth"] = merged_flags["retention"] = merged_flags["friends"] = project == "afk"
    merged_flags["gacha"] = bool(merged_flags.get("economy") and merged_flags.get("gacha"))
    endpoints = public_endpoints_for_features(merged_flags)
    endpoints["time"] = f"{base}/time"
    clock = clock_service.now_payload()
    maintenance = maintenance_service.public_block_payload(svc["service_id"])
    try:
        rc_version = remote_config_service.get_version(svc["service_id"])
    except Exception:
        rc_version = 1

    return {
        "ok": True,
        "data_scope": (svc.get("feature_configs", {}).get("project") or {}).get("scope", "account"),
        "contract_version": CONTRACT_VERSION,
        "project_id": pid,
        "service_id": svc["service_id"],
        "env_key": svc.get("env_key") or ek,
        "config_version": svc.get("config_version") or 1,
        "feature_flags": merged_flags,
        "features": list_catalog(),
        "endpoints": {k: v.replace("{service_id}", svc["service_id"]) for k, v in endpoints.items()},
        "public_api_base": base,
        "auth_header_service": "X-Baas-Service-Id",
        "auth_header_key": "X-Baas-Api-Key",
        "realms": realms,
        "default_realm_id": default_realm.get("realm_id") or "",
        "realm_header": "X-Baas-Realm-Id",
        "server_time_unix_ms": clock.get("server_time_unix_ms"),
        "server_time_iso": clock.get("server_time_iso"),
        "timezone": clock.get("timezone"),
        "maintenance": maintenance,
        "remote_config_version": rc_version,
    }
