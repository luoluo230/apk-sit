"""Project agent list and device views."""
from datetime import datetime

from flask import jsonify, request
from services.authz import admin_required
from routes.ops import bp, deps as ops_helpers
from services.ops.heartbeat_samples import current_heartbeat


@bp.route("/api/ops-platform/agents")
@admin_required("gm_ops")
def ops_platform_agents_list():
    if not ops_helpers._allow_ops_view():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    ops_helpers._ensure_probe_bg_started()
    project_id = ops_helpers._resolve_ops_project_id(request.args.get("project_id") or "")
    env_key = ops_helpers._normalize_env_key(request.args.get("env_key") or "")
    topology_id = str(request.args.get("topology_id") or "").strip()
    if topology_id:
        from routes.ops.topology_helpers import require_scoped_topology
        require_scoped_topology(project_id, env_key, topology_id)
    # Canvas services need their own probes. A new heartbeat updates the device, not its listeners.
    force_live = bool(topology_id) or str(request.args.get("live") or "").strip().lower() in ("1", "true", "yes", "on")
    status = str(request.args.get("status") or "").strip().upper()
    device_id = str(request.args.get("device_id") or "").strip()
    host_ip = str(request.args.get("host_ip") or "").strip().lower()
    region = str(request.args.get("region") or "").strip().lower()
    bound = str(request.args.get("bound") or "").strip().lower()
    resolved_bindings = ops_helpers._resolve_scope_agent_bindings_for_scope(topology_id, project_id, env_key)
    resolved_service_bindings = ops_helpers._resolve_scope_service_bindings_for_scope(topology_id, project_id, env_key)
    rows = ops_helpers._logical_agents_for_project(project_id, env_key)
    # Agent is a project-owned infrastructure asset. When the selected
    # environment has no dedicated registration, still expose project agents
    # so operators can bind them instead of presenting a contradictory empty
    # inventory while topology actions can already use the same Agent.
    if project_id and not topology_id and not rows:
        rows = ops_helpers._logical_agents_for_project(project_id)
        for row in rows:
            if isinstance(row, dict):
                row["scope_status"] = "available_for_binding"
                row["selected_env_key"] = env_key
    rows = [r for r in rows if not r.get("stale")]
    cluster_status_map: Dict[str, str] = {}
    if project_id and ops_helpers._project_uses_runtime_topology(project_id):
        try:
            if force_live and topology_id:
                cluster_status_map = {}
            elif force_live:
                cluster_status_map = ops_helpers._fetch_cluster_runtime_status(rows)
            else:
                cluster_status_map = ops_helpers._fetch_cluster_runtime_status_cached(rows)
        except Exception:
            cluster_status_map = {}
    bound_agent_ids = set(str(v or "") for v in resolved_bindings.values() if str(v or "").strip())
        # 走缓存：不再每次请求都探活，用后台引擎缓存结果
    with ops_helpers._probe_cache_lock:
        cached_probe = dict(ops_helpers._probe_cache)
    # 指标也走探活缓存（而不是 registry 里的旧 metrics）
    # device_snap = ops_helpers._device_metrics_snapshot(rows)  # 旧逻辑
    now_ts = datetime.utcnow().timestamp()
    out: List[Dict[str, Any]] = []
    for item in rows:
        if device_id and str(item.get("device_id") or "") != device_id:
            continue
        host_name = str(item.get("host_name") or "").lower()
        item_host_ip = str(item.get("host_ip") or item.get("host_name") or "").lower()
        if host_ip and host_ip not in host_name and host_ip not in str(item.get("device_id") or "").lower() and host_ip not in item_host_ip:
            continue
        if region and region != str(item.get("region") or "").lower():
            continue
        member_agent_ids = [str(x or "").strip() for x in (item.get("member_agent_ids") or []) if str(x or "").strip()]
        is_bound = any(agent_id in bound_agent_ids for agent_id in member_agent_ids) or str(item.get("agent_id") or "") in bound_agent_ids
        if bound == "yes" and not is_bound:
            continue
        if bound == "no" and is_bound:
            continue
        obj = dict(item)
        did = str(obj.get("device_id") or "unknown-device")
        # Agent heartbeat metrics are canonical. Probe metrics only fill missing values.
        aid = str(obj.get("agent_id") or "")
        obj["heartbeat_sample"] = current_heartbeat(project_id, env_key, aid)
        cached_pr = cached_probe.get(aid)
        base_m = obj.get("metrics") if isinstance(obj.get("metrics"), dict) else {}
        base_c = base_m.get("control") if isinstance(base_m.get("control"), dict) else base_m
        base_b = base_m.get("business") if isinstance(base_m.get("business"), dict) else {}
        if cached_pr and isinstance(cached_pr.get("metrics"), dict):
            pr_m = cached_pr.get("metrics") or {}
            pr_c = pr_m.get("control") if isinstance(pr_m.get("control"), dict) else pr_m
            merged = {
                "cpu_percent": base_c.get("cpu_percent") if base_c.get("cpu_percent") is not None else pr_c.get("cpu_percent"),
                "mem_percent": base_c.get("mem_percent") if base_c.get("mem_percent") is not None else pr_c.get("mem_percent"),
                "disk_percent": base_c.get("disk_percent") if base_c.get("disk_percent") is not None else pr_c.get("disk_percent"),
                "qps": base_c.get("qps") if base_c.get("qps") is not None else pr_c.get("qps"),
                "rtt_ms": base_c.get("rtt_ms") if base_c.get("rtt_ms") is not None else pr_c.get("rtt_ms"),
                "service_cpu_percent": base_c.get("service_cpu_percent") if base_c.get("service_cpu_percent") is not None else pr_c.get("service_cpu_percent"),
                "service_memory_mb": base_c.get("service_memory_mb") if base_c.get("service_memory_mb") is not None else pr_c.get("service_memory_mb"),
                "updated_at": str(base_c.get("updated_at") or pr_c.get("updated_at") or ops_helpers._now_iso()),
                "source": str(base_c.get("source") or pr_c.get("source") or "agent"),
            }
            obj["metrics"] = {
                "control": merged,
                "business": base_b,
                **merged,
            }
            obj["metrics_live"] = True
            obj["metrics_missing"] = {"control": not any(merged.get(k) is not None for k in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms")), "business": not any(base_b.get(k) is not None for k in ("qps", "rtt_p95_ms", "rtt_p99_ms", "error_rate", "conn"))}
        else:
            obj["metrics"] = {"control": base_c, "business": base_b, **base_c}
            obj["metrics_live"] = bool(obj.get("metrics_live"))
            obj["metrics_missing"] = {"control": not any(base_c.get(k) is not None for k in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms")), "business": not any(base_b.get(k) is not None for k in ("qps", "rtt_p95_ms", "rtt_p99_ms", "error_rate", "conn"))}
        obj["device_metrics_snapshot"] = {}
        last_seen_raw = str(obj.get("last_seen") or "")
        try:
            last_seen_ts = datetime.fromisoformat(last_seen_raw.replace("Z", "")).timestamp()
            obj["last_seen_age_sec"] = max(0, int(now_ts - last_seen_ts))
        except Exception:
            obj["last_seen_age_sec"] = None
        obj["is_bound"] = is_bound
        obj["topology_group"] = str(obj.get("node_id") or "ungrouped").split("-", 1)[0]
        obj["placement"] = {
            "region": str(obj.get("region") or ""),
            "zone": str(obj.get("zone") or ""),
            "host_ip": str(obj.get("host_ip") or obj.get("host_name") or ""),
            "device_id": str(obj.get("device_id") or ""),
        }
        svc_rows = obj.get("services") if isinstance(obj.get("services"), list) else []
        if svc_rows:
            has_embedded = any(ops_helpers._is_embedded_cluster_service(s) for s in svc_rows if isinstance(s, dict))
            use_cached_services = (not force_live) and ops_helpers._should_use_cached_service_state(svc_rows, force_live=False)
            if use_cached_services:
                obj["services"] = svc_rows
            else:
                obj["services"] = ops_helpers._refresh_services_live_state(
                    svc_rows,
                    project_id=project_id,
                    cluster_status=cluster_status_map,
                    agent=obj,
                    fast_probe=bool(force_live or has_embedded),
                    probe_timeout=0.08 if (force_live or has_embedded) else 0.35,
                )
        if force_live:
            eff, probe = ops_helpers._derive_agent_probe_from_services(obj.get("services") or [])
            obj["effective_status"] = eff
            obj["probe_status"] = probe
            obj["probe_rtt_ms"] = float(cached_pr.get("rtt_ms") or 0.0) if cached_pr else 0.0
            obj["probe_at"] = ops_helpers._now_iso()
            obj["probe_source"] = "live-request"
        elif cached_pr:
            obj["effective_status"] = cached_pr.get("effective_status", "UNKNOWN")
            obj["probe_status"] = "PASS" if cached_pr.get("ok") else "FAIL"
            obj["probe_rtt_ms"] = cached_pr.get("rtt_ms", 0.0)
            obj["probe_at"] = str(cached_pr.get("probe_at") or "")
            obj["probe_source"] = "bg-engine"
        else:
            base_status = str(obj.get("status") or "UNKNOWN").upper()
            age_sec = obj.get("last_seen_age_sec")
            if age_sec is None:
                obj["effective_status"] = "UNKNOWN"
            elif age_sec > 300:
                obj["effective_status"] = "OFFLINE"
            else:
                obj["effective_status"] = base_status
            obj["probe_status"] = str(obj.get("probe_status") or "").upper()
            obj["probe_source"] = "registry-fallback"
        if status and str(obj.get("effective_status") or "").upper() != status:
            continue
        out.append(obj)
    # 同设备统一快照：同一 device_id 下所有卡片显示一致口径
    grouped_snap: Dict[str, Dict[str, Any]] = {}
    for a in out:
        did = str(a.get("device_id") or "unknown-device")
        m = a.get("metrics") if isinstance(a.get("metrics"), dict) else {}
        mc = m.get("control") if isinstance(m.get("control"), dict) else m
        mb = m.get("business") if isinstance(m.get("business"), dict) else {}
        snap = grouped_snap.get(did) if isinstance(grouped_snap.get(did), dict) else {
            "control": {"cpu_percent": None, "mem_percent": None, "disk_percent": None, "qps": None, "rtt_ms": None, "updated_at": "", "source": "missing"},
            "business": {"qps": None, "rtt_p95_ms": None, "rtt_p99_ms": None, "error_rate": None, "conn": None, "updated_at": "", "source": "missing"},
            "updated_at": "", "source": "missing"
        }
        for k in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms", "service_cpu_percent", "service_memory_mb"):
            if mc.get(k) is not None:
                snap["control"][k] = mc.get(k)
        for k in ("qps", "rtt_p95_ms", "rtt_p99_ms", "error_rate", "conn"):
            if mb.get(k) is not None:
                snap["business"][k] = mb.get(k)
        if mc.get("updated_at"):
            snap["control"]["updated_at"] = str(mc.get("updated_at"))
            snap["updated_at"] = str(mc.get("updated_at"))
        if mc.get("source"):
            snap["control"]["source"] = str(mc.get("source"))
            snap["source"] = str(mc.get("source"))
        if mb.get("updated_at"):
            snap["business"]["updated_at"] = str(mb.get("updated_at"))
        if mb.get("source"):
            snap["business"]["source"] = str(mb.get("source"))
        grouped_snap[did] = snap
    for idx, a in enumerate(out):
        did = str(a.get("device_id") or "unknown-device")
        snap = grouped_snap.get(did) or {}
        a["device_metrics_snapshot"] = snap
        # Keep per-agent heartbeat metrics as the card truth.
        # Device snapshot is for group header only and must not overwrite agent values.
        m = a.get("metrics") if isinstance(a.get("metrics"), dict) else {}
        mc = m.get("control") if isinstance(m.get("control"), dict) else m
        mb = m.get("business") if isinstance(m.get("business"), dict) else {}
        a["metrics"] = {**mc, "control": mc, "business": mb}
        a["metrics_missing"] = {
            "control": not any(mc.get(k) is not None for k in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms")),
            "business": not any(mb.get(k) is not None for k in ("qps", "rtt_p95_ms", "rtt_p99_ms", "error_rate", "conn")),
        }
        member_ids = [str(x or "").strip() for x in (a.get("member_agent_ids") or []) if str(x or "").strip()]
        if not topology_id:
            out[idx] = ops_helpers._overlay_live_metrics(a, member_ids or [str(a.get("agent_id") or "")])
    return jsonify({
        "ok": True,
        "count": len(out),
        "agents": out,
        "bindings": resolved_bindings,
        "service_bindings": resolved_service_bindings,
        "force_live": bool(force_live),
    })



@bp.route("/api/ops-platform/agents/devices")
@admin_required("gm_ops")
def ops_platform_agents_devices():
    if not ops_helpers._allow_ops_view():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    ops_helpers._ensure_probe_bg_started()
    project_id = str(request.args.get("project_id") or "").strip()
    rows = ops_helpers._agents_v2_for_project(project_id, request.args.get("env_key", ""))
    rows = [r for r in rows if not r.get("stale")]
    # 走缓存
    with ops_helpers._probe_cache_lock:
        cached_probe = dict(ops_helpers._probe_cache)
    grouped: Dict[str, Dict[str, Any]] = {}
    now_ts = datetime.utcnow().timestamp()
    for item in rows:
        did = str(item.get("device_id") or "unknown-device")
        cur = grouped.get(did) if isinstance(grouped.get(did), dict) else {"device_id": did, "project_id": project_id, "agents": [], "online": 0, "total": 0}
        obj = dict(item)
        age_sec = None
        try:
            last_seen_ts = datetime.fromisoformat(str(obj.get("last_seen") or "").replace("Z", "")).timestamp()
            age_sec = max(0, int(now_ts - last_seen_ts))
        except Exception:
            age_sec = None
        obj["last_seen_age_sec"] = age_sec
        # 走缓存
        aid = str(obj.get("agent_id") or "")
        cached_pr = cached_probe.get(aid)
        if cached_pr:
            obj["effective_status"] = cached_pr.get("effective_status", "UNKNOWN")
            obj["probe_status"] = "PASS" if cached_pr.get("ok") else "FAIL"
            obj["probe_rtt_ms"] = cached_pr.get("rtt_ms", 0.0)
            obj["probe_at"] = str(cached_pr.get("probe_at") or "")
            obj["probe_source"] = "bg-engine"
            if isinstance(cached_pr.get("metrics"), dict):
                base_m = obj.get("metrics") if isinstance(obj.get("metrics"), dict) else {}
                pr_m = cached_pr.get("metrics") or {}
                merged = dict(base_m)
                for key in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms", "service_cpu_percent", "service_memory_mb"):
                    if merged.get(key) is None and pr_m.get(key) is not None:
                        merged[key] = pr_m.get(key)
                if not merged.get("updated_at"):
                    merged["updated_at"] = str(pr_m.get("updated_at") or "")
                if not merged.get("source"):
                    merged["source"] = str(pr_m.get("source") or "agent")
                obj["metrics"] = merged
        else:
            base_status = str(obj.get("status") or "UNKNOWN").upper()
            if age_sec is None:
                obj["effective_status"] = "UNKNOWN"
            elif age_sec > 300:
                obj["effective_status"] = "OFFLINE"
            else:
                obj["effective_status"] = base_status
            obj["probe_source"] = "fallback"
        obj["topology_group"] = str(obj.get("node_id") or "ungrouped").split("-", 1)[0]
        obj["placement"] = {
            "region": str(obj.get("region") or ""),
            "zone": str(obj.get("zone") or ""),
            "host_ip": str(obj.get("host_ip") or obj.get("host_name") or ""),
            "device_id": str(obj.get("device_id") or ""),
        }
        cur["agents"].append(obj)
        cur["total"] = int(cur.get("total") or 0) + 1
        if str(obj.get("effective_status") or "").upper() in ("ONLINE", "READY", "RUNNING"):
            cur["online"] = int(cur.get("online") or 0) + 1
        grouped[did] = cur
    out = list(grouped.values())
    for g in out:
        # 设备快照统一按同 device_id 聚合，避免卡片字段缺失/不一致
        snap = {
            "control": {"cpu_percent": None, "mem_percent": None, "disk_percent": None, "qps": None, "rtt_ms": None, "updated_at": "", "source": "missing"},
            "business": {"qps": None, "rtt_p95_ms": None, "rtt_p99_ms": None, "error_rate": None, "conn": None, "updated_at": "", "source": "missing"},
            "updated_at": "",
            "source": "missing",
        }
        for a in (g.get("agents") if isinstance(g.get("agents"), list) else []):
            m = a.get("metrics") if isinstance(a.get("metrics"), dict) else {}
            mc = m.get("control") if isinstance(m.get("control"), dict) else m
            mb = m.get("business") if isinstance(m.get("business"), dict) else {}
            for k in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms", "service_cpu_percent", "service_memory_mb"):
                if mc.get(k) is not None:
                    snap["control"][k] = mc.get(k)
            for k in ("qps", "rtt_p95_ms", "rtt_p99_ms", "error_rate", "conn"):
                if mb.get(k) is not None:
                    snap["business"][k] = mb.get(k)
            if mc.get("updated_at"):
                snap["control"]["updated_at"] = str(mc.get("updated_at"))
                snap["updated_at"] = str(mc.get("updated_at"))
            if mc.get("source"):
                snap["control"]["source"] = str(mc.get("source"))
                snap["source"] = str(mc.get("source"))
            if mb.get("updated_at"):
                snap["business"]["updated_at"] = str(mb.get("updated_at"))
            if mb.get("source"):
                snap["business"]["source"] = str(mb.get("source"))
        snap["metrics_missing"] = {
            "control": not any((snap["control"]).get(k) is not None for k in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms")),
            "business": not any((snap["business"]).get(k) is not None for k in ("qps", "rtt_p95_ms", "rtt_p99_ms", "error_rate", "conn")),
        }
        g["device_metrics_snapshot"] = snap
    out.sort(key=lambda x: str(x.get("device_id") or ""))
    return jsonify({"ok": True, "count": len(out), "devices": out})
