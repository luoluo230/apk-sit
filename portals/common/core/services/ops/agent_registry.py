# -*- coding: utf-8 -*-
"""Agent registry merge, heartbeat, and stale handling."""

from __future__ import annotations

from services.ops import shared_bootstrap as _boot

globals().update({k: getattr(_boot, k) for k in dir(_boot) if not k.startswith("__")})

from services.ops.agent_registry_metrics import (  # noqa: E402
    _append_realtime_agent_sample,
    _apply_service_metrics_from_agent,
    _build_agent_metric_series,
    _device_metrics_snapshot,
    _ensure_agent_metrics_live,
    _extract_control_metrics,
    _inject_live_control_metrics,
    _latest_realtime_metric,
    _overlay_live_metrics,
    _parse_iso_ts,
    _realtime_metric_points,
    _sample_local_control_metrics,
)

from services.ops.agent_registry_detail import (  # noqa: E402
    _agent_detail_include_wants,
    _build_agent_detail,
    _item_matches_agent_scope,
    _parse_agent_detail_include,
)

from services.ops.agent_registry_jobs import (  # noqa: E402
    _agent_managed_service_ids,
    _agent_status_terminal,
    _desired_agent_upgrade,
    _enqueue_agent_job,
    _idempotency_key,
    _job_desired_service_id,
    _job_matches_agent,
    _parse_iso_datetime,
    _reconcile_agent_jobs,
)

from services.ops.agent_registry_listing import (  # noqa: E402
    _normalize_agent_descriptor_v2,
    _agents_v2_for_project,
    _services_for_project,
    _pick_primary_agent,
    _logical_agents_for_project,
)
from services.ops.agent_registry_detail import (  # noqa: E402
    _resolve_agent_from_node,
    _mark_duplicate_runtime_agents,
)




def _is_design_demo_agent_row(item: Dict[str, Any]) -> bool:
    if not isinstance(item, dict):
        return False
    aid = str(item.get("agent_id") or "").strip()
    nid = str(item.get("node_id") or "").strip()
    if aid in _DESIGN_DEMO_AGENT_IDS:
        return True
    if nid in _DESIGN_DEMO_NODE_IDS:
        return True
    if str(item.get("device_id") or "") == "device-game-01":
        return True
    for svc in item.get("services") if isinstance(item.get("services"), list) else []:
        if not isinstance(svc, dict):
            continue
        sid = str(svc.get("service_id") or "")
        if sid.startswith("svc-game-01-"):
            return True
    return False

def _service_dict_from_topology_node(project_id: str, node: Dict[str, Any], now: str = "") -> Dict[str, Any]:
    node_id = str(node.get("server_id") or node.get("id") or "").strip()
    contract = _resolve_node_contract_for_topology_node(node)
    role = str(node.get("role") or contract.get("role") or "business").strip().lower()
    if role == "admin":
        role = "ops"
    port = _resolve_topology_node_port(node, contract, None, None)
    ui = node.get("ui") if isinstance(node.get("ui"), dict) else {}
    network = ui.get("network") if isinstance(ui.get("network"), dict) else {}
    remote = ui.get("remote") if isinstance(ui.get("remote"), dict) else {}
    endpoints = network.get("endpoints") if isinstance(network.get("endpoints"), list) else []
    host = _resolve_agent_probe_host(None, None, node)
    if host in ("0.0.0.0", "*", ""):
        host = "127.0.0.1"
    if endpoints and host == DEFAULT_LOOPBACK:
        ep = str(endpoints[0] or "")
        if ":" in ep:
            host = ep.split(":")[0].strip() or host
    elif str(remote.get("host") or remote.get("probe_host") or "").strip():
        host = str(remote.get("host") or remote.get("probe_host") or "").strip()
    cluster_type = _cluster_type_for_contract(contract, role)
    relay_port = _cluster_relay_port_for_type(cluster_type, role)
    return {
        "service_id": node_id,
        "node_id": node_id,
        "agent_id": CANONICAL_LOCAL_AGENT_ID,
        "device_id": CANONICAL_LOCAL_DEVICE_ID,
        "project_id": str(project_id or ""),
        "env_key": _normalize_env_key(node.get("env_key") or node.get("env") or "production"),
        "display_name": str(node.get("name") or node_id),
        "service_type": role,
        "service_port": int(port or 0),
        "remote_game_server_port": int(port or 0),
        "probe_host": host,
        "cluster_relay_port": relay_port,
        "run_state": "UNKNOWN",
        "status": "UNKNOWN",
        "probe_status": "",
        "probe_rtt_ms": 0.0,
        "metrics": {},
        "endpoints": endpoints or ([f"{host}:{port}"] if port else []),
        "public_ports": {"gateway": 15050, "relay": relay_port} if relay_port else {"gateway": port if role == "gateway" else 0},
        "updated_at": now or _now_iso(),
        "registration_origin": "topology.save",
    }

