# -*- coding: utf-8 -*-
"""Lightweight game telemetry ingest + GM summary (P4-04 source + whitelist)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.service_crud import feature_enabled, get_feature_config
from services.baas.telemetry.event_names import CLIENT_EVENTS, is_client_event, is_known_event

MAX_EVENTS_PER_REQUEST = 50


def ingest_events(
    service_id: str,
    events: Any,
    *,
    player_id: str = "",
    realm_id: str = "",
    ip: str = "",
    source_override: Optional[str] = None,
    skip_client_whitelist: bool = False,
) -> Dict[str, Any]:
    sid = str(service_id or "").strip()
    if not feature_enabled(sid, "telemetry"):
        return {"accepted": 0, "noop": True}
    cfg = get_feature_config(sid, "telemetry")
    try:
        max_batch = int(cfg.get("max_batch") or MAX_EVENTS_PER_REQUEST)
    except (TypeError, ValueError):
        max_batch = MAX_EVENTS_PER_REQUEST
    max_batch = max(1, min(max_batch, 500))
    rows = events if isinstance(events, list) else []
    if len(rows) > max_batch:
        raise ValueError(f"单次最多上报 {max_batch} 条事件")
    if not rows:
        return {"accepted": 0}
    now = _now_iso()
    pid = str(player_id or "").strip()
    rid = str(realm_id or "").strip()
    ip_addr = str(ip or "").strip()
    default_source = str(source_override or "client").strip().lower() or "client"
    init_db()
    accepted = 0
    with get_cursor() as cur:
        for item in rows:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or item.get("event_name") or "").strip()
            if not name:
                continue
            src = str(item.get("source") or default_source).strip().lower() or default_source
            if not skip_client_whitelist and src != "client":
                raise ValueError("客户端不能上报服务端事件")
            if src not in ("server", "client"):
                src = default_source
            # Public client ingest: only dictionary client events.
            if not skip_client_whitelist and src == "client":
                if not is_client_event(name):
                    raise ValueError(f"未登记的客户端事件：{name}")
            elif skip_client_whitelist and src == "server" and not is_known_event(name):
                raise ValueError(f"未登记的服务端事件：{name}")
            props = item.get("props") if isinstance(item.get("props"), dict) else {}
            client_ts = str(item.get("client_ts") or item.get("ts") or "").strip()
            cur.execute(
                """
                INSERT INTO baas_telemetry_events (
                    service_id, player_id, realm_id, event_name, props_json,
                    client_ts, server_ts, ip, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, pid, rid, name[:128], _json_dump(props), client_ts, now, ip_addr, src),
            )
            accepted += 1
    return {"accepted": accepted, "client_events": sorted(CLIENT_EVENTS)}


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
            SELECT event_name, player_id, props_json, server_ts, client_ts, source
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
                "source": str(r["source"] or "") if "source" in r.keys() else "",
            }
            for r in samples
        ],
    }
