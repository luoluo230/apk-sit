"""Agent registration and maintenance operations."""
import socket
from time import perf_counter
import uuid

from flask import session
from models.data import log_audit
from datetime import datetime, timezone

from flask import jsonify, request
from services.authz import admin_required
from services.ops.storage import create_agent_once, delete_agent_snapshots, save_agent_changes, update_device_agent
from services.ops.agent_scope import binding_keys, owned_by
from routes.ops import bp, deps as ops_helpers


def _wrong_agent():
    return jsonify(ok=False, error="agent_scope_mismatch", message="Agent 与当前项目或环境不匹配，请重新选择"), 409


def _duplicate_agent():
    return jsonify(ok=False, error="agent_id_in_use", message="Agent ID 已存在，请更换编号或编辑原记录"), 409


def _save_device_fields(record, payload, ports):
    def conflict():
        return jsonify(ok=False, error="device_agent_changed",
                       message="设备归属或 Agent 信息已变更，请刷新并重新选择"), 409

    if not record or not record.get("device_id"):
        return conflict()
    current = ops_helpers._normalize_agent_descriptor_v2(dict(record))
    expected = {key: current[key] for key in ("device_id", "display_name", "port", "desc")}
    if payload["expected_device_fields"] != expected:
        return conflict()
    if "port" not in ports or not all(isinstance(payload.get(k), str) for k in ("display_name", "desc")):
        return jsonify(ok=False, error="invalid_device_fields", message="请填写名称、端口和描述"), 400
    fields = dict(display_name=payload["display_name"].strip() or record["agent_id"],
                  port=ports["port"], desc=payload["desc"].strip())
    if not update_device_agent(record, fields):
        return conflict()
    log_audit("ops_platform_agents_upsert", f"agent_id={record['agent_id']}")
    return jsonify(ok=True, agent=dict(current, **fields))


