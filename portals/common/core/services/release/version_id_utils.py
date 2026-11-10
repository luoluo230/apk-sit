# -*- coding: utf-8 -*-
"""Canonical VersionCode id helpers (bare hex vs project_id::hex)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional


def bare_version_id(version_id: str) -> str:
    return str(version_id or "").strip().split("::")[-1].strip()


def version_id_matches(stored: str, query: str, project_id: str = "") -> bool:
    a = str(stored or "").strip()
    b = str(query or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    a_bare = bare_version_id(a)
    b_bare = bare_version_id(b)
    if a_bare and a_bare == b_bare:
        return True
    pid = str(project_id or "").strip()
    if pid and (a == f"{pid}::{b_bare}" or b == f"{pid}::{a_bare}"):
        return True
    return False


def canonicalize_version_id(project_id: str, version_id: str) -> str:
    pid = str(project_id or "").strip()
    raw = str(version_id or "").strip()
    bare = bare_version_id(raw)
    if not bare:
        return ""
    if pid and "::" not in raw:
        return f"{pid}::{bare}"
    return raw


def _with_canonical_id(project_id: str, row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    raw = str(out.get("id") or out.get("version_id") or "").strip()
    if raw:
        out["id"] = canonicalize_version_id(project_id, raw)
    return out


def resolve_version_row(
    project_id: str,
    version_id: str = "",
    version_code: str = "",
    rows: Optional[Iterable[Any]] = None,
) -> Dict[str, Any]:
    pid = str(project_id or "").strip()
    if rows is None:
        from models.data import project_versions_db

        rows = project_versions_db.get(pid) or []
    items: List[Any] = list(rows or [])
    vid = str(version_id or "").strip()
    vcode = str(version_code or "").strip()
    if vid:
        for row in items:
            if not isinstance(row, dict):
                continue
            if version_id_matches(str(row.get("id") or row.get("version_id") or ""), vid, pid):
                return _with_canonical_id(pid, row)
    if vcode:
        for row in items:
            if not isinstance(row, dict):
                continue
            if str(row.get("version_code") or "") == vcode:
                return _with_canonical_id(pid, row)
    return {}
