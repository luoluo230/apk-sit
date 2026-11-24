# -*- coding: utf-8 -*-
"""Client-readable remote config (separate from server-authoritative feature_configs)."""

from __future__ import annotations

from typing import Any, Dict

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.service_crud import feature_enabled, get_service


def _empty() -> Dict[str, Any]:
    return {"version": 1, "payload": {}, "updated_at": "", "updated_by": ""}


def get_remote_config(service_id: str) -> Dict[str, Any]:
    sid = str(service_id or "").strip()
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT version, payload_json, updated_at, updated_by FROM baas_remote_configs WHERE service_id=?",
            (sid,),
        ).fetchone()
    if not row:
        return _empty()
    return {
        "version": int(row["version"] or 1),
        "payload": _json_load(row["payload_json"], {}),
        "updated_at": str(row["updated_at"] or ""),
        "updated_by": str(row["updated_by"] or ""),
    }


def get_version(service_id: str) -> int:
    return int(get_remote_config(service_id).get("version") or 1)


def fetch_for_client(service_id: str, *, since_version: int = 0) -> Dict[str, Any]:
    if not feature_enabled(service_id, "remote_config"):
        return {"version": 0, "unchanged": True, "payload": {}, "disabled": True}
    row = get_remote_config(service_id)
    version = int(row.get("version") or 1)
    try:
        since = int(since_version or 0)
    except (TypeError, ValueError):
        since = 0
    if since >= version:
        return {"version": version, "unchanged": True}
    return {
        "version": version,
        "unchanged": False,
        "payload": row.get("payload") if isinstance(row.get("payload"), dict) else {},
        "updated_at": row.get("updated_at") or "",
    }


def put_remote_config(service_id: str, payload: Any, *, actor: str = "") -> Dict[str, Any]:
    sid = str(service_id or "").strip()
    if not get_service(sid):
        raise ValueError("休闲服务不存在")
    body = payload if isinstance(payload, dict) else {}
    current = get_remote_config(sid)
    version = int(current.get("version") or 1) + 1
    now = _now_iso()
    actor_name = str(actor or "").strip() or "system"
    init_db()
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO baas_remote_configs (service_id, version, payload_json, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(service_id) DO UPDATE SET
              version=excluded.version,
              payload_json=excluded.payload_json,
              updated_at=excluded.updated_at,
              updated_by=excluded.updated_by
            """,
            (sid, version, _json_dump(body), now, actor_name),
        )
    return {
        "version": version,
        "payload": body,
        "updated_at": now,
        "updated_by": actor_name,
    }