@bp.route("/api/ops-platform/agents/upsert", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_agents_upsert():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    payload = request.get_json(silent=True) or {}
    agent_id = str(payload.get("agent_id") or "").strip()
    if not agent_id:
        return jsonify({"ok": False, "error": "missing_agent_id"}), 400
    reg = ops_helpers._load_agent_registry_v2()
    hit = reg.get(agent_id) if isinstance(reg.get(agent_id), dict) else {}
    if hit and not owned_by(hit, payload):
        return _wrong_agent()
    create_only = payload.get("create_only") is True
    if create_only and hit:
        return _duplicate_agent()
    ports = {}
    for key in ("port", "remote_game_server_port"):
        if key not in payload:
            continue
        try:
            value = int(str(payload[key] or 0))
            if not 0 <= value <= 65535:
                raise ValueError
        except ValueError:
            return jsonify(ok=False, error="OPS_AGENT_PORT_INVALID", error_code="OPS_AGENT_PORT_INVALID"), 400
        ports[key] = value
    if "expected_device_fields" in payload:
        return _save_device_fields(hit, payload, ports)
    create_if_missing = bool(payload.get("create_if_missing"))
    if not hit:
        if not create_only and not create_if_missing:
            return jsonify({"ok": False, "error": "agent_not_found"}), 404
        now = ops_helpers._now_iso()
        hit = {
            "agent_id": agent_id,
            "node_id": str(payload.get("node_id") or ""),
            "device_id": str(payload.get("device_id") or payload.get("host_name") or "unknown-device"),
            "host_name": str(payload.get("host_name") or ""),
            "project_id": str(payload.get("project_id") or ""),
            "env_key": ops_helpers._normalize_env_key(payload["env_key"]),
            "status": "UNKNOWN",
            "version": str(payload.get("version") or ""),
            "last_seen": "",
            "display_name": str(payload.get("display_name") or agent_id),
            "port": ports.get("port", 0),
            "remote_game_server_port": ports.get("remote_game_server_port", ports.get("port", 0)),
            "desc": str(payload.get("desc") or ""),
            "run_state": "UNKNOWN",
            "region": str(payload.get("region") or ""),
            "zone": str(payload.get("zone") or ""),
            "rack": str(payload.get("rack") or ""),
            "host_ip": str(payload.get("host_ip") or payload.get("host_name") or ""),
            "probe_status": "",
            "probe_at": "",
            "probe_rtt_ms": 0.0,
            "capabilities": payload.get("capabilities") if isinstance(payload.get("capabilities"), list) else [],
            "service_id": str(payload.get("service_id") or ""),
            "services": payload.get("services") if isinstance(payload.get("services"), list) else [],
            "metrics": payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {},
            "network": payload.get("network") if isinstance(payload.get("network"), dict) else {"endpoints": []},
            "updated_at": now,
            "transport": {"mode": "remote", "local_bus": {"enabled": False, "endpoint": "", "auth_mode": "token"}},
        }
    hit.update(ports)
    for k in ("host_name", "device_id", "project_id", "node_id", "region", "zone", "rack", "host_ip"):
        if k in payload:
            hit[k] = str(payload.get(k) or "")
    if "network" in payload and isinstance(payload.get("network"), dict):
        hit["network"] = payload.get("network")
    for k in ("display_name", "desc"):
        if k in payload:
            hit[k] = str(payload.get(k) or "")
    hit["updated_at"] = ops_helpers._now_iso()
    reg[agent_id] = ops_helpers._normalize_agent_descriptor_v2(hit)
    if create_only:
        if not create_agent_once(agent_id, reg[agent_id]):
            return _duplicate_agent()
    else:
        save_agent_changes({agent_id: reg[agent_id]})
    log_audit("ops_platform_agents_upsert", f"agent_id={agent_id}")
    return jsonify({"ok": True, "agent": reg[agent_id]})



@bp.route("/api/ops-platform/agents/probe", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_agents_probe():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    payload = request.get_json(silent=True) or {}
    agent_id = str(payload.get("agent_id") or "").strip()
    host = str(payload.get("host_name") or payload.get("ip") or "").strip()
    port_raw = payload.get("port")
    try:
        port = int(port_raw or 0)
    except Exception:
        port = 0
    if not host or port <= 0 or port > 65535:
        return jsonify({"ok": False, "error": "invalid_host_or_port", "message": "请提供有效的 IP 和端口"}), 400
    record = ops_helpers._load_agent_registry_v2().get(agent_id)
    if not record:
        return jsonify(ok=False, error="agent_not_found", message="请先保存 Agent 再探测"), 404
    if not owned_by(record, payload):
        return _wrong_agent()
    if host not in (record.get("host_ip"), record.get("host_name")) or port not in (
            record.get("port"), record.get("remote_game_server_port")):
        return jsonify(ok=False, error="probe_target_changed", message="请先保存探测地址再重试"), 409
    timeout_sec = 2.0
    start = perf_counter()
    ok = False
    err = ""
    try:
        with socket.create_connection((host, port), timeout=timeout_sec):
            ok = True
    except Exception as ex:
        err = str(ex)
    rtt = round((perf_counter() - start) * 1000, 1)
    hit = ops_helpers._load_agent_registry_v2().get(agent_id)
    if not owned_by(hit, payload) or any(hit.get(k) != record.get(k) for k in (
            "port", "remote_game_server_port", "host_name", "host_ip")):
        return _wrong_agent()
    now = ops_helpers._now_iso()
    hit.update(probe_status="PASS" if ok else "FAIL", probe_at=now, probe_rtt_ms=rtt, updated_at=now)
    save_agent_changes({agent_id: hit})
    return jsonify(ok=ok, agent_id=agent_id, host_name=host, port=port, rtt_ms=rtt,
                   probe_status=hit["probe_status"], error=err, message="连通性正常" if ok else "连通性失败 " + err)


@bp.route("/api/ops-platform/agents/restart", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_agents_restart():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    agent_id = str(payload.get("agent_id") or "").strip()
    if not agent_id:
        return jsonify({"ok": False, "error": "missing_agent_id"}), 400

    env_key = ops_helpers._normalize_env_key(payload["env_key"])
    record = ops_helpers._load_agent_registry_v2().get(agent_id)
    if record and not owned_by(record, payload):
        return _wrong_agent()
    detail = ops_helpers._build_agent_detail(project_id, agent_id, env_key=env_key, include="core")
    if not detail:
        return jsonify({"ok": False, "error": "agent_not_found", "error_code": "OPS_AGENT_NOT_FOUND"}), 404

    agent = detail.get("agent") if isinstance(detail.get("agent"), dict) else {}
    member_node_ids = [str(x or "").strip() for x in (detail.get("member_node_ids") or []) if str(x or "").strip()]
    dispatch_node_id = str(agent.get("node_id") or (member_node_ids[0] if member_node_ids else "")).strip()
    if not dispatch_node_id:
        return jsonify({"ok": False, "error": "missing_dispatch_node_id", "error_code": "OPS_AGENT_DISPATCH_NODE_MISSING"}), 400

    node = ops_helpers._resolve_ops_dispatch_node(project_id, dispatch_node_id, env_key)
    if not node:
        return jsonify({"ok": False, "error": "dispatch_node_not_found", "error_code": "OPS_AGENT_DISPATCH_NODE_MISSING"}), 404

    primary_agent_id = str(agent.get("agent_id") or agent_id).strip()
    if primary_agent_id != agent_id or node.get("id") != dispatch_node_id or not owned_by(node, payload):
        return _wrong_agent()
    req = {
        "project_id": project_id,
        "env_key": env_key,
        "node_id": dispatch_node_id,
        "action_type": "restart",
        "target": primary_agent_id or dispatch_node_id,
        "ticket_id": "OPS-AGENT-" + uuid.uuid4().hex[:8],
        "reason": "Agent 进程重启",
        "approver": str(session.get("user") or "admin"),
        "run_mode": "agent",
        "via_agent": True,
        "agent_id": primary_agent_id,
        "payload": {
            "run_mode": "agent",
            "project_id": project_id,
            "env_key": env_key,
            "desired_role": "agent",
            "desired_agent_id": primary_agent_id,
            "desired_service_id": "",
            "desired_server_id": "",
            "restart_current_agent": True,
            "launch_visible_console": bool(payload.get("launch_visible_console", True)),
        },
    }
    validation = ops_helpers._validate_ops_request(req, node)
    if not validation.get("ok"):
        return jsonify({"ok": False, "error": "validation_failed", "missing": validation.get("missing") or []}), 400

    from services.ops.runtime_approval import authorize_agent_command
    validation, held = authorize_agent_command(req, node, validation, "agent-restart")
    if held:
        return held
    result = ops_helpers._execute_validated(req, node, validation)
    if not result.get("ok"):
        return jsonify(
            {
                "ok": False,
                "error": "OPS_AGENT_RESTART_FAILED",
                "error_code": "OPS_AGENT_RESTART_FAILED",
                "message": str(result.get("message") or result.get("error") or "agent restart failed"),
            }
        ), 502
    return jsonify(
        {
            "ok": True,
            "agent_id": primary_agent_id,
            "node_id": dispatch_node_id,
            "job_id": ((result.get("data") or {}).get("job_id") if isinstance(result.get("data"), dict) else ""),
            "trace_id": str(result.get("trace_id") or ""),
            "launch_visible_console": bool(payload.get("launch_visible_console", True)),
        }
    )



@bp.route("/api/ops-platform/agents/probe-all", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_agents_probe_all():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    rows = [row for row in ops_helpers._agents_v2_for_project(project_id, payload["env_key"])
            if owned_by(row, payload)]
    probe_results = ops_helpers._probe_agents_batch(rows, timeout=2.0)
    reg = ops_helpers._load_agent_registry_v2()
    out: List[Dict[str, Any]] = []
    pass_count = 0
    fail_count = 0
    for item in rows:
        aid = str(item.get("agent_id") or "")
        host = str(item.get("probe_host") or item.get("host_name") or "").strip()
        port = int(item.get("remote_game_server_port") or item.get("port") or 0)
        pr = probe_results.get(aid) or {}
        ok = bool(pr.get("ok"))
        rtt_ms = float(pr.get("rtt_ms") or 0.0)
        err = str(pr.get("error") or "")
        method = str(pr.get("probe_method") or "tcp")
        hit = reg.get(aid) if isinstance(reg.get(aid), dict) else None
        if not owned_by(hit, payload):
            return _wrong_agent()
        if hit:
            hit["probe_status"] = "PASS" if ok else "FAIL"
            hit["probe_at"] = str(pr.get("probe_at") or ops_helpers._now_iso())
            hit["probe_rtt_ms"] = round(rtt_ms, 1)
            hit["updated_at"] = ops_helpers._now_iso()
            if ok and method == "cluster-embedded":
                hit["probe_source"] = "cluster-embedded"
            reg[aid] = ops_helpers._normalize_agent_descriptor_v2(hit)
        if ok:
            pass_count += 1
        else:
            fail_count += 1
        if ok:
            msg = "连通性正常" if method == "tcp" else "集群内嵌模块在线"
        else:
            msg = "连通性失败: " + (err or "unknown")
        out.append({
            "agent_id": aid,
            "host_name": host,
            "port": port,
            "ok": ok,
            "rtt_ms": round(rtt_ms, 1),
            "message": msg,
            "probe_method": method,
        })
    save_agent_changes({row["agent_id"]: reg[row["agent_id"]] for row in out})
    return jsonify({"ok": True, "project_id": project_id, "pass_count": pass_count, "fail_count": fail_count, "results": out})



@bp.route("/api/ops-platform/agents/probe-repair", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_agents_probe_repair():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    default_host = str(payload.get("default_host") or "127.0.0.1").strip() or "127.0.0.1"
    rows = [row for row in ops_helpers._agents_v2_for_project(project_id, payload["env_key"])
            if owned_by(row, payload)]
    reg = ops_helpers._load_agent_registry_v2()
    out: List[Dict[str, Any]] = []
    fixed = 0
    pass_count = 0
    fail_count = 0
    for item in rows:
        aid = str(item.get("agent_id") or "")
        hit = reg.get(aid) if isinstance(reg.get(aid), dict) else None
        if not owned_by(hit, payload):
            continue
        host = str(hit.get("host_name") or "").strip()
        if not host or host == "0.0.0.0":
            host = default_host
            hit["host_name"] = host
            fixed += 1
        port = int(hit.get("port") or 0)
        if port <= 0:
            port = int(hit.get("remote_game_server_port") or 0)
            if port > 0:
                hit["port"] = port
                fixed += 1
        ok = False
        msg = ""
        rtt_ms = 0.0
        if host and port > 0:
            start = perf_counter()
            try:
                with socket.create_connection((host, port), timeout=2.0):
                    ok = True
            except Exception as ex:
                ok = False
                msg = str(ex)
            rtt_ms = (perf_counter() - start) * 1000
        else:
            msg = "缺少 host/port"
        hit["probe_status"] = "PASS" if ok else "FAIL"
        hit["probe_at"] = ops_helpers._now_iso()
        hit["probe_rtt_ms"] = round(rtt_ms, 1)
        hit["updated_at"] = ops_helpers._now_iso()
        reg[aid] = ops_helpers._normalize_agent_descriptor_v2(hit)
        if ok:
            pass_count += 1
        else:
            fail_count += 1
        out.append({
            "agent_id": aid,
            "host_name": host,
            "port": port,
            "ok": ok,
            "rtt_ms": round(rtt_ms, 1),
            "message": ("连通性正常" if ok else ("连通性失败: " + (msg or "unknown"))),
        })
    save_agent_changes({row["agent_id"]: reg[row["agent_id"]] for row in out})
    return jsonify({"ok": True, "project_id": project_id, "fixed_count": fixed, "pass_count": pass_count, "fail_count": fail_count, "results": out})



@bp.route("/api/ops-platform/agents/cleanup-expired", methods=["POST"])
@admin_required("gm_ops")
def ops_platform_agents_cleanup_expired():
    if not ops_helpers._allow_ops_execute():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    payload = request.get_json(silent=True) or {}
    project_id = str(payload.get("project_id") or "").strip()
    ttl_hours_raw = payload.get("ttl_hours", 24)
    try:
        ttl_hours = int(ttl_hours_raw)
    except Exception:
        ttl_hours = 24
    if ttl_hours < 1:
        ttl_hours = 1
    if ttl_hours > 24 * 30:
        ttl_hours = 24 * 30
    ttl_sec = int(ttl_hours * 3600)

    reg = ops_helpers._load_agent_registry_v2()
    now_ts = datetime.now(timezone.utc).timestamp()
    expired = {}
    kept = 0

    for agent_id, row in list(reg.items()):
        if not isinstance(row, dict):
            continue
        aid = str(agent_id or "").strip()
        if not aid:
            continue
        if not owned_by(row, payload):
            continue
        last_seen_raw = str(row.get("last_seen") or "").strip()
        try:
            stamp = datetime.fromisoformat(last_seen_raw.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            last_seen_ts = stamp.timestamp()
        except (ValueError, OverflowError, OSError):
            kept += 1
            continue
        age = max(0, int(now_ts - last_seen_ts))
        if age > ttl_sec:
            expired[aid] = row
        else:
            kept += 1

    deleted_agent_ids = delete_agent_snapshots(expired)
    kept += len(expired) - len(deleted_agent_ids)
    bindings = ops_helpers._load_node_agent_bindings()
    service_bindings = ops_helpers._load_node_service_bindings()
    removed_bindings = 0
    removed_service_bindings = 0
    if deleted_agent_ids:
        for key in binding_keys(bindings, set(deleted_agent_ids), payload):
            bindings.pop(key)
            removed_bindings += 1
            if key in service_bindings:
                service_bindings.pop(key)
                removed_service_bindings += 1
        if removed_bindings:
            ops_helpers._save_node_agent_bindings(bindings)
        if removed_service_bindings:
            ops_helpers._save_node_service_bindings(service_bindings)
    log_audit(
        "ops_platform_agents_cleanup_expired",
        f"project={project_id}; env={payload['env_key']}; ttl_hours={ttl_hours}; deleted={len(deleted_agent_ids)}; unbound={removed_bindings}; unbound_service={removed_service_bindings}",
    )
    return jsonify(
        {
            "ok": True,
            "project_id": project_id,
            "ttl_hours": ttl_hours,
            "deleted_count": len(deleted_agent_ids),
            "removed_binding_count": removed_bindings,
            "removed_service_binding_count": removed_service_bindings,
            "kept_count": kept,
            "deleted_agent_ids": deleted_agent_ids[:80],
        }
    )
