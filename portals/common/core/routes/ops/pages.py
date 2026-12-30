# -*- coding: utf-8 -*-
from __future__ import annotations

from urllib.parse import urlencode

from routes.ops.common import *  # noqa: F403
from flask import Response, abort, jsonify, redirect, render_template_string, request, session

from models.data import can_view_project, log_audit, projects_db
from data.projects import can_edit_project
from routes.project_scope import page_environment
from services.authz import admin_required
from routes.ops import deps as ops_helpers
from routes.ops import bp
from routes.ops.topology_helpers import require_scoped_topology
from services.ops.topology_service import TopologyMismatch

def _page_scope(project_id_override: str = ""):
    if project_id_override:
        if project_id_override not in projects_db:
            abort(404)
        if not can_view_project(project_id_override, session["user"]):
            abort(403)
        return project_id_override, page_environment(project_id_override), None, None
    missing = ops_helpers._ops_platform_redirect_to_runtime_project()
    if missing is not None:
        return None, None, None, missing
    project_id = ops_helpers._resolve_ops_project_id(request.args.get("project_id") or "")
    env_key = ops_helpers._resolve_ops_env_key(request.args.get("env_key") or "")
    return project_id, env_key, None, None


def _guard_topology_page(project_id: str, active_page: str, env_key: str):
    from services.baas.server_mode_route_guard import redirect_if_server_mode_blocks_page

    return redirect_if_server_mode_blocks_page(project_id, active_page, env_key)

@bp.route("/ops-assets/workbench.js")
def ops_platform_workbench_js():
    from services.ops.workbench_script import workbench_bytes

    compressed = request.accept_encodings.best_match(["gzip", "identity"]) == "gzip"
    response = Response(workbench_bytes(compressed), mimetype="application/javascript")
    if compressed:
        response.headers["Content-Encoding"] = "gzip"
    response.vary.add("Accept-Encoding")
    response.cache_control.no_cache = True
    response.add_etag()
    return response.make_conditional(request)


@bp.route("/admin/projects/<project_id>/ops")
@admin_required("gm_ops")
def ops_platform_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    try:
        from services.authz import can_access_module
        from services.baas.project_nav_policy import visible_nav_item_ids
        from services.release.env_registry import project_env_label

        content = ops_helpers._render_local_template(
            "ops_overview_page.html", project_id=project_id, env_key=env_key,
            project_name=projects_db[project_id].get("name") or project_id,
            env_label=project_env_label(project_id, env_key),
            topology_enabled="agent-control" in visible_nav_item_ids(project_id),
            projects_allowed=can_access_module("projects"),
            audit_allowed=can_access_module("audit_log"),
            approval_allowed=can_access_module("approval"),
        )
        return ops_helpers._render_ops_page(content, "项目运维总览", active_page="overview", project_id=project_id, env_key=env_key)
    except Exception:
        return ops_helpers._render_ops_page(
            '<section class="panel p-6"><h2 class="text-xl font-bold">项目运维总览</h2><p class="text-slate-600 mt-2">总览页面加载失败，请检查模板与静态资源。</p></section>',
            "项目运维总览",
            active_page="overview",
            project_id=project_id,
            env_key=env_key,
        )

@bp.route("/admin/projects/<project_id>/actions")
@admin_required("gm_ops")
def ops_platform_actions_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    blocked = _guard_topology_page(project_id, "actions", env_key)
    if blocked is not None:
        return blocked
    from services.authz import is_super_admin_or_admin
    admin = is_super_admin_or_admin()
    content = ops_helpers._render_local_template(
        "ops_actions_page.html", project_id=project_id, env_key=env_key, can_manage_policy=admin,
        can_execute=admin or can_edit_project(project_id, session["user"]),
    )
    return ops_helpers._render_ops_page(content, "动作执行中心", active_page="actions", project_id=project_id, env_key=env_key, breadcrumb_module="运行管理")


@bp.route("/admin/projects/<project_id>/topologies")
@admin_required("gm_ops")
def ops_platform_topology_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    blocked = _guard_topology_page(project_id, "topology", env_key)
    if blocked is not None:
        return blocked
    topology_id = ops_helpers._resolve_ops_topology_id(project_id, env_key, request.args.get("topology_id") or "")
    content = ops_helpers._render_local_template(
        "ops_topology_workspace_page.html",
        project_id=project_id,
        env_key=env_key,
        topology_id=topology_id,
    )
    return ops_helpers._render_ops_page(
        content, "拓扑管理",
        active_page="topology",
        project_id=project_id,
        env_key=env_key,
        topology_id=topology_id,
        breadcrumb_module="运行管理",
    )


@bp.route("/admin/projects/<project_id>/topology-bindings")
@admin_required("gm_ops")
def project_topology_bindings_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    target_env = env_key or "development"
    params = {"open_topology_drawer": "1"}
    if env_key:
        params["env_key"] = env_key
    channel_id = str(request.args.get("channel_id") or "").strip()
    platform = str(request.args.get("platform") or "").strip().lower()
    if channel_id:
        params["channel_id"] = channel_id
    if platform:
        params["platform"] = platform
    return redirect(f"/admin/projects/{project_id}/environments/{target_env}?{urlencode(params)}")


