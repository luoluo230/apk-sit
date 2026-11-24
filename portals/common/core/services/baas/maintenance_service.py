# -*- coding: utf-8 -*-
"""Whole-service maintenance gate (orthogonal to realm open/close)."""

from __future__ import annotations

from typing import Any, Dict

from models.db import get_cursor, init_db
from services.baas.errors import BaasError
from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.service_crud import get_service


def _default_maintenance() -> Dict[str, Any]:
    return {
        "enabled": False,
        "message": "服务器维护中，请稍后再试",
        "allow_gm": True,
        "until_unix_ms": 0,
    }


def _read_ops_settings(service_id: str) -> Dict[str, Any]:
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT ops_settings_json FROM baas_services WHERE service_id=?",
            (str(service_id),),
        ).fetchone()
    if not row:
        return {}
    keys = row.keys() if hasattr(row, "keys") else []
    if "ops_settings_json" not in keys:
        return {}
    return _json_load(row["ops_settings_json"], {})


def get_maintenance(service_id: str) -> Dict[str, Any]:
    ops = _read_ops_settings(service_id)
    raw = ops.get("maintenance") if isinstance(ops.get("maintenance"), dict) else {}
    out = _default_maintenance()
    out["enabled"] = bool(raw.get("enabled"))
    if raw.get("message") is not None:
        out["message"] = str(raw.get("message") or out["message"])
    if "allow_gm" in raw:
        out["allow_gm"] = bool(raw.get("allow_gm"))
    try:
        out["until_unix_ms"] = int(raw.get("until_unix_ms") or 0)
    except (TypeError, ValueError):
        out["until_unix_ms"] = 0
    return out


def set_maintenance(service_id: str, patch: Dict[str, Any], *, actor: str = "") -> Dict[str, Any]:
    sid = str(service_id or "").strip()
    if not get_service(sid):
        raise ValueError("休闲服务不存在")
    current = get_maintenance(sid)
    body = patch if isinstance(patch, dict) else {}
    if "enabled" in body:
        current["enabled"] = bool(body.get("enabled"))
    if "message" in body:
        current["message"] = str(body.get("message") or "").strip() or _default_maintenance()["message"]
    if "allow_gm" in body:
        current["allow_gm"] = bool(body.get("allow_gm"))
    if "until_unix_ms" in body:
        try:
            current["until_unix_ms"] = int(body.get("until_unix_ms") or 0)
        except (TypeError, ValueError):
            current["until_unix_ms"] = 0
    ops = _read_ops_settings(sid)
    ops["maintenance"] = current
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        cur.execute(
            "UPDATE baas_services SET ops_settings_json=?, updated_at=? WHERE service_id=?",
            (_json_dump(ops), now, sid),
        )
    _ = actor
    return current


def public_block_payload(service_id: str) -> Dict[str, Any]:
    row = get_maintenance(service_id)
    return {
        "enabled": bool(row.get("enabled")),
        "message": str(row.get("message") or ""),
        "until_unix_ms": int(row.get("until_unix_ms") or 0),
    }


def assert_public_writes_allowed(service_id: str) -> None:
    row = get_maintenance(service_id)
    if not row.get("enabled"):
        return
    raise BaasError(
        "BAAS_MAINTENANCE",
        message=str(row.get("message") or "服务器维护中"),
        http_status=503,
        details=public_block_payload(service_id),
    )
