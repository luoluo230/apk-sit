# -*- coding: utf-8 -*-
"""P6-01: role-inferred project landing path (no new RBAC engine)."""

from __future__ import annotations

from urllib.parse import quote, urlencode

from services.authz import can_access_module


def project_landing_path(project_id: str, env_key: str = "development") -> str:
    """Return relative admin path after entering a project."""
    pid = quote(str(project_id or "").strip(), safe="")
    if not pid:
        return "/admin/projects"
    env = str(env_key or "").strip() or "development"
    q = urlencode({"env_key": env})
    if can_access_module("projects"):
        return f"/admin/projects/{pid}/versions?{q}"
    if can_access_module("gm_ops"):
        return f"/admin/projects/{pid}/server-management?{q}"
    raise PermissionError("无项目入口权限")
