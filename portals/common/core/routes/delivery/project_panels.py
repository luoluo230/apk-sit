from __future__ import annotations
from typing import List
from data.platforms import get_platform_by_id, get_project_assigned_platform_ids, list_platform_catalog
from models.data import channels_db, get_channel_by_id, projects_db


def _channel_panel_context(project_id: str) -> dict:
    proj = projects_db.get(project_id) or {}
    raw_ids = proj.get("channels")
    if isinstance(raw_ids, list) and raw_ids:
        assigned_ids = [str(x).strip() for x in raw_ids if str(x).strip()]
    else:
        assigned_ids = [
            str(c.get("id") or "").strip()
            for c in (channels_db if isinstance(channels_db, list) else [])
            if str(c.get("id") or "").strip()
        ]
    raw_disabled = proj.get("disabled_channels")
    disabled_ids = (
        {str(x).strip() for x in raw_disabled if str(x).strip()}
        if isinstance(raw_disabled, list)
        else set()
    )
    assigned = []
    enabled_count = 0
    for cid in assigned_ids:
        row = get_channel_by_id(cid) or {}
        enabled = cid not in disabled_ids
        if enabled:
            enabled_count += 1
        assigned.append({
            "channel_id": cid,
            "channel_name": str(row.get("name") or cid),
            "enabled": enabled,
        })
    catalog = []
    for row in channels_db if isinstance(channels_db, list) else []:
        cid = str(row.get("id") or "").strip()
        if not cid:
            continue
        catalog.append({"channel_id": cid, "channel_name": str(row.get("name") or cid)})
    return {
        "assigned_channels": assigned,
        "assigned_channel_ids": assigned_ids,
        "channel_catalog": catalog,
        "channel_count": len(assigned),
        "channel_enabled_count": enabled_count,
        "channel_disabled_count": len(assigned) - enabled_count,
    }


def _platform_panel_context(project_id: str) -> dict:
    assigned_ids = get_project_assigned_platform_ids(project_id)
    proj = projects_db.get(project_id) or {}
    raw_disabled = proj.get("disabled_platforms")
    disabled_ids = (
        {str(x).strip().lower() for x in raw_disabled if str(x).strip()}
        if isinstance(raw_disabled, list)
        else set()
    )
    assigned = []
    enabled_count = 0
    for pid in assigned_ids:
        row = get_platform_by_id(pid) or {}
        enabled = pid not in disabled_ids
        if enabled:
            enabled_count += 1
        assigned.append({
            "platform_id": pid,
            "platform_name": str(row.get("name") or pid),
            "enabled": enabled,
        })
    catalog = []
    for row in list_platform_catalog():
        pid = str(row.get("id") or "").strip().lower()
        if not pid:
            continue
        catalog.append({"platform_id": pid, "platform_name": str(row.get("name") or pid)})
    return {
        "assigned_platforms": assigned,
        "assigned_platform_ids": assigned_ids,
        "platform_catalog": catalog,
        "platform_count": len(assigned),
        "platform_enabled_count": enabled_count,
        "platform_disabled_count": len(assigned) - enabled_count,
    }


def _project_members_context(project_id: str) -> dict:
    proj = projects_db.get(project_id) or {}
    roles = proj.get("member_roles") if isinstance(proj.get("member_roles"), dict) else {}
    created_by = str(proj.get("created_by") or "").strip()
    members: List[dict] = []
    seen: set[str] = set()

    def _append(username: str, default_role: str, kind: str) -> None:
        user = str(username or "").strip()
        if not user or user in seen:
            return
        members.append({
            "username": user,
            "role_label": str(roles.get(user) or default_role),
            "kind": kind,
        })
        seen.add(user)

    if created_by:
        _append(created_by, "项目负责人", "owner")
    for username in proj.get("editors") or []:
        _append(username, "编辑者", "editor")
    for username in proj.get("viewers") or []:
        _append(username, "查看者", "viewer")
    return {"project_members": members}
