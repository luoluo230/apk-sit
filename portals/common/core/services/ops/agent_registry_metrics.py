# -*- coding: utf-8 -*-
"""Agent registry realtime metrics sampling and overlays."""

from __future__ import annotations

from services.ops import shared_bootstrap as _boot

globals().update({k: getattr(_boot, k) for k in dir(_boot) if not k.startswith("__")})

def _parse_iso_ts(value: Any) -> float:
    try:
        return datetime.fromisoformat(str(value or "").replace("Z", "")).timestamp()
    except Exception:
        return 0.0

def _extract_control_metrics(item: Dict[str, Any]) -> Dict[str, Any]:
    metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    control = metrics.get("control") if isinstance(metrics.get("control"), dict) else metrics
    if not isinstance(control, dict):
        control = {}
    return {
        "cpu_percent": control.get("cpu_percent"),
        "mem_percent": control.get("mem_percent"),
        "disk_percent": control.get("disk_percent"),
        "qps": control.get("qps"),
        "rtt_ms": control.get("rtt_ms"),
        "service_cpu_percent": control.get("service_cpu_percent"),
        "service_memory_mb": control.get("service_memory_mb"),
        "updated_at": str(control.get("updated_at") or item.get("updated_at") or item.get("last_seen") or ""),
        "source": str(control.get("source") or "agent"),
    }

