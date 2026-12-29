# -*- coding: utf-8 -*-
"""Agent registry realtime metrics sampling and overlays."""

from __future__ import annotations

from services.ops import shared_bootstrap as _boot

globals().update({k: getattr(_boot, k) for k in dir(_boot) if not k.startswith("__")})

def _parse_iso_ts(value: Any) -> float:
    from services.ops.sample_time import utc_timestamp
    return utc_timestamp(value) or 0.0


def _overlay_live_metrics(agent: Dict[str, Any], agent_ids: List[str]) -> Dict[str, Any]:
    """A read cannot create a measurement or renew an expired one."""
    from services.ops.heartbeat_samples import current_measurement

    metrics, services, ttl = current_measurement(agent, agent_ids)
    agent["metrics_expires_in_ms"] = ttl
    agent["metrics_missing"] = {
        "control": not any(metrics.get(k) is not None for k in ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms")),
        "business": not metrics.get("business"),
    }
    agent["metrics"] = metrics
    agent["metrics_live"] = bool(metrics)
    agent["services"] = [
        {**svc, "metrics": services.get((svc.get("agent_id") or agent.get("agent_id"),
                                        svc.get("service_id") or svc.get("id")), {})}
        for svc in agent.get("services") or [] if isinstance(svc, dict)
    ]
    return agent


def _device_metrics_snapshot(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    snaps: Dict[str, Dict[str, Any]] = {}
    for item in rows:
        if not isinstance(item, dict):
            continue
        if not item.get("metrics_live"):
            continue
        did = str(item.get("device_id") or "unknown-device")
        m = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
        mc = m.get("control") if isinstance(m.get("control"), dict) else m
        mb = m.get("business") if isinstance(m.get("business"), dict) else {}
        ts_raw = str(mc.get("updated_at") or m.get("updated_at") or item.get("last_seen") or "")
        ts_val = _parse_iso_ts(ts_raw)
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
    from services.ops.heartbeat_samples import history_points

    points = history_points([{**agent, "member_agent_ids": member_agent_ids or []}])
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