def _service_dict_from_agent_member(item: Dict[str, Any]) -> Dict[str, Any]:
    node_id = str(item.get("node_id") or "").strip()
    sid = str(item.get("service_id") or node_id or item.get("agent_id") or "").strip()
    metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    return {
        "service_id": sid,
        "node_id": node_id or sid,
        "agent_id": CANONICAL_LOCAL_AGENT_ID,
        "device_id": CANONICAL_LOCAL_DEVICE_ID,
        "project_id": str(item.get("project_id") or ""),
        "env_key": _normalize_env_key(item.get("env_key") or item.get("env")),
        "display_name": str(item.get("display_name") or sid),
        "service_type": str(item.get("role") or item.get("category") or ""),
        "service_port": int(item.get("port") or item.get("remote_game_server_port") or 0),
        "remote_game_server_port": int(item.get("remote_game_server_port") or item.get("port") or 0),
        "run_state": str(item.get("run_state") or ""),
        "status": _effective_runtime_status(item.get("status"), item.get("run_state"), item.get("probe_status")),
        "probe_status": str(item.get("probe_status") or ""),
        "probe_rtt_ms": float(item.get("probe_rtt_ms") or 0.0),
        "metrics": metrics,
        "endpoints": ((item.get("network") or {}).get("endpoints") if isinstance(item.get("network"), dict) else []) or [],
        "updated_at": str(item.get("updated_at") or item.get("last_seen") or _now_iso()),
        "registration_origin": _member_registration_origin(item),
    }

def _ensure_canonical_local_agent(
    project_id: str,
    services: List[Dict[str, Any]],
    host: str = "127.0.0.1",
    ops_port: int = 5504,
) -> str:
    """一台设备一个 Agent，多个服务挂在 services 下。"""
    pid = str(project_id or "").strip()
    reg = _load_agent_registry_v2()
    now = _now_iso()
    hit = reg.get(CANONICAL_LOCAL_AGENT_ID) if isinstance(reg.get(CANONICAL_LOCAL_AGENT_ID), dict) else {}
    if not pid or hit.get("project_id") not in (None, "", pid):
        return ""
    environments = {_normalize_env_key(svc.get("env_key") or svc.get("env"))
                    for svc in services if isinstance(svc, dict) and (svc.get("env_key") or svc.get("env"))}
    env = next(iter(environments), _normalize_env_key(hit.get("env_key")))
    if len(environments) > 1 or (hit and _normalize_env_key(hit.get("env_key") or hit.get("env")) != env):
        return ""
    merged_services: Dict[str, Dict[str, Any]] = {}
    for svc in services or []:
        if not isinstance(svc, dict):
            continue
        sid = str(svc.get("service_id") or svc.get("node_id") or "").strip()
        if not sid:
            continue
        merged_services[sid] = dict(svc)
    runtime_topology = _project_uses_runtime_topology(pid)
    for svc in (hit.get("services") if isinstance(hit.get("services"), list) else []):
        if not isinstance(svc, dict):
            continue
        sid = str(svc.get("service_id") or svc.get("node_id") or "").strip()
        if runtime_topology and sid in _DESIGN_DEMO_NODE_IDS:
            continue
        if sid and sid not in merged_services:
            merged_services[sid] = dict(svc)
    service_rows = list(merged_services.values())
    for svc in service_rows:
        if str(svc.get("node_id") or "") == "ops-cn-1":
            ops_port = int(svc.get("service_port") or svc.get("remote_game_server_port") or ops_port or 5504)
            break
    payload = _normalize_agent_descriptor_v2(
        {
            "agent_id": CANONICAL_LOCAL_AGENT_ID,
            "device_id": CANONICAL_LOCAL_DEVICE_ID,
            "node_id": "",
            "host_name": host,
            "host_ip": host,
            "probe_host": host,
            "project_id": pid,
            "env_key": env,
            "status": str(hit.get("status") or "UNKNOWN"),
            "version": str(hit.get("version") or "canonical-local-v1"),
            "last_seen": str(hit.get("last_seen") or ""),
            "display_name": "本地 GameServer Agent",
            "port": int(ops_port or 5504),
            "remote_game_server_port": int(ops_port or 5504),
            "desc": "单 Agent 管理本机全部拓扑服务节点",
            "run_state": str(hit.get("run_state") or "UNKNOWN"),
            "probe_status": str(hit.get("probe_status") or ""),
            "probe_at": str(hit.get("probe_at") or ""),
            "probe_rtt_ms": float(hit.get("probe_rtt_ms") or 0.0),
            "capabilities": ["health_check", "start", "stop", "restart", "probe", "daemon"],
            "metrics": hit.get("metrics") if isinstance(hit.get("metrics"), dict) else {},
            "network": {"endpoints": [f"{host}:{ops_port}"] if ops_port else []},
            "transport": {
                "mode": "remote",
                "local_bus": {"enabled": True, "endpoint": f"pipe://{CANONICAL_LOCAL_DEVICE_ID}/{CANONICAL_LOCAL_AGENT_ID}", "auth_mode": "token"},
            },
            "registration_origin": "canonical.local",
            "services": service_rows,
            "updated_at": now,
        }
    )
    payload.pop("stale", None)
    payload.pop("stale_reason", None)
    payload.pop("superseded_by", None)
    reg[CANONICAL_LOCAL_AGENT_ID] = payload
    _save_agent_registry_v2(reg)
    return CANONICAL_LOCAL_AGENT_ID

