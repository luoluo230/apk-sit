# -*- coding: utf-8 -*-
"""Topology route submodule."""
from __future__ import annotations

from routes.ops.common import *  # noqa: F403
from flask import jsonify, redirect, render_template_string, request, session

from models.data import create_approval, get_channels_for_project, log_audit, project_versions_db
from services.authz import admin_required
from services.ops.topology_service import require_editable, require_edit_mode, require_idle, require_revision, topology_write
from services.release.topology_binding_service import (
    build_topology_binding_picker,
    delete_topology_binding,
    delete_topology_binding_for_scope,
    list_topology_bindings,
    resolve_topology_binding,
    upsert_topology_binding,
)
from routes.ops import deps as ops_helpers
from routes.ops import bp
from routes.ops.topology_helpers import require_scoped_topology

from routes.ops.topology_helpers import project_binding_catalog, project_topology_catalog


@bp.route("/api/ops-platform/topology")
@admin_required("gm_ops")
def ops_platform_topology():
    if not ops_helpers._allow_ops_view():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维查看权限 (ops.platform.view)"}), 403
    project_id = str(request.args.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(request.args.get("env_key") or "")
    topology_id = str(request.args.get("topology_id") or "").strip()
    topo = ops_helpers._load_topology_scoped(project_id, env_key, topology_id)
    registry = topo.get("registry") if isinstance(topo.get("registry"), dict) else {}
    return jsonify({
        "ok": True,
        "project_id": str(registry.get("project_id") or project_id or ""),
        "env_key": str(registry.get("env_key") or env_key or ""),
        "topology_id": str(registry.get("topology_id") or topology_id or ""),
        "registry": registry,
        "topologies": topo.get("topologies") if isinstance(topo.get("topologies"), list) else [],
        "topology": {"nodes": topo.get("nodes") or [], "edges": topo.get("edges") or [], "meta": topo.get("meta") or {}},
        "node_count": len(topo.get("nodes") or []),
    })



@bp.route("/api/ops-platform/topology/workbench-mode", methods=["POST"])
@admin_required("gm_ops")
@topology_write()
def ops_platform_topology_workbench_mode():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维执行权限 (ops.platform.execute)"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(payload.get("env_key") or "")
    topology_id = str(payload.get("topology_id") or "").strip()
    workbench_mode = str(payload.get("workbench_mode") or "").strip().lower()
    locked_mode = str(payload.get("workbench_locked_mode") if payload.get("workbench_locked_mode") is not None else "").strip().lower()
    if workbench_mode and workbench_mode not in ("edit", "run", "test"):
        return jsonify({"ok": False, "error": "invalid_mode", "message": "无效的工作台模式"}), 400
    if locked_mode and locked_mode not in ("edit", "run", "test"):
        return jsonify({"ok": False, "error": "invalid_locked_mode", "message": "无效的锁定模式"}), 400
    scoped = ops_helpers._load_topology_scoped(project_id, env_key, topology_id)
    registry = scoped.get("registry") if isinstance(scoped.get("registry"), dict) else {}
    tid = str(registry.get("topology_id") or topology_id or "").strip()
    contents = ops_helpers._load_topology_contents()
    if not tid or not isinstance(contents.get(tid), dict):
        return jsonify(ok=False, error="topology_mismatch", topology_id=tid, message="该拓扑已失效，请重新选择"), 409
    if workbench_mode in ("edit", "test") or locked_mode in ("edit", "test"):
        require_idle(registry)
    meta = contents[tid].setdefault("meta", {})
    current_lock = meta.get("workbench_locked_mode") or ""
    expected_lock = payload.get("expected_locked_mode")
    stale_lock = expected_lock is not None and expected_lock != current_lock
    changing_locked_mode = current_lock and (
        (workbench_mode and workbench_mode != current_lock)
        or ("workbench_locked_mode" in payload and locked_mode != current_lock
            and (locked_mode or expected_lock != current_lock))
    )
    if stale_lock or changing_locked_mode:
        return jsonify(
            ok=False, error="mode_lock_conflict", message="模式锁已变更，请核对当前模式后再操作",
            workbench_mode=current_lock or meta.get("workbench_mode") or "edit",
            workbench_locked_mode=current_lock,
            workbench_mode_updated_at=meta.get("workbench_mode_updated_at") or "",
        ), 409
    if workbench_mode in ("edit", "run", "test"):
        meta["workbench_mode"] = workbench_mode
    if "workbench_locked_mode" in payload:
        meta["workbench_locked_mode"] = locked_mode if locked_mode in ("edit", "run", "test") else ""
        if locked_mode in ("edit", "run", "test"):
            meta["workbench_mode"] = locked_mode
    meta["workbench_mode_updated_at"] = ops_helpers._now_iso()
    ops_helpers._save_topology_contents(contents)
    saved_meta = meta
    log_audit(
        "ops_platform_topology_workbench_mode",
        f"topology={tid}; mode={saved_meta.get('workbench_mode')}; locked={saved_meta.get('workbench_locked_mode') or ''}",
    )
    return jsonify({
        "ok": True,
        "workbench_mode": str(saved_meta.get("workbench_mode") or "edit"),
        "workbench_locked_mode": str(saved_meta.get("workbench_locked_mode") or ""),
        "workbench_mode_updated_at": str(saved_meta.get("workbench_mode_updated_at") or ""),
    })



def _preserve_activation(stored, incoming):
    """Only the dedicated disable/restore action can change an existing node's switch."""
    previous = stored.get("ui") or {}
    ui = incoming.get("ui") if isinstance(incoming.get("ui"), dict) else {}
    if bool(previous.get("disabled")) != bool(ui.get("disabled")):
        return jsonify(ok=False, error="node_state_changed",
                       message="节点启用状态已变更，请刷新后重新编辑"), 409
    ui.pop("status_before_disable", None)
    if previous.get("disabled"):
        ui["status_before_disable"] = previous.get("status_before_disable") or "normal"
        incoming["bizStatus"] = "offline"


@bp.route("/api/ops-platform/topology/save", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_topology_save():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维执行权限 (ops.platform.execute)"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(payload.get("env_key") or "")
    topology_id = str(payload.get("topology_id") or "").strip()
    topo = payload.get("topology") if isinstance(payload.get("topology"), dict) else {}
    require_scoped_topology(project_id, env_key, topology_id)
    valid, errors = ops_helpers._validate_topology_contract(topo)
    if not valid:
        return jsonify({"ok": False, "error": "topology_contract_invalid", "message": "；".join(errors), "errors": errors}), 400
    with topology_write():
        ctx = ops_helpers._resolve_topology_context(project_id, env_key, topology_id)
        require_editable(dict(ctx["topology"], registry=ctx["row"]))
        existing = {n["id"]: n for n in ctx["topology"].get("nodes") or [] if isinstance(n, dict) and n.get("id")}
        for item in topo.get("nodes") or []:
            stored = existing.get(item["id"])
            if stored:
                error = _preserve_activation(stored, item)
                if error is not None:
                    return error
        registry = ctx.get("row") if isinstance(ctx.get("row"), dict) else {}
        metadata = topo.get("meta") if isinstance(topo.get("meta"), dict) else {}
        expected = payload.get("expected_revision", metadata.get("updated_at"))
        require_revision(ctx["topology"], expected)
        saved = ops_helpers._save_topology_scoped(str(registry.get("project_id") or project_id or ""), str(registry.get("env_key") or env_key or ""), str(registry.get("topology_id") or topology_id or ""), topo)
    pid = str(registry.get("project_id") or project_id or "")
    tid = str(registry.get("topology_id") or topology_id or "")
    agent_stat = ops_helpers._upsert_agents_from_topology(pid, saved.get("nodes") or [], env_key)
    purge_stat = {}
    saved_meta = saved.get("meta") if isinstance(saved.get("meta"), dict) else {}
    if saved_meta.get("runtime_topology") or ops_helpers._project_uses_runtime_topology(pid):
        purge_stat = ops_helpers._purge_design_demo_project_state(pid, tid)
    sync_result = ops_helpers._sync_topology_to_game_server(pid, str(registry.get("env_key") or env_key or ""), tid, str(session.get("user") or "admin"))
    canonical_stat = ops_helpers._consolidate_runtime_agents_to_canonical(pid)
    log_audit("ops_platform_topology_save", f"project={registry.get('project_id') or project_id}; env={registry.get('env_key') or env_key}; topology={registry.get('topology_id') or topology_id}; nodes={len((saved.get('nodes') or []))}; edges={len((saved.get('edges') or []))}")
    return jsonify({
        "ok": True,
        "message": "Topology saved",
        "topology": {"nodes": saved.get("nodes") or [], "edges": saved.get("edges") or [], "meta": saved.get("meta") or {}},
        "registry": saved.get("registry") if isinstance(saved.get("registry"), dict) else registry,
        "agents": agent_stat,
        "purge": purge_stat,
        "sync": sync_result,
        "canonical": canonical_stat,
    })



@bp.route("/api/ops-platform/topology/node/deployments")
@admin_required("gm_ops")
def ops_platform_node_deployments():
    if not ops_helpers._allow_ops_view():
        return jsonify(ok=False, error="forbidden"), 403
    keys = ("project_id", "env_key", "topology_id", "node_id")
    if any(len(request.args.getlist(key)) != 1 or not request.args[key].strip() for key in keys):
        return jsonify(ok=False, error="scope_required", message="请重新选择拓扑和节点"), 400
    project, env, topology, node = (request.args[key] for key in keys)
    env = ops_helpers._normalize_env_key(env)
    require_scoped_topology(project, env, topology)
    graph = ops_helpers._load_topology_scoped(project, env, topology)
    if not any(isinstance(n, dict) and n.get("id") == node for n in graph.get("nodes") or []):
        return jsonify(ok=False, error="node_not_found", message="节点已失效，请重新选择"), 404
    from services.ops.server_deploy_dispatch import node_deployments

    response = jsonify(ok=True, entries=node_deployments(project, env, topology, node))
    response.cache_control.no_store = True
    return response


@bp.route("/api/ops-platform/topology/node/update", methods=["POST"])
@admin_required("gm_ops")
@topology_write()
def ops_platform_topology_node_update():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维执行权限 (ops.platform.execute)"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(payload.get("env_key") or "")
    topology_id = str(payload.get("topology_id") or "").strip()
    node_id = str(payload.get("node_id") or "").strip()
    patch = payload.get("patch") if isinstance(payload.get("patch"), dict) else {}
    if not node_id:
        return jsonify({"ok": False, "error": "missing node_id"}), 400

    topo = ops_helpers._load_topology_scoped(project_id, env_key, topology_id)
    require_edit_mode(topo, payload.get("expected_revision"))
    registry = topo.get("registry") if isinstance(topo.get("registry"), dict) else {}
    target = None
    for item in topo.get("nodes") or []:
        if isinstance(item, dict) and str(item.get("id") or "") == node_id:
            target = item
            break
    if not target:
        return jsonify({"ok": False, "error": "node not found"}), 404

    if "ui" in patch:
        error = _preserve_activation(target, patch)
        if error is not None:
            return error
    ui = patch.get("ui")
    remote = ui.get("remote") if isinstance(ui, dict) else None
    for settings, field in ((patch, "daemon_port"), (remote, "port")):
        if not isinstance(settings, dict) or field not in settings:
            continue
        port = settings[field]
        if port is None or port == "":
            settings[field] = 0
        elif isinstance(port, bool) or not str(port).isascii() or not str(port).isdigit() or len(str(port)) > 5 or int(port) > 65535:
            return jsonify(ok=False, error="invalid_port", message="端口须为 1 至 65535 的整数，或留空"), 400
        else:
            settings[field] = int(port)
    if "role" in patch:
        target["role"] = str(patch.get("role") or "business")
    if "name" in patch:
        target["name"] = str(patch.get("name") or target.get("id") or "")
    if "kind" in patch:
        target["kind"] = ops_helpers._infer_node_kind(str(target.get("role") or "business"), str(patch.get("kind") or ""))
    for field in ("desc", "group", "notes"):
        if field in patch:
            target[field] = str(patch[field] or "")
    if "bizStatus" in patch:
        target["bizStatus"] = str(patch.get("bizStatus") or "normal")
    if "owner" in patch:
        target["owner"] = str(patch.get("owner") or "")
    if "x" in patch:
        try:
            target["x"] = float(patch.get("x"))
        except Exception:
            pass
    if "y" in patch:
        try:
            target["y"] = float(patch.get("y"))
        except Exception:
            pass
    if "tags" in patch and isinstance(patch.get("tags"), list):
        target["tags"] = patch.get("tags")
    if "preset_id" in patch:
        target["preset_id"] = str(patch.get("preset_id") or "").strip()
    if "daemon_start_cmd" in patch:
        target["daemon_start_cmd"] = str(patch.get("daemon_start_cmd") or "").strip()
    if "daemon_stop_cmd" in patch:
        target["daemon_stop_cmd"] = str(patch.get("daemon_stop_cmd") or "").strip()
    if "daemon_port" in patch:
        try:
            target["daemon_port"] = int(patch.get("daemon_port") or 0)
        except Exception:
            pass
    if "ui" in patch and isinstance(patch.get("ui"), dict):
        target["ui"] = patch.get("ui")
    if not isinstance(target.get("ui"), dict):
        target["ui"] = {}
    target["kind"] = ops_helpers._infer_node_kind(str(target.get("role") or "business"), str(target.get("kind") or ""))
    target["ui"]["ports"] = ops_helpers._normalize_ports(str(target.get("kind") or "standard"), target["ui"].get("ports"))
    saved = ops_helpers._save_topology_scoped(str(registry.get("project_id") or project_id or ""), str(registry.get("env_key") or env_key or ""), str(registry.get("topology_id") or topology_id or ""), topo)

    log_audit("ops_platform_topology_node_update", f"node={node_id}")
    return jsonify({"ok": True, "message": "节点属性已更新", "topology": {"nodes": saved.get("nodes") or [], "edges": saved.get("edges") or [], "meta": saved.get("meta") or {}}, "registry": saved.get("registry") if isinstance(saved.get("registry"), dict) else registry})



@bp.route("/api/ops-platform/topology/node/clone", methods=["POST"])
@admin_required("gm_ops")
@topology_write()
def ops_platform_topology_node_clone():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维执行权限 (ops.platform.execute)"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(payload.get("env_key") or "")
    topology_id = str(payload.get("topology_id") or "").strip()
    node_id = str(payload.get("node_id") or "").strip()
    if not node_id:
        return jsonify({"ok": False, "error": "missing_node_id"}), 400
    topo = ops_helpers._load_topology_scoped(project_id, env_key, topology_id)
    require_edit_mode(topo, payload.get("expected_revision"))
    registry = topo.get("registry") if isinstance(topo.get("registry"), dict) else {}
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    src = next((x for x in nodes if isinstance(x, dict) and str(x.get("id") or "") == node_id), None)
    if not src:
        return jsonify({"ok": False, "error": "node_not_found"}), 404
    from services.ops.topology_node_copy import copy_node

    clone = copy_node(src, nodes)
    new_id = clone["id"]
    nodes.append(clone)
    saved = ops_helpers._save_topology_scoped(str(registry.get("project_id") or project_id or ""), str(registry.get("env_key") or env_key or ""), str(registry.get("topology_id") or topology_id or ""), topo)
    log_audit("ops_platform_topology_node_clone", f"node={node_id}; clone={new_id}")
    return jsonify({"ok": True, "message": "节点已复制", "node_id": new_id, "topology": {"nodes": saved.get("nodes") or [], "edges": saved.get("edges") or [], "meta": saved.get("meta") or {}}, "registry": saved.get("registry") if isinstance(saved.get("registry"), dict) else registry})



@bp.route("/api/ops-platform/topology/node/disable", methods=["POST"])
@admin_required("gm_ops")
@topology_write()
def ops_platform_topology_node_disable():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维执行权限 (ops.platform.execute)"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(payload.get("env_key") or "")
    topology_id = str(payload.get("topology_id") or "").strip()
    node_id = str(payload.get("node_id") or "").strip()
    disabled = payload.get("disabled", True)
    if not isinstance(disabled, bool):
        return jsonify(ok=False, error="invalid_disabled", message="节点禁用状态无效"), 400
    topo = ops_helpers._load_topology_scoped(project_id, env_key, topology_id)
    require_edit_mode(topo, payload.get("expected_revision"))
    registry = topo.get("registry") if isinstance(topo.get("registry"), dict) else {}
    target = next((x for x in (topo.get("nodes") or []) if isinstance(x, dict) and str(x.get("id") or "") == node_id), None)
    if not target:
        return jsonify({"ok": False, "error": "node_not_found"}), 404
    ui = target.get("ui") if isinstance(target.get("ui"), dict) else {}
    if disabled and not ui.get("disabled"):
        ui["status_before_disable"] = target.get("bizStatus") or "normal"
        target["bizStatus"] = "offline"
    elif not disabled and ui.get("disabled"):
        target["bizStatus"] = ui.pop("status_before_disable", "normal")
    ui["disabled"] = disabled
    target["ui"] = ui
    saved = ops_helpers._save_topology_scoped(str(registry.get("project_id") or project_id or ""), str(registry.get("env_key") or env_key or ""), str(registry.get("topology_id") or topology_id or ""), topo)
    log_audit("ops_platform_topology_node_disable", f"node={node_id}; disabled={disabled}")
    return jsonify({"ok": True, "message": "节点状态已更新", "disabled": disabled, "topology": {"nodes": saved.get("nodes") or [], "edges": saved.get("edges") or [], "meta": saved.get("meta") or {}}, "registry": saved.get("registry") if isinstance(saved.get("registry"), dict) else registry})



@bp.route("/api/ops-platform/topology/node/logs")
@admin_required("gm_ops")
def ops_platform_topology_node_logs():
    if not ops_helpers._allow_ops_view():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    project_id = str(request.args.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(request.args.get("env_key") or "")
    topology_id = str(request.args.get("topology_id") or "").strip()
    node_id = str(request.args.get("node_id") or "").strip()
    limit = max(1, min(200, request.args.get("limit", 40, type=int)))
    topo = ops_helpers._load_topology_scoped(project_id, env_key, topology_id)
    registry = topo.get("registry") if isinstance(topo.get("registry"), dict) else {}
    node = next((x for x in (topo.get("nodes") or []) if isinstance(x, dict) and str(x.get("id") or "") == node_id), None)
    if not node:
        return jsonify({"ok": False, "error": "node_not_found"}), 404
    from services.ops.agent_scope import event_in_scope, job_in_scope

    tid = str(registry.get("topology_id") or topology_id or "")
    if not tid or not project_id or not request.args.get("env_key"):
        return jsonify(ok=False, error="scope_required", message="请选择项目、环境和拓扑"), 400
    jobs = []
    for item in reversed(ops_helpers._load_agent_jobs()):
        if not isinstance(item, dict) or item.get("node_id") != node_id or not job_in_scope(item, project_id, env_key):
            continue
        payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
        if (item.get("topology_id") or payload.get("topology_id")) == tid:
            jobs.append(item)
        if len(jobs) >= limit:
            break
    events = [item for item in ops_helpers._load_json_config(OPS_EVENT_LOG_KEY, [])
              if event_in_scope(item, project_id, env_key, tid) and item.get("node_id") == node_id][:limit]
    bindings = ops_helpers._load_scope_agent_bindings(str(registry.get("topology_id") or topology_id or ""))
    return jsonify({
        "ok": True,
        "node": node,
        "agent_id": str(bindings.get(node_id) or ""),
        "jobs": jobs,
        "events": events,
    })











