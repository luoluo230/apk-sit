# -*- coding: utf-8 -*-
"""Lightweight game telemetry ingest + GM summary."""

from __future__ import annotations

from typing import Any, Dict, List

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.service_crud import feature_enabled

MAX_EVENTS_PER_REQUEST = 50


def ingest_events(
    service_id: str,
    events: Any,
    *,
    player_id: str = "",
    realm_id: str = "",
    ip: str = "",
) -> Dict[str, Any]:
    sid = str(service_id or "").strip()
    if not feature_enabled(sid, "telemetry"):
        return {"accepted": 0, "noop": True}
    rows = events if isinstance(events, list) else []
    if len(rows) > MAX_EVENTS_PER_REQUEST:
        raise ValueError(f"单次最多上报 {MAX_EVENTS_PER_REQUEST} 条事件")
    if not rows:
        return {"accepted": 0}
    now = _now_iso()
    pid = str(player_id or "").strip()
    rid = str(realm_id or "").strip()
    ip_addr = str(ip or "").strip()
    init_db()
    accepted = 0
    with get_cursor() as cur:
        for item in rows:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or item.get("event_name") or "").strip()
            if not name:
                continue
            props = item.get("props") if isinstance(item.get("props"), dict) else {}
            client_ts = str(item.get("client_ts") or item.get("ts") or "").strip()
            cur.execute(
                """
                INSERT INTO baas_telemetry_events (
                    service_id, player_id, realm_id, event_name, props_json, client_ts, server_ts, ip
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, pid, rid, name[:128], _json_dump(props), client_ts, now, ip_addr),
            )
            accepted += 1
    return {"accepted": accepted}


def summarize(service_id: str, *, hours: int = 24, limit_samples: int = 20) -> Dict[str, Any]:
    from datetime import datetime, timedelta, timezone

    sid = str(service_id or "").strip()
    try:
        hrs = max(1, min(int(hours or 24), 168))
    except (TypeError, ValueError):
        hrs = 24
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hrs)).isoformat()
    init_db()
    with get_cursor() as cur:
        counts = cur.execute(
            """
            SELECT event_name, COUNT(*) AS cnt
            FROM baas_telemetry_events
            WHERE service_id=? AND server_ts >= ?
            GROUP BY event_name
            ORDER BY cnt DESC
            LIMIT 50
            """,
            (sid, cutoff),
        ).fetchall()
        samples = cur.execute(
            """
            SELECT event_name, player_id, props_json, server_ts, client_ts
            FROM baas_telemetry_events
            WHERE service_id=?
            ORDER BY id DESC
            LIMIT ?
            """,
            (sid, int(limit_samples)),
        ).fetchall()
    return {
        "hours": hrs,
        "by_event": [
            {"event_name": str(r["event_name"]), "count": int(r["cnt"] or 0)} for r in counts
        ],
        "recent": [
            {
                "event_name": str(r["event_name"]),
                "player_id": str(r["player_id"] or ""),
                "props": _json_load(r["props_json"], {}),
                "server_ts": str(r["server_ts"] or ""),
                "client_ts": str(r["client_ts"] or ""),
            }
            for r in samples
        ],
    }