@bp.route("/admin/projects/<project_id>/topologies/canvas")
@admin_required("gm_ops")
def ops_platform_topology_canvas_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    blocked = _guard_topology_page(project_id, "topology", env_key)
    if blocked is not None:
        return blocked
    topology_id = ops_helpers._resolve_ops_topology_id(project_id, env_key, request.args.get("topology_id") or "")
    try:
        require_scoped_topology(project_id, env_key, topology_id)
    except TopologyMismatch as error:
        content = ops_helpers._render_local_template(
            "ops_topology_unavailable.html", project_id=project_id, env_key=env_key, message=str(error)
        )
        return ops_helpers._render_ops_page(
            content, "拓扑画布", active_page="topology", project_id=project_id, env_key=env_key
        )
    content = ops_helpers._render_local_template(
        "ops_topology_workbench.html",
        project_name=projects_db[project_id].get("name") or project_id,
        can_edit_topology=can_edit_project(project_id, session["user"]) and ops_helpers._allow_ops_execute(),
        project_id=project_id,
        env_key=env_key,
        topology_id=topology_id,
    )
    return ops_helpers._render_ops_page(
        content, "拓扑画布",
        active_page="topology",
        project_id=project_id,
        env_key=env_key,
        topology_id=topology_id,
        extra_css='<link rel="stylesheet" href="/static/ops_platform_topology_workbench.css?v=20261230-inspector-v39"><link rel="stylesheet" href="/static/topology_inspector.css?v=20261230-inspector-v39">',
        extra_js='<script src="/static/ops_platform_api.js?v=20261230-inspector-v39"></script>\n<script src="/ops-assets/workbench.js?v=20261230-inspector-v39"></script>',
    )



@bp.route("/admin/projects/<project_id>/diagnostics")
@admin_required("gm_ops")
def ops_platform_diagnostics_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    blocked = _guard_topology_page(project_id, "diagnostics", env_key)
    if blocked is not None:
        return blocked
    content = ops_helpers._render_local_template("ops_diagnostics_page.html", project_id=project_id, env_key=env_key)
    return ops_helpers._render_ops_page(content, "节点诊断中心", active_page="diagnostics", project_id=project_id, env_key=env_key, breadcrumb_module="运行管理")


@bp.route("/admin/projects/<project_id>/agents")
@admin_required("gm_ops")
def ops_platform_agent_control_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    blocked = _guard_topology_page(project_id, "agent-control", env_key)
    if blocked is not None:
        return blocked
    content = ops_helpers._render_local_template(
        "ops_agent_control_page.html", project_id=project_id, env_key=env_key,
        can_modify=can_edit_project(project_id, session["user"]) and ops_helpers._allow_ops_execute(),
    )
    return ops_helpers._render_ops_page(content, "Agent 控制面", active_page="agent-control", project_id=project_id, env_key=env_key, breadcrumb_module="运行管理")



@bp.route("/admin/projects/<project_id>/agent-device-local")
@admin_required("gm_ops")
def ops_platform_agent_device_local_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    blocked = _guard_topology_page(project_id, "agent-device-local", env_key)
    if blocked is not None:
        return blocked
    devices = request.args.getlist("device_id")
    device_id = devices[0].strip() if len(devices) == 1 else ""
    content = ops_helpers._render_local_template(
        "ops_agent_device_local_page.html", project_id=project_id, env_key=env_key, device_id=device_id,
        can_modify=can_edit_project(project_id, session["user"]) and ops_helpers._allow_ops_execute(),
    )
    return ops_helpers._render_ops_page(content, "设备 Agent 组", active_page="agent-device-local", project_id=project_id, env_key=env_key)



@bp.route("/admin/projects/<project_id>/agent-detail")
@admin_required("gm_ops")
def ops_platform_agent_detail_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    blocked = _guard_topology_page(project_id, "agent-detail", env_key)
    if blocked is not None:
        return blocked
    agent_id = str(request.args.get("agent_id") or "").strip()
    from flask import session

    current_username = str(session.get("username") or session.get("user") or "管理员")
    content = ops_helpers._render_local_template(
        "ops_agent_detail_page.html",
        project_id=project_id,
        env_key=env_key,
        agent_id=agent_id,
        current_username=current_username,
    )
    return ops_helpers._render_ops_page(content, "Agent 详情", active_page="agent-detail", project_id=project_id, env_key=env_key)



@bp.route("/admin/projects/<project_id>/change-governance")
@admin_required("gm_ops")
def ops_platform_change_governance_page(project_id: str = ""):
    project_id, env_key, _, redirect_resp = _page_scope(project_id)
    if redirect_resp is not None:
        return redirect_resp
    from services.authz import can_access_module
    from services.baas.project_nav_policy import visible_nav_item_ids
    content = ops_helpers._render_local_template(
        "ops_change_governance_page.html", project_id=project_id, env_key=env_key,
        topology_enabled="agent-control" in visible_nav_item_ids(project_id),
        approval_allowed=can_access_module("approval"),
    )
    return ops_helpers._render_ops_page(content, "发布与变更治理", active_page="change-governance", project_id=project_id, env_key=env_key, breadcrumb_module="治理与审计")