def _consolidate_runtime_agents_to_canonical(project_id: str) -> Dict[str, Any]:
    """将 runtime 拓扑下的 per-node agent 合并为单 Agent + 多 services。"""
    pid = str(project_id or "").strip()
    if not pid or not _project_uses_runtime_topology(pid):
        return {"ok": False, "skipped": True}
    reg = _load_agent_registry_v2()
    canonical = reg.get(CANONICAL_LOCAL_AGENT_ID) or {}
    env = _normalize_env_key(canonical.get("env_key") or canonical.get("env"))
    services_map: Dict[str, Dict[str, Any]] = {}
    host = "127.0.0.1"
    ops_port = 5504
    stale_count = 0
    for aid, item in reg.items():
        if not isinstance(item, dict) or item.get("stale"):
            continue
        if aid != CANONICAL_LOCAL_AGENT_ID and item.get("registration_origin") == "runtime.agent":
            continue
        if item.get("project_id") != pid or _normalize_env_key(item.get("env_key") or item.get("env")) != env:
            continue
        if aid == CANONICAL_LOCAL_AGENT_ID:
            for svc in item.get("services") if isinstance(item.get("services"), list) else []:
                if isinstance(svc, dict):
                    sid = str(svc.get("service_id") or svc.get("node_id") or "").strip()
                    if sid:
                        services_map[sid] = dict(svc)
            continue
        nid = str(item.get("node_id") or "").strip()
        if not nid:
            continue
        svc = _service_dict_from_agent_member(item)
        services_map[str(svc.get("service_id") or nid)] = svc
        if nid == "ops-cn-1":
            ops_port = int(item.get("port") or item.get("remote_game_server_port") or ops_port)
        host = str(item.get("probe_host") or item.get("host_name") or item.get("host_ip") or host)
    if not services_map:
        return {"ok": False, "reason": "no_services"}
    if not _ensure_canonical_local_agent(pid, list(services_map.values()), host=host, ops_port=ops_port):
        return {"ok": False, "reason": "local_agent_project_mismatch"}
    reg = _load_agent_registry_v2()
    now = _now_iso()
    for aid, item in reg.items():
        if not isinstance(item, dict) or aid == CANONICAL_LOCAL_AGENT_ID:
            continue
        if item.get("project_id") != pid or _normalize_env_key(item.get("env_key") or item.get("env")) != env:
            continue
        nid = str(item.get("node_id") or "").strip()
        if item.get("registration_origin") != "runtime.agent" and nid and nid in services_map:
            item["stale"] = True
            item["stale_reason"] = "consolidated_to_canonical"
            item["superseded_by"] = CANONICAL_LOCAL_AGENT_ID
            item["updated_at"] = now
            stale_count += 1
    _save_agent_registry_v2(reg)
    return {"ok": True, "agent_id": CANONICAL_LOCAL_AGENT_ID, "services": len(services_map), "stale": stale_count}

