# -*- coding: utf-8 -*-
from __future__ import annotations

from routes.ops.common import *  # noqa: F403
from flask import jsonify, redirect, render_template_string, request, session
from data.projects import can_view_project

from models.data import log_audit
from services.ops.runtime_approval import authorize_run
from services.ops.topology_service import node_disabled, require_idle, require_revision, topology_write
from services.ops.agent_scope import owned_by
from services.ops.sample_time import age_seconds
from services.authz import admin_required
from routes.ops import deps as ops_helpers
from routes.ops import bp
from routes.ops.topology_helpers import matches_requested_topology

@bp.route("/api/ops-platform/runtime/flow-control", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_runtime_flow_control():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维执行权限 (ops.platform.execute)"}), 403
    payload = request.get_json(silent=True) or {}
    op = str(payload.get("op") or "").strip().lower()
    if op not in ("start", "stop"):
        return jsonify({"ok": False, "error": "invalid_op", "message": "op must be start or stop"}), 400
    project_id = str(payload.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(payload.get("env_key") or "")
    topology_id = str(payload.get("topology_id") or "").strip()
    actor = str(session.get("user") or "admin")
    policy = ops_helpers._load_agent_policy()
    topo = ops_helpers._load_topology_scoped(project_id, env_key, topology_id)
    registry = topo.get("registry") if isinstance(topo.get("registry"), dict) else {}
    if not matches_requested_topology(registry, project_id, env_key, topology_id):
        return jsonify(ok=False, error="topology_mismatch", message="拓扑已变更，请重新核对项目和环境"), 409
    scoped_project_id = str(registry.get("project_id") or project_id or "")
    scoped_env_key = str(registry.get("env_key") or env_key or "production")
    scoped_topology_id = str(registry.get("topology_id") or topology_id or "")
    current_active = ops_helpers._runtime_active_for_scope(scoped_project_id, scoped_env_key, scoped_topology_id)
    freeze = ops_helpers._change_freeze_for_project(scoped_project_id)
    if op == "start" and freeze.get("active"):
        return jsonify({
            "ok": False,
            "error": "change_freeze_active",
            "message": "项目处于变更冻结窗口，禁止启动拓扑运行",
            "freeze_reason": str(freeze.get("reason") or ""),
        }), 423

    topo_nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    if op == "start":
        disabled = [n["id"] for n in topo_nodes if node_disabled(n)]
        if disabled:
            return jsonify(ok=False, error="node_disabled", node_ids=disabled,
                           message=f"节点 {disabled[0]} 已禁用，请恢复或移除后再启动全流程"), 409
    topo_edges = topo.get("edges") if isinstance(topo.get("edges"), list) else []
    node_ids: List[str] = [str(n.get("id") or "").strip() for n in topo_nodes if isinstance(n, dict) and str(n.get("id") or "").strip()]
    if not node_ids:
        return jsonify({"ok": False, "error": "empty_topology", "message": "当前项目没有可执行节点"}), 400

    run_id = "run-" + uuid.uuid4().hex[:12]
    if current_active.get("reason") == "stop_in_progress" or (
        op == "start" and (current_active.get("active") or current_active.get("reason") == "start_in_progress")
    ):
        return jsonify({"ok": False, "error": "topology_run_active", "message": "当前拓扑已有运行中的流程", "run_id": str(current_active.get("run_id") or "")}), 409

    action_type = "start" if op == "start" else "stop"
    now = ops_helpers._now_iso()
    logs: List[Dict[str, Any]] = []
    items: List[Dict[str, Any]] = []
    bindings = ops_helpers._load_scope_agent_bindings(scoped_topology_id)
    service_bindings = ops_helpers._load_scope_service_bindings(scoped_topology_id)
    scope = dict(project_id=scoped_project_id, env_key=scoped_env_key)
    reg_v2 = ops_helpers._load_agent_registry_v2()
    for nid in node_ids:
        aid = bindings.get(nid)
        if aid and not owned_by(reg_v2.get(aid), scope):
            return jsonify(ok=False, error="agent_scope_mismatch", node_id=nid,
                           message="Agent 绑定已失效，请在当前项目和环境中重新选择"), 409

    if ops_helpers._project_uses_runtime_topology(scoped_project_id):
        local_id = ops_helpers.CANONICAL_LOCAL_AGENT_ID
        if any((bindings.get(nid) or local_id) == local_id for nid in node_ids):
            agent = reg_v2.get(local_id) or {}
            if agent.get("project_id") and not owned_by(agent, scope):
                return jsonify(ok=False, error="local_agent_project_mismatch",
                               message="本机 Agent 已绑定其他项目或环境，请重新选择节点绑定"), 409
        run_obj = {
            "run_id": run_id,
            "project_id": scoped_project_id,
            "env_key": scoped_env_key,
            "topology_id": scoped_topology_id,
            "topology_name": str(registry.get("name") or ""),
            "op": op,
            "status": "running",
            "managed": True,
            "created_at": now,
            "updated_at": now,
            "items": [],
            "logs": [],
        }
        with topology_write():
            require_idle(registry, stopping=op == "stop")
            current = ops_helpers._load_topology_scoped(scoped_project_id, scoped_env_key, scoped_topology_id)
            require_revision(current, topo["meta"].get("updated_at", ""))
            if (bindings != ops_helpers._load_scope_agent_bindings(scoped_topology_id)
                    or service_bindings != ops_helpers._load_scope_service_bindings(scoped_topology_id)):
                return jsonify(ok=False, error="binding_changed", message="节点绑定已变更，请刷新后核对"), 409
            if op == "stop":
                ops_helpers._cancel_runtime_start_runs_for_scope(
                    scoped_project_id, scoped_env_key, scoped_topology_id, except_run_id=run_id
                )
            ops_helpers._upsert_runtime_run(run_obj)
        spawn = (ops_helpers._spawn_runtime_start_orchestration if op == "start"
                 else ops_helpers._spawn_runtime_stop_orchestration)
        try:
            cluster = spawn(run_id, scoped_project_id, scoped_env_key, scoped_topology_id,
                            topo_nodes, topo_edges, service_bindings, bindings, actor)
        except Exception:
            ops_helpers._runtime_run_patch(run_id, status="failed", logs_append=[{
                "ts": ops_helpers._now_iso(), "level": "error", "message": "编排任务未能启动",
            }])
            return jsonify(ok=False, error="runtime_spawn_failed", run_id=run_id,
                           message="编排任务未能启动，请核对配置后重试"), 500
        items = cluster.get("items") if isinstance(cluster.get("items"), list) else []
        logs = cluster.get("logs") if isinstance(cluster.get("logs"), list) else []
        return jsonify({
            "ok": True,
            "run_id": run_id,
            "status": "running",
            "project_id": scoped_project_id,
            "env_key": scoped_env_key,
            "topology_id": scoped_topology_id,
            "items": items,
            "logs": logs,
        })

    fresh_sec = max(20, int(policy.get("agent_online_fresh_sec") or 120))
    cluster_status = ops_helpers._fetch_cluster_runtime_status(
        [x for x in reg_v2.values() if isinstance(x, dict) and owned_by(x, scope)]
    )
    stop_node_ids = list(reversed(node_ids)) if op == "stop" else node_ids

    for nid in stop_node_ids:
        topo_node = next((x for x in topo_nodes if isinstance(x, dict) and str(x.get("id") or "") == nid), None)
        node = ops_helpers._build_runtime_node_from_topology_node(scoped_project_id, scoped_env_key, topo_node or {}, scoped_topology_id) if topo_node else None
        if not node:
            items.append({"node_id": nid, "status": "FAILED"})
            logs.append({"ts": ops_helpers._now_iso(), "level": "error", "node_id": nid, "message": "节点不存在，已跳过"})
            continue
        bound_agent = str(bindings.get(nid) or "")
        bound_desc = reg_v2.get(bound_agent) if bound_agent else None
        online = bool(bound_desc and str(bound_desc.get("status") or "").upper() in ("ONLINE", "READY", "RUNNING"))
        probe_ok = bool(bound_desc and str(bound_desc.get("probe_status") or "").upper() == "PASS")
        fresh = False
        hb_age = -1.0
        if bound_desc and bound_desc.get("last_seen"):
            age = age_seconds(bound_desc.get("last_seen"))
            if age is not None and age >= 0:
                hb_age = age
                fresh = age <= fresh_sec
        online = online and fresh and probe_ok
        use_agent_mode = online
        desired_role = str(node.get("role") or "")
        current_runtime = bound_desc.get("runtime") if isinstance(bound_desc, dict) and isinstance(bound_desc.get("runtime"), dict) else {}
        current_role = str(current_runtime.get("current_role") or current_runtime.get("role") or "")
        current_state = str(current_runtime.get("state") or (bound_desc or {}).get("run_state") or "").upper()
        cluster_live = bool(op == "start" and probe_ok and ops_helpers._cluster_state_is_online(cluster_status.get(nid)))
        if op == "start" and use_agent_mode and (
            cluster_live
            or (
                desired_role
                and current_role == desired_role
                and current_state in ("RUNNING", "ONLINE", "READY", "SUCCESS")
            )
            or (
                probe_ok
                and current_state in ("RUNNING", "ONLINE", "READY", "SUCCESS")
                and ops_helpers._is_embedded_cluster_agent(bound_desc or {"node_id": nid})
            )
        ):
            items.append({"node_id": nid, "job_id": "", "trace_id": "", "status": "SUCCESS", "mode": "agent-reuse"})
            msg = f"复用已运行服务: role={desired_role or current_role or '-'}; cluster={'live' if cluster_live else 'runtime'}"
            logs.append({"ts": ops_helpers._now_iso(), "level": "info", "node_id": nid, "message": msg})
            continue
        req = {
            "node_id": nid,
            "action_type": action_type,
            "target": nid,
            "ticket_id": "OPS-RUN-" + run_id,
            "topology_id": scoped_topology_id,
            "reason": "拓扑运行模式一键" + ("启动" if op == "start" else "停止"),
            "approver": actor,
            "run_mode": "agent" if use_agent_mode else "direct",
            "via_agent": bool(use_agent_mode),
            "payload": {
                "run_mode": "agent" if use_agent_mode else "direct",
                "desired_role": desired_role,
                "desired_agent_id": bound_agent if use_agent_mode else "",
                "desired_server_id": str(node.get("server_id") or ""),
                "switch_required": bool(op == "start" and use_agent_mode and desired_role and current_role and current_role != desired_role),
                "current_role": current_role,
                "launch_visible_console": bool(op == "start"),
            },
        }
        validation = authorize_run(req, node, actor, ops_helpers._validate_ops_request(req, node))
        if not validation.get("ok"):
            items.append({"node_id": nid, "status": "FAILED"})
            logs.append({"ts": ops_helpers._now_iso(), "level": "error", "node_id": nid, "message": "参数校验失败: " + ",".join(validation.get("missing") or [])})
            continue
        if validation.get("require_approval") and not validation.get("approved"):
            aid = validation["approval_id"]
            items.append({"node_id": nid, "status": "FAILED", "approval_id": aid})
            logs.append({"ts": ops_helpers._now_iso(), "level": "warn", "node_id": nid,
                         "message": f"需审批，未执行。审批单 {aid}"})
            continue
        if bool((req.get("payload") or {}).get("switch_required")):
            logs.append(
                {
                    "ts": ops_helpers._now_iso(),
                    "level": "warn",
                    "node_id": nid,
                    "message": f"远端Agent当前类型为 {current_role or '-'}，将先停止后切换到 {desired_role or '-'}",
                }
            )
        result = ops_helpers._execute_validated(req, node, validation)
        if not result.get("ok"):
            items.append({"node_id": nid, "status": "FAILED"})
            logs.append({"ts": ops_helpers._now_iso(), "level": "error", "node_id": nid, "message": str(result.get("message") or result.get("error") or "execute failed")})
            continue
        job_id = str(((result.get("data") or {}).get("job_id")) or "")
        trace_id = str(result.get("trace_id") or "")
        if use_agent_mode and job_id:
            items.append({"node_id": nid, "job_id": job_id, "trace_id": trace_id, "status": "PENDING", "mode": "agent"})
            logs.append({"ts": ops_helpers._now_iso(), "level": "info", "node_id": nid, "job_id": job_id, "message": "已入队: " + job_id})
        else:
            items.append({"node_id": nid, "job_id": "", "trace_id": trace_id, "status": "SUCCESS", "mode": "direct"})
            reason = "agent_missing"
            if bound_agent and not bound_desc:
                reason = "agent_not_registered"
            elif bound_desc and str(bound_desc.get("status") or "").upper() not in ("ONLINE", "READY", "RUNNING"):
                reason = "agent_status_" + str(bound_desc.get("status") or "UNKNOWN")
            elif bound_desc and str(bound_desc.get("probe_status") or "").upper() != "PASS":
                reason = "agent_probe_not_pass"
            elif bound_desc and not fresh:
                reason = "agent_heartbeat_stale"
            detail = f"未命中在线Agent，已走直连执行; reason={reason}; bound_agent={bound_agent or '-'}; hb_age_sec={(round(hb_age,1) if hb_age >= 0 else '-')}; fresh_sec={fresh_sec}"
            logs.append({"ts": ops_helpers._now_iso(), "level": "warn", "node_id": nid, "message": detail})

    run_obj = {
        "run_id": run_id,
        "project_id": scoped_project_id,
        "env_key": scoped_env_key,
        "topology_id": scoped_topology_id,
        "topology_name": str(registry.get("name") or ""),
        "op": op,
        "status": ("queued" if any(i["status"] == "PENDING" for i in items) else
                   "success" if items and all(i["status"] == "SUCCESS" for i in items) else "failed"),
        "created_at": now,
        "updated_at": ops_helpers._now_iso(),
        "items": items,
        "logs": logs,
    }
    ops_helpers._upsert_runtime_run(run_obj)
    return jsonify({"ok": True, "run_id": run_id, "status": run_obj.get("status"), "project_id": scoped_project_id, "env_key": scoped_env_key, "topology_id": scoped_topology_id, "items": items, "logs": logs})



@bp.route("/api/ops-platform/runtime/flow-status")
@admin_required("gm_ops")
def ops_platform_runtime_flow_status():
    if not ops_helpers._allow_ops_view():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维查看权限 (ops.platform.view)"}), 403
    run_id = str(request.args.get("run_id") or "").strip()
    run_obj = ops_helpers._find_runtime_run(run_id)
    if not run_obj:
        return jsonify({"ok": False, "error": "run_not_found"}), 404
    if not can_view_project(run_obj.get("project_id"), session.get("user")):
        return jsonify(ok=False, error="forbidden", message="没有该项目的查看权限"), 403
    if any(key in request.args for key in ("project_id", "env_key", "topology_id")):
        from routes.ops.topology_helpers import require_scoped_topology
        pid = request.args.get("project_id", "").strip()
        env = request.args.get("env_key", "").strip()
        tid = request.args.get("topology_id", "").strip()
        require_scoped_topology(pid, env, tid)
        if (pid != run_obj.get("project_id") or not tid or tid != run_obj.get("topology_id")
                or ops_helpers._normalize_env_key(env) != ops_helpers._normalize_env_key(run_obj.get("env_key"))):
            return jsonify(ok=False, error="run_scope_mismatch", message="运行记录不属于当前拓扑"), 409

    previous = str(run_obj.get("status") or "").lower()
    writable = not run_obj.get("managed") and previous in ("running", "queued", "pending")
    jobs = ops_helpers._load_agent_jobs() if writable else []
    job_map = {str(j.get("job_id") or ""): j for j in jobs if isinstance(j, dict) and j.get("job_id")}
    changed_logs: List[Dict[str, Any]] = []
    done = 0
    fail = 0
    approval_ids = []
    histogram = dict.fromkeys(("PENDING", "LEASED", "RUNNING", "SUCCESS", "FAILED", "TIMEOUT", "CANCELED", "SKIPPED"), 0)
    items = run_obj.get("items") if isinstance(run_obj.get("items"), list) else []
    created_at = str(run_obj.get("created_at") or "")
    run_age = age_seconds(created_at)
    timed_out = writable and run_age is not None and run_age > 90

    for item in items:
        if not isinstance(item, dict):
            continue
        job_id = str(item.get("job_id") or "")
        prev = str(item.get("status") or "PENDING")
        row = job_map.get(job_id) or {}
        cur = str(row.get("status") or prev or "PENDING").upper()
        if writable and job_id and timed_out and cur in ("PENDING", "LEASED", "RUNNING"):
            cur = "TIMEOUT"
        item["status"] = cur
        if cur in histogram:
            histogram[cur] += 1
        if cur in ("SUCCESS", "FAILED", "TIMEOUT", "CANCELED", "SKIPPED"):
            done += 1
        if cur in ("FAILED", "TIMEOUT", "CANCELED", "SKIPPED"):
            fail += 1
        if cur == "FAILED" and not job_id and item.get("approval_id"):
            approval_ids.append(item["approval_id"])
        if cur != prev:
            msg = f"{item.get('node_id')}: {prev} -> {cur}"
            changed_logs.append({"ts": ops_helpers._now_iso(), "level": "error" if cur in ("FAILED", "TIMEOUT", "CANCELED") else "info", "node_id": item.get("node_id"), "job_id": job_id, "message": msg})

    run_logs = run_obj.get("logs") if isinstance(run_obj.get("logs"), list) else []
    run_logs.extend(changed_logs)
    if len(run_logs) > 400:
        run_logs = run_logs[-400:]
    run_obj["logs"] = run_logs
    total = len([x for x in items if isinstance(x, dict)])
    if writable:
        status = "running" if done < total else ("failed" if not total or fail else "success")
        if changed_logs or status != previous:
            run_obj["status"] = status
            run_obj["updated_at"] = ops_helpers._now_iso()
            ops_helpers._upsert_runtime_run(run_obj)
    debug_obj = {
        "server_time": ops_helpers._now_iso(),
        "run_updated_at": run_obj.get("updated_at"),
        "timed_out": bool(timed_out),
        "status_histogram": histogram,
    }
    elapsed = None
    try:
        start = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        end = datetime.now(start.tzinfo) if run_obj.get("status") in ("pending", "queued", "running") else (
            datetime.fromisoformat(str(run_obj.get("finished_at") or run_obj.get("updated_at")).replace("Z", "+00:00")))
        elapsed = str(end - start).split(".")[0] if end >= start else None
    except (ValueError, TypeError, OverflowError):
        pass
    return jsonify({
        "ok": True,
        "run_id": run_obj.get("run_id"),
        "created_at": created_at,
        "duration_human": elapsed,
        "success": histogram["SUCCESS"],
        "running": histogram["RUNNING"],
        "warn": histogram["SKIPPED"],
        "project_id": str(run_obj.get("project_id") or ""),
        "env_key": str(run_obj.get("env_key") or ""),
        "topology_id": str(run_obj.get("topology_id") or ""),
        "topology_name": str(run_obj.get("topology_name") or ""),
        "op": run_obj.get("op"),
        "status": run_obj.get("status"),
        "done": done,
        "total": total,
        # Preserve the legacy terminal status and count for non-UI clients.
        "failed": fail - histogram["SKIPPED"],
        "approval_ids": approval_ids,
        "execution_failed": fail - histogram["SKIPPED"] - len(approval_ids),
        "items": items,
        "logs": run_logs[-120:],
        "debug": debug_obj,
    })



@bp.route("/api/ops-platform/runtime/active")
@admin_required("gm_ops")
def ops_platform_runtime_active():
    if not ops_helpers._allow_ops_view():
        return jsonify({"ok": False, "error": "forbidden", "message": "缺少运维查看权限 (ops.platform.view)"}), 403
    project_id = str(request.args.get("project_id") or "").strip()
    env_key = ops_helpers._normalize_env_key(request.args.get("env_key") or "")
    topology_id = str(request.args.get("topology_id") or "").strip()
    from routes.ops.topology_helpers import require_scoped_topology
    require_scoped_topology(project_id, env_key, topology_id)
    if not topology_id:
        topology_id = next((row.get("topology_id") for row in ops_helpers._load_topology_registry()
                            if row.get("project_id") == project_id
                            and ops_helpers._normalize_env_key(row.get("env_key")) == env_key), "")
    info = ops_helpers._runtime_active_for_scope(project_id, env_key, topology_id)
    return jsonify(ok=True, project_id=project_id, env_key=env_key, **info)
