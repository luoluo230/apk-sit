# -*- coding: utf-8 -*-
"""Shared topology route helpers."""
from __future__ import annotations

from models.data import get_channels_for_project, project_versions_db
from services.release.topology_binding_service import list_topology_bindings
from routes.ops import deps as ops_helpers
from flask import jsonify, request, session
from data.projects import can_edit_project, can_view_project
from services.authz import is_super_admin_or_admin
from routes.ops import bp
from services.ops.topology_service import TopologyChanged, TopologyEditConflict, TopologyInProgress, TopologyMismatch


@bp.before_request
def check_topology_access():
    """Check project membership independently of the operations module grant."""
    user = session.get("user")
    if not user or request.method == "OPTIONS":
        return
    path = request.path
    if path in {"/api/ops-platform/control-plane/summary", "/api/ops-platform/deployment-catalog"} and not is_super_admin_or_admin():
        return jsonify(ok=False, error="forbidden", message="仅管理员可查看全局控制面"), 403
    if path in {
        "/api/ops-platform/events", "/api/ops-platform/diagnostics/summary", "/api/ops-platform/summary",
        "/api/ops-platform/change-governance/summary", "/api/ops-platform/change-governance/freeze",
        "/api/ops-platform/action-targets", "/api/ops-platform/action", "/api/ops-platform/node/daemon-action",
        "/api/ops-platform/node-onboarding", "/api/ops-platform/topology/node/deployments",
        "/api/ops-platform/topologies/create", "/api/ops-platform/topologies/copy",
        "/api/ops-platform/topology/apply-blueprint",
    } or path.startswith("/api/ops-platform/actions/"):
        data = request.args if request.method in ("GET", "HEAD") else request.get_json(silent=True)
        project_id = data.get("project_id") if isinstance(data, dict) else None
        env = data.get("env_key") if isinstance(data, dict) else None
        if not all(isinstance(x, str) and x.strip() and x == x.strip() for x in (project_id, env)):
            return jsonify(ok=False, error="scope_required", message="请选择项目和环境"), 400
        from models.data import projects_db
        from services.release.env_registry import require_environment

        if project_id not in projects_db:
            return jsonify(ok=False, error="project_not_found", message="项目不存在"), 404
        try:
            if require_environment(env, project_id=project_id) != ops_helpers._normalize_env_key(env):
                raise ValueError("请重新选择环境")
        except ValueError as exc:
            return jsonify(ok=False, error="invalid_environment", message=str(exc)), 400
    elif path.startswith("/api/projects/") and "/topolog" in path:
        project_id = request.view_args.get("project_id")
    elif path.startswith(("/api/ops-platform/topology/", "/api/ops-platform/topologies",
                          "/api/ops-platform/topology-bindings")) or path in {
        "/api/ops-platform/topology", "/api/ops-platform/runtime/active", "/api/ops-platform/runtime/flow-control",
        "/api/ops-platform/agents", "/api/ops-platform/agents/stream", "/api/ops-platform/cluster/sync",
        "/api/ops-platform/node/add-from-preset",
        "/api/ops-platform/agent/detail", "/api/ops-platform/agent/jobs", "/api/ops-platform/agent/audit",
        "/api/ops-platform/agents/devices", "/api/ops-platform/agents/upsert", "/api/ops-platform/agents/probe",
        "/api/ops-platform/agents/restart", "/api/ops-platform/agents/probe-all",
        "/api/ops-platform/agents/probe-repair", "/api/ops-platform/agents/cleanup-expired",
        "/api/ops-platform/services/upsert", "/api/ops-platform/services/delete",
        "/api/ops-platform/services/action", "/api/ops-platform/services/logs",
        "/api/ops-platform/services", "/api/ops-platform/overview",
        "/api/ops-platform/flow-smoke", "/api/ops-platform/stress-test", "/api/ops-platform/actions/execute",
        "/api/ops-platform/actions/validate", "/api/ops-platform/actions/approval",
    }:
        data = request.args if request.method in ("GET", "HEAD") else request.get_json(silent=True)
        project_id = data.get("project_id") if isinstance(data, dict) else None
        if request.method == "POST" and path.startswith(("/api/ops-platform/agents/", "/api/ops-platform/services/")):
            env = data.get("env_key") if isinstance(data, dict) else None
            if not all(isinstance(x, str) and x.strip() and x == x.strip() for x in (project_id, env)):
                return jsonify(ok=False, error="scope_required", message="请选择项目和环境"), 400
    else:
        return
    if is_super_admin_or_admin():
        return
    check = can_view_project if request.method in ("GET", "HEAD") else can_edit_project
    if not isinstance(project_id, str) or not project_id.strip() or not check(project_id, user):
        return jsonify(ok=False, error="forbidden", message="没有该项目的操作权限"), 403


@bp.errorhandler(TopologyInProgress)
def topology_transition(error):
    return jsonify(ok=False, error="topology_run_active", message=str(error), run_id=error.run_id), 409


@bp.errorhandler(TopologyChanged)
def topology_changed(error):
    return jsonify(ok=False, error="topology_changed", message=str(error)), 409


@bp.errorhandler(TopologyEditConflict)
def topology_edit_conflict(error):
    return jsonify(ok=False, error="not_edit_mode", message=str(error)), 409


@bp.errorhandler(TopologyMismatch)
def topology_unavailable(error):
    return jsonify(ok=False, error="topology_mismatch", topology_id=error.topology_id,
                   message=str(error)), 409


def require_scoped_topology(project_id, env_key, topology_id):
    if not topology_id:
        return
    if not str(project_id or "").strip() or not str(env_key or "").strip() or not any(
        row.get("topology_id") == topology_id
        for row in ops_helpers._list_topologies(project_id, env_key)
    ):
        raise TopologyMismatch(topology_id)


def project_topology_catalog(project_id: str):
    rows = ops_helpers._list_topologies(project_id, None)
    env_values = []
    seen_env = set()
    for item in ops_helpers._default_env_options() + [
        {"env_key": str(x.get("env_key") or ""), "label": str(x.get("env_label") or ops_helpers._env_label(x.get("env_key") or ""))}
        for x in rows
    ]:
        key = ops_helpers._normalize_env_key(item.get("env_key") or "")
        if key and key not in seen_env:
            seen_env.add(key)
            env_values.append({"env_key": key, "label": str(item.get("label") or ops_helpers._env_label(key))})
    return {"project_id": project_id, "count": len(rows), "topologies": rows, "environments": env_values}


def project_binding_catalog(project_id: str):
    return {
        "project_id": project_id,
        "bindings": list_topology_bindings(project_id),
        "topologies": ops_helpers._list_topologies(project_id, None),
        "channels": [
            {
                "channel_id": str(item.get("id") or "").strip(),
                "channel_name": str(item.get("name") or item.get("id") or "").strip(),
            }
            for item in (get_channels_for_project(project_id) or [])
            if str(item.get("id") or "").strip()
        ],
        "version_names": sorted(
            {
                str(item.get("version_name") or "").strip()
                for item in (project_versions_db.get(project_id) or [])
                if isinstance(item, dict) and str(item.get("version_name") or "").strip()
            }
        ),
    }


def matches_requested_topology(registry, project_id, env_key, topology_id):
    """A default selected for navigation must never receive another topology's command."""
    from services.ops.topology_service import _normalize_env_key

    return bool(
        registry and registry.get("topology_id")
        and (not project_id or registry.get("project_id") == project_id)
        and _normalize_env_key(registry.get("env_key")) == env_key
        and (not topology_id or registry.get("topology_id") == topology_id)
    )
