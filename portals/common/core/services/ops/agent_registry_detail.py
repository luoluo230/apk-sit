# -*- coding: utf-8 -*-
"""Agent registry detail view-model builder."""

from __future__ import annotations

import re

from services.ops.agent_scope import job_in_scope, owned_by, same_scope
from services.ops import shared_bootstrap as _boot

globals().update({k: getattr(_boot, k) for k in dir(_boot) if not k.startswith("__")})

def _item_matches_agent_scope(item: Dict[str, Any], agent: Dict[str, Any], service_ids: List[str]) -> bool:
    if not isinstance(item, dict):
        return False
    tokens = [
        str(agent.get("agent_id") or "").strip(),
        str(agent.get("node_id") or "").strip(),
        str(agent.get("device_id") or "").strip(),
        str(agent.get("host_ip") or "").strip(),
        str(agent.get("host_name") or "").strip(),
    ] + [str(x or "").strip() for x in (service_ids or [])]
    tokens = [x for x in tokens if x]
    if not tokens:
        return False
    direct_keys = ("agent_id", "node_id", "device_id", "host_ip", "service_id")
    for key in direct_keys:
        value = str(item.get(key) or "").strip()
        if value and value in tokens:
            return True
    for token in tokens:
        if _value_contains_token(item, token):
            return True
    return False

def _parse_agent_detail_include(raw: str) -> set:
    text = str(raw or "all").strip().lower()
    if not text or text == "all":
        return {"all"}
    return {part.strip() for part in text.split(",") if part.strip()}

def _agent_detail_include_wants(include_set: set, section: str) -> bool:
    return "all" in include_set or str(section or "").strip().lower() in include_set

