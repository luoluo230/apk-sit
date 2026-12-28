# -*- coding: utf-8 -*-
"""Server-side telemetry emit (never raises into game paths when using emit_safe)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from services.baas.telemetry.event_names import source_allowed

_log = logging.getLogger("baas.telemetry.emit")


def emit(
    service_id: str,
    name: str,
    *,
    player_id: str = "",
    realm_id: str = "",
    props: Optional[Dict[str, Any]] = None,
    source: str = "server",
) -> Dict[str, Any]:
    """Emit one standard event via ingest. Raises ValueError on bad server event name."""
    from services.baas import telemetry_service

    event_name = str(name or "").strip()
    src = str(source or "server").strip().lower() or "server"
    if src == "server" and not source_allowed(event_name, "server"):
        raise ValueError(f"未登记的服务端事件：{event_name}")
    return telemetry_service.ingest_events(
        service_id,
        [
            {
                "name": event_name,
                "props": dict(props or {}),
                "source": src,
            }
        ],
        player_id=player_id,
        realm_id=realm_id,
        source_override=src,
        skip_client_whitelist=True,
    )


def emit_safe(
    service_id: str,
    name: str,
    *,
    player_id: str = "",
    realm_id: str = "",
    props: Optional[Dict[str, Any]] = None,
) -> None:
    """Best-effort emit for domain hooks; never breaks the main business path."""
    try:
        emit(service_id, name, player_id=player_id, realm_id=realm_id, props=props, source="server")
    except Exception as exc:
        _log.warning("telemetry emit failed service=%s name=%s err=%s", service_id, name, exc)
