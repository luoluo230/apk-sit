# -*- coding: utf-8 -*-
"""Project capacity_tier read / upgrade-only write."""

from __future__ import annotations

from typing import Any, Dict, Tuple

from repositories.admin import projects_repo
from services.baas.scale_profiles import (
    can_upgrade,
    get_profile,
    normalize_tier,
    public_summary,
    require_tier,
)


def get_project_tier(project_id: str) -> Dict[str, Any]:
    proj = projects_repo.get_project(project_id) or {}
    tier = normalize_tier(proj.get("capacity_tier"))
    if not tier and str(proj.get("server_mode") or "") == "casual_baas":
        # Legacy BaaS projects default to S until upgraded.
        tier = "S"
    out: Dict[str, Any] = {
        "capacity_tier": tier or "",
        "server_mode": str(proj.get("server_mode") or "topology"),
        "profile": public_summary(tier) if tier else None,
    }
    return out


def upgrade_tier(project_id: str, target: str, *, actor: str = "") -> Dict[str, Any]:
    proj = projects_repo.get_project(project_id)
    if not proj:
        raise ValueError("项目不存在")
    if str(proj.get("server_mode") or "") != "casual_baas":
        raise ValueError("仅轻度 BaaS 项目可设置规模档")
    new_tier = require_tier(target)
    current = normalize_tier(proj.get("capacity_tier")) or "S"
    if new_tier == current:
        return get_project_tier(project_id)
    if not can_upgrade(current, new_tier):
        raise ValueError("规模档仅允许升档（S→M→L），不可降档")
    proj["capacity_tier"] = new_tier
    projects_repo.upsert_project(project_id, proj)
    _ = actor
    return get_project_tier(project_id)


def profile_for_project(project_id: str) -> Dict[str, Any]:
    row = get_project_tier(project_id)
    tier = row.get("capacity_tier") or "S"
    return get_profile(tier)