def _upsert_agents_from_topology(project_id: str, nodes: List[Dict[str, Any]], env_key: str = "") -> Dict[str, Any]:
    """拓扑保存后同步到 canonical local agent 的 services 列表。"""
    pid = str(project_id or "").strip()
    if not pid:
        return {"updated": 0, "added": 0}
    now = _now_iso()
    services = []
    for node in nodes or []:
        if not isinstance(node, dict):
            continue
        node_id = str(node.get("server_id") or node.get("id") or "").strip()
        if not node_id:
            continue
        service = _service_dict_from_topology_node(pid, node, now)
        if env_key:
            service["env_key"] = _normalize_env_key(env_key)
        services.append(service)
    if _project_uses_runtime_topology(pid):
        if services and not _ensure_canonical_local_agent(pid, services):
            return {"updated": 0, "added": 0, "error": "local_agent_project_mismatch"}
        stat = _consolidate_runtime_agents_to_canonical(pid)
        return {"updated": len(services), "added": 0, "active": len(services), "canonical": stat}
    reg = _load_agent_registry_v2()
    added = 0
    updated = 0
    for svc in services:
        agent_id = f"agent-{svc['node_id']}"
        hit = reg.get(agent_id) if isinstance(reg.get(agent_id), dict) else None
        payload = _normalize_agent_descriptor_v2(
            {
                "agent_id": agent_id,
                "device_id": CANONICAL_LOCAL_DEVICE_ID,
                "host_name": "127.0.0.1",
                "probe_host": "127.0.0.1",
                "node_id": svc["node_id"],
                "project_id": pid,
                "env_key": _normalize_env_key(svc.get("env_key") or svc.get("env") or "production"),
                "status": "UNKNOWN",
                "display_name": svc["display_name"],
                "port": svc["service_port"],
                "remote_game_server_port": svc["remote_game_server_port"],
                "desc": svc["display_name"],
                "registration_origin": "topology.save",
                "updated_at": now,
            }
        )
        if hit:
            if (hit.get("project_id") != pid or _normalize_env_key(hit.get("env_key") or hit.get("env")) != payload["env_key"]
                    or hit.get("registration_origin") != "topology.save"):
                continue
            hit.update({k: v for k, v in payload.items() if k not in ("agent_id",)})
            hit.pop("stale", None)
            updated += 1
        else:
            reg[agent_id] = payload
            added += 1
    _save_agent_registry_v2(reg)
    return {"updated": updated, "added": added, "active": len(services)}

def _agent_token_for_node(node: Dict[str, Any]) -> str:
    tok = str(node.get("ops_write_key") or node.get("ops_read_key") or "").strip()
    # 如果数据库里的 node 没有 key，从默认 nodes 里取
    if not tok:
        for dn in _default_nodes():
            if str(dn.get("id") or "") == str(node.get("id") or ""):
                tok = str(dn.get("ops_write_key") or dn.get("ops_read_key") or "").strip()
                break
    return tok

def _auth_agent_node(node_id: str, token: str, cert_fp: str = "") -> Optional[Dict[str, Any]]:
    nid = str(node_id or "").strip()
    tok = str(token or "").strip()
    if not nid or not tok:
        return None
    node = _resolve_node(node_id=nid)
    if not node or node.get("id") != nid or not node.get("enabled", True):
        return None
    expected = _agent_token_for_node(node)
    if not expected or expected != tok:
        return None
    policy = _load_agent_policy()
    mtls_required = bool(policy.get("mtls_required"))
    allow_fp = node.get("agent_cert_fingerprints") if isinstance(node.get("agent_cert_fingerprints"), list) else []
    if mtls_required:
        fp = str(cert_fp or "").strip().lower()
        if not fp:
            return None
        if allow_fp:
            normalized = [str(x or "").strip().lower() for x in allow_fp if str(x or "").strip()]
            if normalized and fp not in normalized:
                return None
    return node

def _status_rank(status: str) -> int:
    value = str(status or "").upper()
    if value in ("DEGRADED", "ERROR", "FAILED"):
        return 4
    if value in ("OFFLINE", "TIMEOUT", "CANCELED"):
        return 3
    if value in ("MAINTENANCE", "STOPPED", "STOP"):
        return 2
    if value in ("ONLINE", "READY", "RUNNING", "SUCCESS"):
        return 1
    return 0

def _member_registration_origin(item: Dict[str, Any]) -> str:
    origin = str(item.get("registration_origin") or "").strip().lower()
    if origin:
        return origin
    if str(item.get("device_id") or "").strip() == "local-game-server":
        return "cluster.sync"
    if str(item.get("last_seen") or "").strip():
        return "runtime.agent"
    return "unknown"

def _effective_runtime_status(status: Any, run_state: Any, probe_status: Any = "") -> str:
    run = str(run_state or "").strip().upper()
    if run in ("STOPPED", "STOP"):
        return "STOPPED"
    probe = str(probe_status or "").strip().upper()
    if probe == "FAIL":
        return "OFFLINE"
    if run in ("RUNNING", "READY") and probe == "PASS":
        return "RUNNING"
    if run in ("STARTING", "STOPPING", "RESTARTING"):
        return run
    base = str(status or "").strip().upper()
    if base in ("STOPPED", "OFFLINE", "FAILED"):
        return base
    if probe == "PASS":
        return "ONLINE"
    if run in ("RUNNING", "READY"):
        return "UNKNOWN"
    if base:
        return base
    return "UNKNOWN"
