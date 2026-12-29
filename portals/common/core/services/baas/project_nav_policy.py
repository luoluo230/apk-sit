# -*- coding: utf-8 -*-
"""Project shell / hub visibility by server_mode (single source of truth)."""

from __future__ import annotations

from typing import Any, Dict, FrozenSet, Set

from flask import has_request_context

from services.authz import get_visible_modules
from services.server_mode import project_server_mode

# Nav item ids under project groups
TOPOLOGY_ONLY: FrozenSet[str] = frozenset({
    "agent-control",
    "actions",
    "diagnostics",
})

BAAS_ONLY: FrozenSet[str] = frozenset({
    "casual-services",
    "baas-gm",
})

# Always keep for both modes when in project context (P6-01 release workbench ids)
SHARED_OK: FrozenSet[str] = frozenset({
    "project-home",
    "environment-runtime",
    "versions",
    "builds",
    "release-console",
    "release-orders",
    "download-center",
    "release-hub",
    "server-management",
    "community",
    "project-tasks",
    "project-docs",
    "approval-center",
    "change-governance",
    "audit-log",
    "project-settings",
    "test-devices",
    "project-channels",
})


def visible_nav_item_ids(project_id: str) -> Set[str]:
    mode = project_server_mode(project_id)
    visible = set(SHARED_OK)
    if mode == "casual_baas":
        visible |= set(BAAS_ONLY)
    else:
        visible |= set(TOPOLOGY_ONLY)
    return visible


def _authorized_ids(allowed: set[str]) -> set[str]:
    if not has_request_context():
        return allowed
    modules = {row[0] for row in get_visible_modules()}
    by_module = {
        "gm_ops": TOPOLOGY_ONLY | {"server-management", "change-governance"},
        "approval": {"approval-center"},
        "community": {"community"},
    }
    result = set(allowed) if "projects" in modules else set()
    for module, ids in by_module.items():
        if module in modules:
            result.update(allowed & ids)
        else:
            result.difference_update(ids)
    if "audit_log" not in modules:
        result.discard("audit-log")
    if "build" in modules:
        result.add("builds")
    return result


def filter_shell_groups(groups: list[dict], project_id: str) -> list[dict]:
    """Keep mode and request permissions separate: deep-link guards only use mode."""
    if not str(project_id or "").strip():
        return groups
    allowed = _authorized_ids(visible_nav_item_ids(project_id))
    out: list[dict] = []
    for group in groups:
        gid = str(group.get("id") or "")
        if gid in ("studio", "studio_admin"):
            if gid == "studio" and "project-home" not in allowed:
                group = {**group, "items": [it for it in group["items"] if it["id"] != "projects"]}
            out.append(group)
            continue
        items = [it for it in (group.get("items") or []) if str(it.get("id") or "") in allowed]
        if not items:
            continue
        row = dict(group)
        row["items"] = items
        if gid == "runtime_ops":
            row["label"] = "运行与运维"
        out.append(row)
    return out


def hub_tab_flags(project_id: str) -> Dict[str, Any]:
    # monitor_only=True ⇒ 项目内 Hub 仅监听/GM/区服，前端不渲染卡片 CRUD
    mode = project_server_mode(project_id) if project_id else "topology"
    if not project_id:
        return {
            "server_mode": "",
            "show_topology_tab": True,
            "show_baas_tab": False,
            "default_tab": "topology",
            "monitor_only": False,
        }
    if mode == "casual_baas":
        return {
            "server_mode": mode,
            "show_topology_tab": False,
            "show_baas_tab": True,
            "default_tab": "baas",
            "monitor_only": True,
        }
    return {
        "server_mode": mode,
        "show_topology_tab": True,
        "show_baas_tab": False,
        "default_tab": "topology",
        "monitor_only": False,
    }
