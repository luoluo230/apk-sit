# -*- coding: utf-8 -*-
"""Client release pipeline — mark VersionCode acceptance (验收)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Tuple

from repositories.admin import versions_repo
from repositories.registry.version_row_repo import get_version_row_repository

ALLOWED = {"pending", "passed", "failed"}


def get_client_acceptance(row: Dict[str, Any] | None) -> Dict[str, Any]:
    raw = (row or {}).get("client_acceptance")
    if not isinstance(raw, dict):
        return {"status": "pending", "updated_at": "", "updated_by": ""}
    status = str(raw.get("status") or "pending").strip().lower()
    if status not in ALLOWED:
        status = "pending"
    return {
        "status": status,
        "updated_at": str(raw.get("updated_at") or ""),
        "updated_by": str(raw.get("updated_by") or ""),
        "note": str(raw.get("note") or ""),
    }


def set_client_acceptance(
    project_id: str,
    version_id: str,
    *,
    status: str,
    username: str = "admin",
    note: str = "",
) -> Tuple[Dict[str, Any], int]:
    vid = str(version_id or "").strip()
    st = str(status or "").strip().lower()
    if st not in ALLOWED:
        return {"ok": False, "error": "验收状态无效，仅支持 pending / passed / failed"}, 400
    from services.release.version_id_utils import resolve_version_row

    if "::" in vid and not vid.startswith(project_id + "::"):
        return {"ok": False, "error": "项目与版本不匹配"}, 400
    target = resolve_version_row(project_id, version_id=vid, rows=versions_repo.list_versions(project_id))
    if not target:
        return {"ok": False, "error": "VersionCode 不存在"}, 404
    if target.get("version_status") in {"archived", "disabled"}:
        return {"ok": False, "error": "归档或失效版本不可验收"}, 409
    if st == "passed" and not target.get("active_bundle_id") and not versions_repo.has_apk(project_id, target):
        return {"ok": False, "error": "尚无打包产物，不能标记验收通过"}, 400
    payload = {
        "status": st,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "updated_by": str(username or "admin"),
        "note": str(note or "").strip()[:500],
    }
    if not get_version_row_repository().update_if_unchanged(project_id, target, {"client_acceptance": payload}):
        return {"ok": False, "error": "版本已变化，请刷新后重新验收"}, 409
    return {"ok": True, "data": {"version_id": vid, "client_acceptance": payload}}, 200
