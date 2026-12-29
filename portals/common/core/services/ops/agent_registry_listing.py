# -*- coding: utf-8 -*-
"""Agent registry normalize / project listing helpers."""

from __future__ import annotations

from services.ops import shared_bootstrap as _boot

globals().update({k: getattr(_boot, k) for k in dir(_boot) if not k.startswith("__")})

def _normalize_agent_descriptor_v2(item: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(item, dict):
        item = {}
    transport = item.get("transport") if isinstance(item.get("transport"), dict) else {}
    local_bus = transport.get("local_bus") if isinstance(transport.get("local_bus"), dict) else {}
    raw_metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    raw_control = raw_metrics.get("control") if isinstance(raw_metrics.get("control"), dict) else {}
    raw_business = raw_metrics.get("business") if isinstance(raw_metrics.get("business"), dict) else {}
    raw_flat = raw_metrics if raw_control == {} and raw_business == {} else {}
    runtime_metrics = item.get("runtime") if isinstance(item.get("runtime"), dict) else {}
    cpu_val = raw_control.get("cpu_percent", raw_flat.get("cpu_percent", raw_flat.get("cpu")))
    mem_val = raw_control.get("mem_percent", raw_flat.get("mem_percent", raw_flat.get("mem")))
    disk_val = raw_control.get("disk_percent", raw_flat.get("disk_percent", raw_flat.get("disk")))
    qps_val = raw_control.get("qps", raw_flat.get("qps", raw_flat.get("throughput_qps")))
    rtt_val = raw_control.get("rtt_ms", raw_flat.get("rtt_ms", raw_flat.get("latency_ms")))
    svc_cpu_val = raw_control.get("service_cpu_percent", raw_flat.get("service_cpu_percent"))
    svc_mem_val = raw_control.get("service_memory_mb", raw_flat.get("service_memory_mb"))
    if cpu_val is None:
        cpu_val = runtime_metrics.get("cpu_percent", runtime_metrics.get("cpu"))
    if mem_val is None:
        mem_val = runtime_metrics.get("mem_percent", runtime_metrics.get("mem"))
    if disk_val is None:
        disk_val = runtime_metrics.get("disk_percent", runtime_metrics.get("disk"))
    if qps_val is None:
        qps_val = runtime_metrics.get("qps", runtime_metrics.get("throughput_qps"))
    if rtt_val is None:
        rtt_val = runtime_metrics.get("rtt_ms", runtime_metrics.get("latency_ms"))
    try:
        cpu_num = max(0.0, min(100.0, float(cpu_val))) if cpu_val is not None else None
    except Exception:
        cpu_num = None
    try:
        mem_num = max(0.0, min(100.0, float(mem_val))) if mem_val is not None else None
    except Exception:
        mem_num = None
    try:
        disk_num = max(0.0, min(100.0, float(disk_val))) if disk_val is not None else None
    except Exception:
        disk_num = None
    try:
        qps_num = max(0.0, float(qps_val)) if qps_val is not None else None
    except Exception:
        qps_num = None
    try:
        rtt_num = max(0.0, float(rtt_val)) if rtt_val is not None else None
    except Exception:
        rtt_num = None
    try:
        svc_cpu_num = max(0.0, min(100.0, float(svc_cpu_val))) if svc_cpu_val is not None else None
    except Exception:
        svc_cpu_num = None
    try:
        svc_mem_num = max(0.0, float(svc_mem_val)) if svc_mem_val is not None else None
    except Exception:
        svc_mem_num = None
    biz_qps_val = raw_business.get("qps", raw_flat.get("business_qps"))
    biz_p95_val = raw_business.get("rtt_p95_ms", raw_flat.get("business_rtt_p95_ms"))
    biz_p99_val = raw_business.get("rtt_p99_ms", raw_flat.get("business_rtt_p99_ms"))
    biz_err_val = raw_business.get("error_rate", raw_flat.get("business_error_rate"))
    biz_conn_val = raw_business.get("conn", raw_flat.get("business_conn"))
    try:
        biz_qps_num = max(0.0, float(biz_qps_val)) if biz_qps_val is not None else None
    except Exception:
        biz_qps_num = None
    try:
        biz_p95_num = max(0.0, float(biz_p95_val)) if biz_p95_val is not None else None
    except Exception:
        biz_p95_num = None
    try:
        biz_p99_num = max(0.0, float(biz_p99_val)) if biz_p99_val is not None else None
    except Exception:
        biz_p99_num = None
    try:
        biz_err_num = max(0.0, float(biz_err_val)) if biz_err_val is not None else None
    except Exception:
        biz_err_num = None
    try:
        biz_conn_num = max(0.0, float(biz_conn_val)) if biz_conn_val is not None else None
    except Exception:
        biz_conn_num = None
    return {
        "agent_id": str(item.get("agent_id") or ""),
        "device_id": str(item.get("device_id") or ""),
        "host_name": str(item.get("host_name") or item.get("hostname") or ""),
        "host_ip": str(item.get("host_ip") or item.get("host_name") or item.get("hostname") or ""),
        "region": str(item.get("region") or ""),
        "zone": str(item.get("zone") or ""),
        "rack": str(item.get("rack") or ""),
        "node_id": str(item.get("node_id") or ""),
        "project_id": str(item.get("project_id") or ""),
        "env_key": _normalize_env_key(item.get("env_key") or item.get("env") or "production"),
        "status": str(item.get("status") or "UNKNOWN").upper(),
        "version": str(item.get("version") or ""),
        "os": str(item.get("os") or "")[:160],
        "arch": str(item.get("arch") or "")[:32],
        "install_time": str(item.get("install_time") or "")[:48],
        "last_seen": str(item.get("last_seen") or ""),
        "display_name": str(item.get("display_name") or item.get("agent_id") or ""),
        "port": int(item.get("port") or 0),
        "remote_game_server_port": int(item.get("remote_game_server_port") or item.get("port") or 0),
        "desc": str(item.get("desc") or ""),
        "run_state": str(item.get("run_state") or ""),
        "probe_status": str(item.get("probe_status") or ""),
        "probe_at": str(item.get("probe_at") or ""),
        "probe_rtt_ms": float(item.get("probe_rtt_ms") or 0.0),
        "capabilities": item.get("capabilities") if isinstance(item.get("capabilities"), list) else [],
        "service_id": str(item.get("service_id") or ""),
        "services": item.get("services") if isinstance(item.get("services"), list) else [],
        "network": item.get("network") if isinstance(item.get("network"), dict) else {"endpoints": []},
        "transport": {
            "mode": str(transport.get("mode") or "remote").lower(),
            "local_endpoint": str(local_bus.get("endpoint") or transport.get("local_endpoint") or ""),
            "local_enabled": bool(local_bus.get("enabled", True)),
            "local_auth_mode": str(local_bus.get("auth_mode") or "token"),
            "degraded": bool(transport.get("degraded", False)),
            "degrade_reason": str(transport.get("degrade_reason") or ""),
        },
        "metrics": {
            "control": {
                "cpu_percent": cpu_num,
                "mem_percent": mem_num,
                "disk_percent": disk_num,
                "qps": qps_num,
                "rtt_ms": rtt_num,
                "service_cpu_percent": svc_cpu_num,
                "service_memory_mb": svc_mem_num,
                "updated_at": str(raw_control.get("updated_at") or raw_flat.get("updated_at") or runtime_metrics.get("updated_at") or item.get("last_seen") or ""),
                "source": str(raw_control.get("source") or raw_flat.get("source") or runtime_metrics.get("source") or "agent"),
            },
            "business": {
                "qps": biz_qps_num,
                "rtt_p95_ms": biz_p95_num,
                "rtt_p99_ms": biz_p99_num,
                "error_rate": biz_err_num,
                "conn": biz_conn_num,
                "updated_at": str(raw_business.get("updated_at") or item.get("last_seen") or ""),
                "source": str(raw_business.get("source") or "missing"),
            },
            "cpu_percent": cpu_num,
            "mem_percent": mem_num,
            "disk_percent": disk_num,
            "qps": qps_num,
            "rtt_ms": rtt_num,
            "updated_at": str(raw_control.get("updated_at") or raw_flat.get("updated_at") or runtime_metrics.get("updated_at") or item.get("last_seen") or ""),
            "source": str(raw_control.get("source") or raw_flat.get("source") or runtime_metrics.get("source") or "agent"),
        },
        "updated_at": str(item.get("updated_at") or ""),
        # cluster sync 附加字段
        "stale": bool(item.get("stale", False)),
        "stale_reason": str(item.get("stale_reason") or ""),
        "superseded_by": str(item.get("superseded_by") or ""),
        "registration_origin": str(item.get("registration_origin") or ""),
        "config_state": str(item.get("config_state") or "").upper(),
        "category": str(item.get("category") or "").strip(),
        "role": str(item.get("role") or "").strip(),
        "probe_host": str(item.get("probe_host") or item.get("host_name") or "").strip(),
        "probe_source": str(item.get("probe_source") or "").strip(),
        "probe_proto": str(item.get("probe_proto") or "tcp").strip().lower(),
    }

def _agents_v2_for_project(project_id: str = "", env_key: str = "") -> List[Dict[str, Any]]:
    rows = _load_agent_registry_v2()
    out: List[Dict[str, Any]] = []
    pid = str(project_id or "").strip()
    env = _normalize_env_key(env_key) if str(env_key or "").strip() else ""
    for v in rows.values():
        if not isinstance(v, dict):
            continue
        item = _normalize_agent_descriptor_v2(v)
        if pid and item.get("project_id") != pid:
            continue
        if env and not _agent_matches_env(item, env):
            continue
        if pid and _project_uses_runtime_topology(pid) and _is_design_demo_agent_row(item):
            continue
        if pid and _project_uses_runtime_topology(pid):
            aid = str(item.get("agent_id") or "").strip()
            if aid != CANONICAL_LOCAL_AGENT_ID and item.get("registration_origin") != "runtime.agent":
                nid = str(item.get("node_id") or "").strip()
                if nid.endswith("-cn-1") or (aid.startswith("agent-") and aid.endswith("-cn-1")):
                    continue
        if item.get("stale"):
            continue
        item["registration_origin"] = _member_registration_origin(item)
        out.append(item)
    return out

def _service_row_from_parts(sid: str, agent: Dict[str, Any], src: Dict[str, Any], source: str) -> Dict[str, Any]:
    if source == "agent.services":
        metrics = src.get("metrics") if isinstance(src.get("metrics"), dict) else {}
        endpoints = src.get("endpoints") if isinstance(src.get("endpoints"), list) else []
        service_type = str(src.get("service_type") or src.get("type") or "")
        service_port = int(src.get("service_port") or src.get("port") or 0)
        remote_port = int(src.get("remote_game_server_port") or src.get("service_port") or src.get("port") or agent.get("remote_game_server_port") or 0)
        node_id = str(src.get("node_id") or sid)
    else:
        raw_m = src.get("metrics") if isinstance(src.get("metrics"), dict) else {}
        metrics = raw_m.get("business") if isinstance(raw_m.get("business"), dict) else raw_m
        net = agent.get("network") if isinstance(agent.get("network"), dict) else {}
        endpoints = net.get("endpoints") if isinstance(net.get("endpoints"), list) else []
        service_type = str(agent.get("role") or agent.get("node_id") or "")
        service_port = int(agent.get("port") or 0)
        remote_port = int(agent.get("remote_game_server_port") or agent.get("port") or 0)
        node_id = str(agent.get("node_id") or sid)
    return {
        "service_id": sid,
        "node_id": node_id,
        "agent_id": str(src.get("agent_id") or agent.get("agent_id") or ""),
        "env_key": str(agent.get("env_key") or "production"),
        "device_id": str(agent.get("device_id") or ""),
        "project_id": str(agent.get("project_id") or ""),
        "service_type": service_type,
        "cluster_relay_port": src.get("cluster_relay_port"),
        "ws_path": src.get("ws_path"),
        "service_port": service_port,
        "remote_game_server_port": remote_port,
        "run_state": str(src.get("run_state") or agent.get("run_state") or ""),
        "status": str(src.get("status") or agent.get("status") or "UNKNOWN"),
        "probe_status": str(src.get("probe_status") or agent.get("probe_status") or ""),
        "probe_rtt_ms": float(src.get("probe_rtt_ms") or agent.get("probe_rtt_ms") or 0.0),
        "metrics": metrics,
        "endpoints": endpoints,
        "updated_at": str(src.get("updated_at") or agent.get("updated_at") or agent.get("last_seen") or ""),
        "source": source,
    }

def _services_for_project(project_id: str = "", env_key: str = "") -> List[Dict[str, Any]]:
    rows = _logical_agents_for_project(project_id, env_key)
    out: List[Dict[str, Any]] = []
    for a in rows:
        if not isinstance(a, dict):
            continue
        services = a.get("services") if isinstance(a.get("services"), list) else []
        if services:
            for s in services:
                if not isinstance(s, dict):
                    continue
                sid = str(s.get("service_id") or s.get("id") or "").strip()
                if sid:
                    out.append(_service_row_from_parts(sid, a, s, "agent.services"))
            continue
        sid = str(a.get("service_id") or a.get("node_id") or a.get("agent_id") or "").strip()
        if sid:
            out.append(_service_row_from_parts(sid, a, a, "agent.compat"))
    if out and str(project_id or "").strip():
        try:
            out = _refresh_services_live_state(out, project_id=str(project_id or "").strip(), fast_probe=True, probe_timeout=0.25)
        except Exception:
            pass
    return out


def _pick_primary_agent(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {}
    def score(item: Dict[str, Any]) -> tuple:
        has_services = 1 if isinstance(item.get("services"), list) and item.get("services") else 0
        no_node = 1 if not str(item.get("node_id") or "").strip() else 0
        has_host = 1 if str(item.get("host_ip") or item.get("host_name") or "").strip() else 0
        updated = str(item.get("updated_at") or item.get("last_seen") or "")
        return (has_services, no_node, has_host, updated)
    return dict(sorted(rows, key=score, reverse=True)[0])

def _logical_agents_for_project(project_id: str = "", env_key: str = "") -> List[Dict[str, Any]]:
    rows = _agents_v2_for_project(project_id, env_key)
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for item in rows:
        if not isinstance(item, dict):
            continue
        group_key = str(item.get("device_id") or item.get("agent_id") or "").strip()
        if not group_key:
            continue
        groups.setdefault(group_key, []).append(item)

    out: List[Dict[str, Any]] = []
    for device_id, members in groups.items():
        primary = _pick_primary_agent(members)
        if not primary:
            continue
        services: List[Dict[str, Any]] = []
        service_seen: set = set()
        node_ids: List[str] = []
        member_agent_ids: List[str] = []
        origin_kinds: set = set()
        best_status, best_status_rank, latest_seen = "UNKNOWN", -1, ""

        for member in members:
            member_agent_id = str(member.get("agent_id") or "").strip()
            if member_agent_id and member_agent_id not in member_agent_ids:
                member_agent_ids.append(member_agent_id)

            member_node_id = str(member.get("node_id") or "").strip()
            if member_node_id and member_node_id not in node_ids:
                node_ids.append(member_node_id)

            origin_kinds.add(_member_registration_origin(member))
            effective_status = str(member.get("effective_status") or member.get("status") or "UNKNOWN").upper()
            rank = _status_rank(effective_status)
            if rank > best_status_rank:
                best_status_rank = rank
                best_status = effective_status

            seen_at = str(member.get("last_seen") or "")
            if seen_at and seen_at > latest_seen:
                latest_seen = seen_at

            member_services = member.get("services") if isinstance(member.get("services"), list) else []
            if member_services:
                for svc in member_services:
                    if not isinstance(svc, dict):
                        continue
                    sid = str(svc.get("service_id") or svc.get("id") or "").strip()
                    if not sid or sid in service_seen:
                        continue
                    if _project_uses_runtime_topology(project_id) and sid in _DESIGN_DEMO_NODE_IDS:
                        continue
                    service_seen.add(sid)
                    services.append(
                        {
                            "service_id": sid,
                            "agent_id": member_agent_id,
                            "node_id": str(svc.get("node_id") or sid or member_node_id or "").strip(),
                            "device_id": device_id,
                            "project_id": str(member.get("project_id") or ""),
                            "display_name": str(svc.get("display_name") or sid),
                            "service_type": str(svc.get("service_type") or svc.get("type") or member.get("role") or ""),
                            "cluster_relay_port": svc.get("cluster_relay_port"),
                            "ws_path": svc.get("ws_path"),
                            "service_port": int(svc.get("service_port") or svc.get("port") or member.get("remote_game_server_port") or member.get("port") or 0),
                            "remote_game_server_port": int(svc.get("remote_game_server_port") or svc.get("service_port") or svc.get("port") or member.get("remote_game_server_port") or member.get("port") or 0),
                            "run_state": str(svc.get("run_state") or member.get("run_state") or ""),
                            "status": _effective_runtime_status(svc.get("status") or member.get("status"), svc.get("run_state") or member.get("run_state"), svc.get("probe_status") or member.get("probe_status")),
                            "probe_status": str(svc.get("probe_status") or member.get("probe_status") or ""),
                            "probe_rtt_ms": float(svc.get("probe_rtt_ms") or member.get("probe_rtt_ms") or 0.0),
                            "metrics": svc.get("metrics") if isinstance(svc.get("metrics"), dict) else (member.get("metrics") if isinstance(member.get("metrics"), dict) else {}),
                            "endpoints": svc.get("endpoints") if isinstance(svc.get("endpoints"), list) else [],
                            "updated_at": str(svc.get("updated_at") or member.get("updated_at") or member.get("last_seen") or ""),
                            "source": "logical.agent.services",
                            "registration_origin": _member_registration_origin(member),
                        }
                    )
            else:
                sid = str(member.get("service_id") or member.get("node_id") or member.get("agent_id") or "").strip()
                if sid and sid not in service_seen:
                    service_seen.add(sid)
                    m = member.get("metrics") if isinstance(member.get("metrics"), dict) else {}
                    services.append(
                        {
                            "service_id": sid,
                            "agent_id": member_agent_id,
                            "node_id": member_node_id,
                            "device_id": device_id,
                            "project_id": str(member.get("project_id") or ""),
                            "display_name": str(member.get("display_name") or sid),
                            "service_type": str(member.get("role") or member.get("category") or member_node_id or ""),
                            "service_port": int(member.get("port") or 0),
                            "remote_game_server_port": int(member.get("remote_game_server_port") or member.get("port") or 0),
                            "run_state": str(member.get("run_state") or ""),
                            "status": _effective_runtime_status(member.get("status"), member.get("run_state"), member.get("probe_status")),
                            "probe_status": str(member.get("probe_status") or ""),
                            "probe_rtt_ms": float(member.get("probe_rtt_ms") or 0.0),
                            "metrics": m.get("business") if isinstance(m.get("business"), dict) else m,
                            "endpoints": ((member.get("network") or {}).get("endpoints") if isinstance(member.get("network"), dict) else []) or [],
                            "updated_at": str(member.get("updated_at") or member.get("last_seen") or ""),
                            "source": "logical.agent.compat",
                            "registration_origin": _member_registration_origin(member),
                        }
                    )

        aggregated = dict(primary)
        aggregated["agent_id"] = str(primary.get("agent_id") or device_id)
        aggregated["device_id"] = device_id
        aggregated["display_name"] = (
            str(device_id)
            if len(members) > 1 and not any(isinstance(x.get("services"), list) and x.get("services") for x in members)
            else str(primary.get("display_name") or device_id)
        )
        aggregated["effective_status"] = best_status
        aggregated["last_seen"] = latest_seen or str(primary.get("last_seen") or "")
        aggregated["node_id"] = str(primary.get("node_id") or node_ids[0] if node_ids else "")
        aggregated["services"] = services
        aggregated["member_agent_ids"] = member_agent_ids
        aggregated["member_node_ids"] = node_ids
        aggregated["service_count"] = len(services)
        aggregated["registration_origin"] = _member_registration_origin(primary)
        aggregated["topology_relation"] = (
            "mixed_runtime"
            if "runtime.agent" in origin_kinds and "cluster.sync" in origin_kinds
            else "standalone_runtime"
            if "runtime.agent" in origin_kinds
            else "cluster_compat"
            if "cluster.sync" in origin_kinds
            else "unknown"
        )
        _overlay_live_metrics(aggregated, member_agent_ids)
        out.append(aggregated)

    out.sort(key=lambda x: str(x.get("device_id") or x.get("display_name") or x.get("agent_id") or ""))
    return out
