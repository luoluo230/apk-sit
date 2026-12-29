"""Worker-local Agent samples. Only authenticated writes or active local probes can add points."""
from collections import OrderedDict, deque
from datetime import datetime, timezone
from math import isfinite
from threading import Lock
from time import monotonic, time

from services.ops.constants import OPS_AGENT_METRIC_MAX_POINTS, OPS_AGENT_METRIC_WINDOW_SEC
from services.ops.topology_service import _normalize_env_key


_samples = OrderedDict()
_history = OrderedDict()
_lock = Lock()
_fields = ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms")
_control = (*_fields, "service_cpu_percent", "service_memory_mb")
_business = ("qps", "rtt_p95_ms", "rtt_p99_ms", "error_rate", "conn", "queue_depth", "rtt_ms",
             "total_requests", "total_responses", "reconnect_success_rate")
_ttl = 15


def _key(agent):
    return (agent.get("project_id"), _normalize_env_key(agent.get("env_key")), agent.get("agent_id"))


def _numbers(raw, fields):
    if not isinstance(raw, dict):
        return {}
    values = {}
    for field in fields:
        value = raw.get(field)
        if type(value) not in (float, int) or value < 0 or value > 1e308 or not isfinite(value):
            continue
        if field in _fields[:3] and value > 100:
            continue
        values[field] = value
    return values


def _record(agent, payload, local):
    key = _key(agent)
    if not all(key):
        return
    raw = payload.get("metrics")
    raw = raw if isinstance(raw, dict) else {}
    control = _numbers(raw.get("control") if isinstance(raw.get("control"), dict) else raw, _control)
    business = _numbers(raw.get("business"), _business)
    services = {}
    rows = payload.get("services")
    for svc in rows if isinstance(rows, list) else []:
        if not isinstance(svc, dict):
            continue
        sid = str(svc.get("service_id") or svc.get("id") or "").strip()
        values = _numbers(svc.get("metrics"), (*_control, *_business))
        if sid and values:
            services[sid] = values
    with _lock:
        _samples.pop(key, None)
        if not local and str(agent.get("status") or "").upper() != "ONLINE":
            return
        if not (control or business or services):
            return
        instant = datetime.now(timezone.utc)
        stamp = instant.isoformat().replace("+00:00", "Z")
        _samples[key] = dict(tick=monotonic(), received_at=stamp, control=control,
                             business=business, services=services, local=local)
        if len(_samples) > 8192:
            _samples.popitem(last=False)
        if control:
            bucket = _history.pop(key, None)
            if bucket is None:
                bucket = deque(maxlen=OPS_AGENT_METRIC_MAX_POINTS)
            bucket.append(dict(time=stamp, _ts=instant.timestamp(), **control))
            _history[key] = bucket
            if len(_history) > 8192:
                _history.popitem(last=False)


def record_heartbeat(agent, payload):
    _record(agent, payload, local=False)


def record_local_sample(agent, metrics, services=None):
    _record(agent, {"metrics": metrics, "services": services}, local=True)


def _active(key, now):
    sample = _samples.get(key)
    if sample and now - sample["tick"] >= _ttl:
        _samples.pop(key, None)
        return None
    return sample


def current_heartbeat(project_id, env_key, agent_id):
    key = (project_id, _normalize_env_key(env_key), agent_id)
    with _lock:
        now = monotonic()
        sample = _active(key, now)
        if not sample or sample["local"]:
            return None
        values = {k: v for k, v in sample["control"].items() if k in _fields}
        if not values:
            return None
        return {**values, "received_at": sample["received_at"],
                "expires_in_ms": int((_ttl - (now - sample["tick"])) * 1000)}


def current_measurement(agent, agent_ids):
    pid, env, primary = _key(agent)
    with _lock:
        now = monotonic()
        samples = {aid: _active((pid, env, aid), now) for aid in dict.fromkeys([primary, *agent_ids])}
        live = {aid: sample for aid, sample in samples.items() if sample}
        latest = max((s for s in live.values() if s["control"] or s["business"]),
                     key=lambda s: s["tick"], default=None)
        metrics = {}
        if latest:
            control = {**latest["control"], "updated_at": latest["received_at"], "source": "runtime.sample"}
            metrics = {**control, "control": control, "business": dict(latest["business"])}
        services = {(aid, sid): {**values, "updated_at": s["received_at"], "source": "runtime.sample",
                                 "expires_in_ms": max(0, int((_ttl - (now - s["tick"])) * 1000))}
                    for aid, s in live.items() for sid, values in s["services"].items()}
        ttl = max(0, int((_ttl - (now - latest["tick"])) * 1000)) if latest else 0
        return metrics, services, ttl


def history_points(agents, window_sec=OPS_AGENT_METRIC_WINDOW_SEC):
    keys = set()
    for agent in agents:
        pid, env, primary = _key(agent)
        keys.update((pid, env, aid) for aid in [primary, *(agent.get("member_agent_ids") or [])] if aid)
    with _lock:
        now = time()
        points = [dict(p) for key in keys for p in _history.get(key, ()) if now - window_sec <= p["_ts"] <= now]
    points.sort(key=lambda p: p["_ts"])
    return points[-OPS_AGENT_METRIC_MAX_POINTS:]