def _build_agent_detail(
    project_id: str,
    agent_id: str,
    *,
    env_key: str = "",
    include: str = "all",
    force_live: bool = False,
) -> Optional[Dict[str, Any]]:
    target_agent_id = str(agent_id or "").strip()
    if not target_agent_id:
        return None
    logical_agents = _logical_agents_for_project(project_id, env_key)
    logical_hit = next(
        (
            item for item in logical_agents
            if str(item.get("agent_id") or "").strip() == target_agent_id
            or target_agent_id in [str(x or "").strip() for x in (item.get("member_agent_ids") or [])]
        ),
        None,
    )
    if not logical_hit:
        return None
    reg = _load_agent_registry_v2()
    primary_agent_id = str(logical_hit.get("agent_id") or "").strip()
    hit = reg.get(primary_agent_id) if isinstance(reg.get(primary_agent_id), dict) else {}
    agent = dict(logical_hit)
    env_key = _normalize_env_key(env_key or agent.get("env_key"))
    if project_id and str(agent.get("project_id") or "").strip() and str(agent.get("project_id") or "").strip() != project_id:
        return None

    with _probe_cache_lock:
        cached_probe = dict(_probe_cache)
    cached_pr = cached_probe.get(primary_agent_id)
    if cached_pr:
        agent["effective_status"] = cached_pr.get("effective_status", agent.get("status") or "UNKNOWN")
        agent["probe_status"] = "PASS" if cached_pr.get("ok") else "FAIL"
        agent["probe_rtt_ms"] = cached_pr.get("rtt_ms", 0.0)
        agent["probe_at"] = str(cached_pr.get("probe_at") or "")
        if isinstance(cached_pr.get("metrics"), dict):
            base_m = agent.get("metrics") if isinstance(agent.get("metrics"), dict) else {}
            control = base_m.get("control") if isinstance(base_m.get("control"), dict) else base_m
            business = base_m.get("business") if isinstance(base_m.get("business"), dict) else {}
            pr_m = cached_pr.get("metrics") or {}
            merged = dict(control)
            for key in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms", "service_cpu_percent", "service_memory_mb"):
                if merged.get(key) is None and pr_m.get(key) is not None:
                    merged[key] = pr_m.get(key)
            if not merged.get("updated_at"):
                merged["updated_at"] = str(pr_m.get("updated_at") or "")
            if not merged.get("source"):
                merged["source"] = str(pr_m.get("source") or "agent")
            agent["metrics"] = {"control": merged, "business": business, **merged}
            agent["metrics_live"] = True
    else:
        agent["effective_status"] = str(agent.get("status") or "UNKNOWN").upper()

    include_set = _parse_agent_detail_include(include)
    want_core = _agent_detail_include_wants(include_set, "core")
    want_metrics = _agent_detail_include_wants(include_set, "metrics") or _agent_detail_include_wants(include_set, "core")
    want_jobs = _agent_detail_include_wants(include_set, "jobs")
    want_events = _agent_detail_include_wants(include_set, "events")
    want_audits = _agent_detail_include_wants(include_set, "audits")
    want_config = _agent_detail_include_wants(include_set, "config")
    want_node = _agent_detail_include_wants(include_set, "node")

    services = [dict(s) for s in (logical_hit.get("services") or []) if isinstance(s, dict)]
    services_from_cache = _should_use_cached_service_state(services, force_live=force_live)
    has_embedded = any(_is_embedded_cluster_service(s) for s in services)
    local_runtime = primary_agent_id == CANONICAL_LOCAL_AGENT_ID and _project_uses_runtime_topology(project_id)
    if force_live and local_runtime:
        _reconcile_all_gameserver_daemon_states()
    cluster_status_map = _fetch_cluster_runtime_status_cached([agent]) if local_runtime else {}
    if not services_from_cache:
        services = _refresh_services_live_state(
            services,
            project_id=project_id,
            agent=agent,
            cluster_status=cluster_status_map,
            fast_probe=bool(force_live or has_embedded),
            probe_timeout=0.12 if (force_live or has_embedded) else 0.35,
        )
    service_ids = [str(s.get("service_id") or "").strip() for s in services if str(s.get("service_id") or "").strip()]
    member_agent_ids = [str(x or "").strip() for x in (logical_hit.get("member_agent_ids") or []) if str(x or "").strip()]
    member_node_ids = [str(x or "").strip() for x in (logical_hit.get("member_node_ids") or []) if str(x or "").strip()]
    if want_metrics or _agent_detail_include_wants(include_set, "all"):
        _ensure_agent_metrics_live(agent, member_agent_ids)
    elif not cached_pr:
        agent["metrics_live"] = False
    services = _apply_service_metrics_from_agent(services, agent)
    node_id = str(agent.get("node_id") or (member_node_ids[0] if member_node_ids else "")).strip()
    node = _resolve_ops_dispatch_node(project_id, node_id, env_key) if want_node or _agent_detail_include_wants(include_set, "all") else {}

    jobs: List[Dict[str, Any]] = []
    jobs_all = _load_agent_jobs() if want_jobs or _agent_detail_include_wants(include_set, "all") else []
    for item in reversed(jobs_all):
        if not isinstance(item, dict):
            continue
        if not job_in_scope(item, project_id, env_key):
            continue
        desired = (item.get("payload") or {}).get("desired_agent_id")
        if desired and desired not in member_agent_ids:
            continue
        if not desired and str(item.get("node_id") or "").strip() not in member_node_ids:
            continue
        jobs.append(item)
        if len(jobs) >= 30:
            break

    events_merged: List[Dict[str, Any]] = []
    if want_events or _agent_detail_include_wants(include_set, "all"):
        snapshot = _load_json_config(OPS_ALERT_SNAPSHOT_KEY, {})
        alerts = snapshot.get("alerts") if isinstance(snapshot, dict) and isinstance(snapshot.get("alerts"), list) else []
        event_rows = _load_json_config(OPS_EVENT_LOG_KEY, [])
        events_merged.extend([x for x in alerts if isinstance(x, dict)])
        events_merged.extend([x for x in event_rows if isinstance(x, dict)])
        events_merged.sort(key=lambda x: str(x.get("time") or ""), reverse=True)

    scope_tokens = {
        str(agent.get("agent_id") or "").strip(),
        str(agent.get("device_id") or "").strip(),
        str(agent.get("host_ip") or "").strip(),
        str(agent.get("host_name") or "").strip(),
        *member_agent_ids,
        *member_node_ids,
        *service_ids,
    }
    scope_tokens = {x for x in scope_tokens if x}

    def _matches_logical_scope(item: Dict[str, Any]) -> bool:
        if not isinstance(item, dict):
            return False
        if not same_scope({"project_id": project_id, "env_key": env_key}, item):
            return False
        explicit = str(item.get("agent_id") or item.get("desired_agent_id") or "").strip()
        if explicit:
            return explicit in member_agent_ids
        complete = item.get("project_id") and (item.get("env_key") or item.get("env"))
        allowed = scope_tokens if complete else member_agent_ids
        if complete:
            for key in ("node_id", "device_id", "host_ip", "service_id", "target", "desired_service_id", "desired_server_id"):
                if str(item.get(key) or "").strip() in allowed:
                    return True
        text = " ".join(str(item.get(key) or "") for key in ("message", "details", "title", "target"))
        return any(re.search(r"(?<![\w.-])" + re.escape(token) + r"(?![\w.-])", text) for token in allowed)

    events: List[Dict[str, Any]] = []
    if want_events or _agent_detail_include_wants(include_set, "all"):
        events = [x for x in events_merged if _matches_logical_scope(x)][:30]

    traces: List[Dict[str, Any]] = []
    if want_events or _agent_detail_include_wants(include_set, "all"):
        traces_raw = _load_json_config(OPS_TRACE_LOG_KEY, [])
        traces = [x for x in traces_raw if isinstance(x, dict) and _matches_logical_scope(x)][:30]

    audits: List[Dict[str, Any]] = []
    if want_audits or _agent_detail_include_wants(include_set, "all"):
        for item in reversed(audit_log_db if isinstance(audit_log_db, list) else []):
            if not isinstance(item, dict):
                continue
            if _matches_logical_scope(item):
                audits.append(item)
            if len(audits) >= 40:
                break

    control_metrics = ((agent.get("metrics") or {}).get("control") if isinstance(agent.get("metrics"), dict) else {}) or {}
    service_summary = {"total": len(services), "online": 0, "stopped": 0, "abnormal": 0}
    for svc in services:
        eff = _effective_runtime_status(svc.get("status"), svc.get("run_state"), svc.get("probe_status"))
        run = str(svc.get("run_state") or "").upper()
        st = str(svc.get("status") or "").upper()
        if eff in ("ONLINE", "RUNNING", "READY"):
            service_summary["online"] += 1
        elif eff == "STOPPED" or run in ("STOPPED", "STOP") or st == "STOPPED":
            service_summary["stopped"] += 1
        elif eff in ("DEGRADED", "ERROR", "FAILED", "OFFLINE"):
            service_summary["abnormal"] += 1
        else:
            service_summary["stopped"] += 1

    current_alerts = len([x for x in events if str(x.get("status") or "").lower() not in ("resolved", "closed", "done", "recovered")])
    healthy_ratio = 100
    if service_summary["total"]:
        healthy_ratio = int(round((service_summary["online"] / max(1, service_summary["total"])) * 100))
    elif str(agent.get("effective_status") or "").upper() not in ("ONLINE", "RUNNING", "READY"):
        healthy_ratio = 0

    with _probe_cache_lock:
        cache_ts = float(_probe_cache_ts or 0.0)
    probe_cache_age_sec = round(max(0.0, _time_mod.time() - cache_ts), 1) if cache_ts > 0 else None

    detail: Dict[str, Any] = {
        "agent": agent,
        "services": services,
        "member_agent_ids": member_agent_ids,
        "member_node_ids": member_node_ids,
        "service_summary": service_summary,
        "overview": {
            "status": str(agent.get("effective_status") or agent.get("status") or "UNKNOWN").upper(),
            "healthy_ratio": healthy_ratio,
            "cpu_percent": control_metrics.get("cpu_percent"),
            "mem_percent": control_metrics.get("mem_percent"),
            "disk_percent": control_metrics.get("disk_percent"),
            "current_alerts": current_alerts,
            "resolved_alerts": len([x for x in events if str(x.get("status") or "").lower() in ("resolved", "closed", "done", "recovered")]),
            "recent_tasks": len(jobs),
            "audit_count": len(audits),
        },
        "actions": {
            "can_edit": True,
            "can_probe": True,
            "can_restart_agent": bool(primary_agent_id or member_agent_ids or member_node_ids),
            "can_restart_services": bool(services),
        },
        "meta": {
            "include": sorted(include_set),
            "force_live": bool(force_live),
            "services_from_cache": bool(services_from_cache),
            "probe_cache_age_sec": probe_cache_age_sec,
        },
    }
    if want_node or _agent_detail_include_wants(include_set, "all"):
        detail["node"] = {k: node[k] for k in ("id", "name", "project_id", "env", "enabled", "server_id")
                          if node and k in node}
    if want_jobs or _agent_detail_include_wants(include_set, "all"):
        detail["jobs"] = jobs
    if want_events or _agent_detail_include_wants(include_set, "all"):
        detail["events"] = events
        detail["traces"] = traces
    if want_audits or _agent_detail_include_wants(include_set, "all"):
        detail["audits"] = audits
    if want_metrics or _agent_detail_include_wants(include_set, "all"):
        detail["metrics_history"] = _build_agent_metric_series(agent, member_agent_ids)
    if want_config or _agent_detail_include_wants(include_set, "all"):
        detail["config"] = {
            "policy": _load_agent_policy(),
            "transport": hit.get("transport") if isinstance(hit.get("transport"), dict) else {},
            "network": hit.get("network") if isinstance(hit.get("network"), dict) else {},
            "capabilities": hit.get("capabilities") if isinstance(hit.get("capabilities"), list) else [],
            "services": [{"service_id": s.get("service_id"), "service_type": s.get("service_type"), "network": s.get("network"), "endpoints": s.get("endpoints")} for s in services],
        }
    return detail

