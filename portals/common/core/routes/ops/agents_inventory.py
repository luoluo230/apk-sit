"""Project agent list and device views."""
from services.ops.sample_time import elapsed_seconds
from services.ops.storage import pending_agent_count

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
    rows = [r for r in rows if not r.get("stale")]
    scoped_ids = {row["agent_id"] for row in rows if row.get("agent_id")}
    resolved_bindings = {nid: aid for nid, aid in resolved_bindings.items() if aid in scoped_ids}
    resolved_service_bindings = {nid: sid for nid, sid in resolved_service_bindings.items() if nid in resolved_bindings}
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
    # Probe health is independent of heartbeat metrics.
    with ops_helpers._probe_cache_lock:
        cached_probe = dict(ops_helpers._probe_cache)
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
        aid = str(obj.get("agent_id") or "")
        obj["heartbeat_sample"] = current_heartbeat(project_id, env_key, aid)
        cached_pr = cached_probe.get(aid)
        obj["last_seen_age_sec"] = elapsed_seconds(obj.get("last_seen"))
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
    snapshots = ops_helpers._device_metrics_snapshot(out)
    for item in out:
        item["device_metrics_snapshot"] = snapshots.get(str(item.get("device_id") or "unknown-device"), {})
    return jsonify({
        "ok": True,
        "count": len(out),
        "agents": out,
        **({"pending_count": pending_agent_count(project_id, env_key)}
           if request.args.get("queue_summary") == "1" else {}),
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
    for item in rows:
        did = str(item.get("device_id") or "unknown-device")
        cur = grouped.get(did) if isinstance(grouped.get(did), dict) else {"device_id": did, "project_id": project_id, "agents": [], "online": 0, "total": 0}
        obj = dict(item)
        age_sec = elapsed_seconds(obj.get("last_seen"))
        obj["last_seen_age_sec"] = age_sec
        ops_helpers._overlay_live_metrics(obj, [])
        # 走缓存
        aid = str(obj.get("agent_id") or "")
        cached_pr = cached_probe.get(aid)
        if cached_pr:
            obj["effective_status"] = cached_pr.get("effective_status", "UNKNOWN")
            obj["probe_status"] = "PASS" if cached_pr.get("ok") else "FAIL"
            obj["probe_rtt_ms"] = cached_pr.get("rtt_ms", 0.0)
            obj["probe_at"] = str(cached_pr.get("probe_at") or "")
            obj["probe_source"] = "bg-engine"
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
        snapshots = ops_helpers._device_metrics_snapshot(g["agents"])
        g["device_metrics_snapshot"] = snapshots.get(g["device_id"], {})
    out.sort(key=lambda x: str(x.get("device_id") or ""))
    return jsonify({"ok": True, "count": len(out), "devices": out})
