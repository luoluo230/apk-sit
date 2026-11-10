# -*- coding: utf-8 -*-
"""P6-01: role-inferred project landing path (no new RBAC engine)."""

from __future__ import annotations

from urllib.parse import quote, urlencode

from services.authz import can_access_module, current_user_info
from services.server_mode import project_server_mode


def project_landing_path(project_id: str, env_key: str = "development") -> str:
    """Return relative admin path after entering a project."""
    pid = quote(str(project_id or "").strip(), safe="")
    if not pid:
        return "/admin/projects"
    env = str(env_key or "").strip() or "development"
    q = urlencode({"env_key": env})
    mode = project_server_mode(str(project_id or "").strip())
    has_projects = can_access_module("projects")
    has_gm = can_access_module("gm_ops")
    info = current_user_info() or {}
    allowed = info.get("allowed_modules") or []
    role = str(info.get("role") or "")

    # Super/admin with projects → release main track
    if role in ("super_admin", "admin") or has_projects:
        if has_gm and not has_projects:
            return f"/admin/projects/{pid}/server-management?{q}"
        return f"/admin/projects/{pid}/versions?{q}"

    if mode == "casual_baas" and has_gm:
        return f"/admin/projects/{pid}/baas-gm?{q}"

    if has_gm:
        return f"/admin/projects/{pid}/server-management?{q}"

    if "*" in allowed:
        return f"/admin/projects/{pid}/versions?{q}"

    return f"/admin/projects/{pid}/overview?{q}"