def _append_realtime_agent_sample(item: Dict[str, Any]) -> None:
    if not isinstance(item, dict):
        return
    agent_id = str(item.get("agent_id") or "").strip()
    if not agent_id:
        return
    sample = _extract_control_metrics(item)
    if not any(sample.get(key) is not None for key in ("cpu_percent", "mem_percent", "disk_percent")):
        return
    sample_time = _now_iso()
    point = {
        "time": sample_time,
        "cpu_percent": sample.get("cpu_percent"),
        "mem_percent": sample.get("mem_percent"),
        "disk_percent": sample.get("disk_percent"),
        "qps": sample.get("qps"),
        "rtt_ms": sample.get("rtt_ms"),
        "service_cpu_percent": sample.get("service_cpu_percent"),
        "service_memory_mb": sample.get("service_memory_mb"),
        "_ts": _parse_iso_ts(sample_time) or datetime.now(timezone.utc).timestamp(),
    }
    with _agent_metric_history_lock:
        bucket = _agent_metric_history.get(agent_id)
        if not isinstance(bucket, deque):
            bucket = deque(maxlen=OPS_AGENT_METRIC_MAX_POINTS)
            _agent_metric_history[agent_id] = bucket
        last = bucket[-1] if bucket else None
        if last and str(last.get("time") or "") == point["time"]:
            changed = any(last.get(key) != point.get(key) for key in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms", "service_cpu_percent", "service_memory_mb"))
            if not changed:
                return
        bucket.append(point)

def _realtime_metric_points(agent_ids: List[str], window_sec: int = OPS_AGENT_METRIC_WINDOW_SEC) -> List[Dict[str, Any]]:
    ids = [str(x or "").strip() for x in (agent_ids or []) if str(x or "").strip()]
    if not ids:
        return []
    cutoff = datetime.now(timezone.utc).timestamp() - max(60, int(window_sec or OPS_AGENT_METRIC_WINDOW_SEC))
    merged: List[Dict[str, Any]] = []
    with _agent_metric_history_lock:
        for agent_id in ids:
            bucket = _agent_metric_history.get(agent_id)
            if not isinstance(bucket, deque):
                continue
            for point in list(bucket):
                if not isinstance(point, dict):
                    continue
                ts_val = float(point.get("_ts") or _parse_iso_ts(point.get("time")))
                if ts_val < cutoff:
                    continue
                merged.append(
                    {
                        "time": str(point.get("time") or ""),
                        "cpu_percent": point.get("cpu_percent"),
                        "mem_percent": point.get("mem_percent"),
                        "disk_percent": point.get("disk_percent"),
                        "qps": point.get("qps"),
                        "rtt_ms": point.get("rtt_ms"),
                        "service_cpu_percent": point.get("service_cpu_percent"),
                        "service_memory_mb": point.get("service_memory_mb"),
                        "_ts": ts_val,
                    }
                )
    merged.sort(key=lambda item: (float(item.get("_ts") or 0.0), str(item.get("time") or "")))
    return merged[-OPS_AGENT_METRIC_MAX_POINTS:]

def _latest_realtime_metric(agent_ids: List[str]) -> Dict[str, Any]:
    points = _realtime_metric_points(agent_ids, window_sec=OPS_AGENT_METRIC_WINDOW_SEC * 24)
    if not points:
        return {}
    latest = dict(points[-1])
    latest.pop("_ts", None)
    return latest

def _ensure_agent_metrics_live(agent: Dict[str, Any], member_agent_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    """详情读路径：补齐 CPU/内存/磁盘指标并写入内存采样环，不写 registry。"""
    if not isinstance(agent, dict):
        return {}
    ids = [str(agent.get("agent_id") or "").strip()]
    ids.extend([str(x or "").strip() for x in (member_agent_ids or []) if str(x or "").strip()])
    _overlay_live_metrics(agent, ids)
    control = agent.get("metrics") if isinstance(agent.get("metrics"), dict) else {}
    nested = control.get("control") if isinstance(control.get("control"), dict) else control
    has_values = isinstance(nested, dict) and any(
        nested.get(key) is not None for key in ("cpu_percent", "mem_percent", "disk_percent")
    )
    if not has_values:
        _inject_live_control_metrics(agent)
    if any(
        (agent.get("metrics") or {}).get(key) is not None
        for key in ("cpu_percent", "mem_percent", "disk_percent")
    ) or any(
        ((agent.get("metrics") or {}).get("control") or {}).get(key) is not None
        for key in ("cpu_percent", "mem_percent", "disk_percent")
    ):
        agent["metrics_live"] = True
        _append_realtime_agent_sample(agent)
    else:
        agent["metrics_live"] = False
    return agent

def _apply_service_metrics_from_agent(services: List[Dict[str, Any]], agent: Dict[str, Any]) -> List[Dict[str, Any]]:
    sample = _extract_control_metrics(agent if isinstance(agent, dict) else {})
    if not any(sample.get(key) is not None for key in ("cpu_percent", "mem_percent", "disk_percent")):
        sample = _sample_local_control_metrics()
    out: List[Dict[str, Any]] = []
    for raw in services or []:
        if not isinstance(raw, dict):
            continue
        svc = dict(raw)
        if str(svc.get("probe_status") or "").upper() != "PASS":
            out.append(svc)
            continue
        metrics = svc.get("metrics") if isinstance(svc.get("metrics"), dict) else {}
        merged = dict(metrics)
        for key in ("cpu_percent", "mem_percent", "disk_percent", "service_cpu_percent", "service_memory_mb", "source", "updated_at"):
            if sample.get(key) is not None and merged.get(key) is None:
                merged[key] = sample.get(key)
        if merged:
            svc["metrics"] = merged
        out.append(svc)
    return out

def _overlay_live_metrics(agent: Dict[str, Any], agent_ids: List[str]) -> Dict[str, Any]:
    if not isinstance(agent, dict):
        return {}
    latest = _latest_realtime_metric(agent_ids)
    if not latest:
        return agent
    base_metrics = agent.get("metrics") if isinstance(agent.get("metrics"), dict) else {}
    control = base_metrics.get("control") if isinstance(base_metrics.get("control"), dict) else base_metrics
    business = base_metrics.get("business") if isinstance(base_metrics.get("business"), dict) else {}
    merged = dict(control) if isinstance(control, dict) else {}
    for key in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms", "service_cpu_percent", "service_memory_mb"):
        if latest.get(key) is not None:
            merged[key] = latest.get(key)
    merged["updated_at"] = str(latest.get("time") or merged.get("updated_at") or agent.get("updated_at") or agent.get("last_seen") or "")
    merged["source"] = "runtime.sample"
    agent["metrics"] = {"control": merged, "business": business, **merged}
    agent["metrics_live"] = True
    return agent

def _device_metrics_snapshot(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    snaps: Dict[str, Dict[str, Any]] = {}
    for item in rows:
        if not isinstance(item, dict):
            continue
        did = str(item.get("device_id") or "unknown-device")
        m = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
        mc = m.get("control") if isinstance(m.get("control"), dict) else m
        mb = m.get("business") if isinstance(m.get("business"), dict) else {}
        ts_raw = str(mc.get("updated_at") or m.get("updated_at") or item.get("last_seen") or "")
        try:
            ts_val = datetime.fromisoformat(ts_raw.replace("Z", "")).timestamp()
        except Exception:
            ts_val = 0.0
        cur = snaps.get(did) if isinstance(snaps.get(did), dict) else None
        if cur is None or float(cur.get("_ts") or 0.0) < ts_val:
            snaps[did] = {
                "_ts": ts_val,
                "control": {
                    "cpu_percent": mc.get("cpu_percent"),
                    "mem_percent": mc.get("mem_percent"),
                    "disk_percent": mc.get("disk_percent"),
                    "qps": mc.get("qps"),
                    "rtt_ms": mc.get("rtt_ms"),
                    "updated_at": ts_raw,
                    "source": str(mc.get("source") or m.get("source") or "agent"),
                },
                "business": {
                    "qps": mb.get("qps"),
                    "rtt_p95_ms": mb.get("rtt_p95_ms"),
                    "rtt_p99_ms": mb.get("rtt_p99_ms"),
                    "error_rate": mb.get("error_rate"),
                    "conn": mb.get("conn"),
                    "updated_at": str(mb.get("updated_at") or ""),
                    "source": str(mb.get("source") or "missing"),
                },
                "cpu_percent": mc.get("cpu_percent"),
                "mem_percent": mc.get("mem_percent"),
                "disk_percent": mc.get("disk_percent"),
                "qps": mc.get("qps"),
                "rtt_ms": mc.get("rtt_ms"),
                "updated_at": ts_raw,
                "source": str(mc.get("source") or m.get("source") or "agent"),
                "metrics_missing": {
                    "control": not any(x is not None for x in (mc.get("cpu_percent"), mc.get("mem_percent"), mc.get("disk_percent"), mc.get("qps"), mc.get("rtt_ms"))),
                    "business": not any(x is not None for x in (mb.get("qps"), mb.get("rtt_p95_ms"), mb.get("rtt_p99_ms"), mb.get("error_rate"), mb.get("conn"))),
                },
            }
    for did in list(snaps.keys()):
        snaps[did].pop("_ts", None)
    return snaps

def _build_agent_metric_series(agent: Dict[str, Any], member_agent_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    ids = [str(x or "").strip() for x in (member_agent_ids or []) if str(x or "").strip()]
    primary_agent_id = str(agent.get("agent_id") or "").strip()
    if primary_agent_id and primary_agent_id not in ids:
        ids.insert(0, primary_agent_id)
    points = _realtime_metric_points(ids)
    cleaned = [{k: v for k, v in point.items() if k != "_ts"} for point in points]
    return {
        "window": "1h",
        "points": cleaned,
        "cpu_percent": [{"time": p["time"], "value": p.get("cpu_percent")} for p in cleaned if p.get("cpu_percent") is not None],
        "mem_percent": [{"time": p["time"], "value": p.get("mem_percent")} for p in cleaned if p.get("mem_percent") is not None],
        "disk_percent": [{"time": p["time"], "value": p.get("disk_percent")} for p in cleaned if p.get("disk_percent") is not None],
        "has_history": len(cleaned) > 1,
        "source": "runtime.sample",
    }

def _sample_local_control_metrics() -> Dict[str, Any]:
    now = _now_iso()
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=None)
        if cpu is None or (isinstance(cpu, float) and cpu <= 0.0):
            cpu = psutil.cpu_percent(interval=0.05)
        disk_pct = None
        try:
            disk_pct = round(float(psutil.disk_usage("/").percent), 1)
        except Exception:
            disk_pct = None
        return {
            "cpu_percent": round(float(cpu or 0.0), 1),
            "mem_percent": round(float(psutil.virtual_memory().percent), 1),
            "disk_percent": disk_pct,
            "source": "runtime.sample",
            "updated_at": now,
        }
    except Exception:
        pass
    sample = _fallback_local_control_metrics()
    if any(sample.get(k) is not None for k in ("cpu_percent", "mem_percent", "disk_percent")):
        return sample
    return {"source": "runtime.sample", "updated_at": now}

def _inject_live_control_metrics(item: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(item, dict):
        return {}
    probe = str(item.get("probe_status") or "").upper()
    if probe == "FAIL":
        item["metrics_live"] = False
        return item
    sample = _sample_local_control_metrics()
    base = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    control = base.get("control") if isinstance(base.get("control"), dict) else dict(base)
    business = base.get("business") if isinstance(base.get("business"), dict) else {}
    merged = dict(control)
    for key in ("cpu_percent", "mem_percent", "disk_percent", "source", "updated_at"):
        if sample.get(key) is not None:
            merged[key] = sample.get(key)
    for key in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms", "service_cpu_percent", "service_memory_mb"):
        if merged.get(key) is None and control.get(key) is not None:
            merged[key] = control.get(key)
    item["metrics"] = {**merged, "control": merged, "business": business}
    item["metrics_live"] = True
    return item
