# -*- coding: utf-8 -*-
"""Persist latest qualify reports per service."""

from __future__ import annotations

from typing import Any, Dict, Optional

from services.baas.helpers import _now_iso

_KEY_PREFIX = "baas_qualify_report"
_MEMORY: Dict[str, Dict[str, Any]] = {}


def _doc_key(service_id: str, kind: str) -> str:
    return f"{_KEY_PREFIX}:{kind}:{service_id}"


def save_report(service_id: str, kind: str, report: Dict[str, Any]) -> Dict[str, Any]:
    sid = str(service_id or "").strip()
    body = dict(report or {})
    body["saved_at"] = _now_iso()
    body["kind"] = str(kind or "")
    key = _doc_key(sid, kind)
    try:
        from models.db import set_json_document

        set_json_document(key, body)
    except Exception:
        _MEMORY[key] = body
    return body


def load_report(service_id: str, kind: str) -> Optional[Dict[str, Any]]:
    sid = str(service_id or "").strip()
    key = _doc_key(sid, kind)
    try:
        from models.db import get_json_document

        row = get_json_document(key, default=None)
        if isinstance(row, dict) and row:
            return row
    except Exception:
        pass
    return _MEMORY.get(key)