def _resolve_agent_from_node(node_id: str) -> Dict[str, str]:
    service_bindings = _load_node_service_bindings()
    agent_bindings = _load_node_agent_bindings()
    service_id = str(service_bindings.get(node_id) or "").strip()
    agent_id = str(agent_bindings.get(node_id) or "").strip()
    if service_id and not agent_id:
        # derive agent from service map
        for s in _services_for_project(""):
            if str(s.get("service_id") or "") == service_id:
                agent_id = str(s.get("agent_id") or "")
                break
    return {"service_id": service_id, "agent_id": agent_id}

def _mark_duplicate_runtime_agents(registry: Dict[str, Any], canonical_agent_id: str, node_id: str) -> dict:
    changed = {}
    if not isinstance(registry, dict) or not canonical_agent_id or not node_id:
        return changed
    owner = registry.get(canonical_agent_id) or {}
    now = _now_iso()
    for agent_id, item in registry.items():
        if agent_id == canonical_agent_id or not isinstance(item, dict):
            continue
        if str(item.get("node_id") or "").strip() != node_id:
            continue
        if not owned_by(item, owner) or _member_registration_origin(item) == "cluster.sync":
            continue
        item["stale"] = True
        item["stale_reason"] = "duplicate_runtime_agent"
        item["superseded_by"] = canonical_agent_id
        item["updated_at"] = now
        changed[agent_id] = item
    return changed
