"""Latest authenticated measurements for topology inspectors, local to this worker."""
from collections import OrderedDict
from math import isfinite
from threading import Lock
from time import monotonic

from services.ops.topology_service import _normalize_env_key


_samples = OrderedDict()
_lock = Lock()
_fields = ("cpu_percent", "mem_percent", "disk_percent", "qps", "rtt_ms")
_ttl = 15


def record_heartbeat(agent, payload):
    key = (agent["project_id"], _normalize_env_key(agent.get("env_key")), agent["agent_id"])
    raw = payload.get("metrics")
    raw = raw if isinstance(raw, dict) else {}
    control = raw.get("control") if isinstance(raw.get("control"), dict) else raw
    values = {}
    for field in _fields:
        value = control.get(field)
        if type(value) not in (float, int) or value < 0 or value > 1e308 or not isfinite(value):
            continue
        if field.endswith("_percent") and value > 100:
            continue
        values[field] = value
    with _lock:
        _samples.pop(key, None)
        if values and str(agent.get("status") or "").upper() == "ONLINE":
            _samples[key] = (monotonic(), {**values, "received_at": agent["last_seen"]})
            if len(_samples) > 8192:
                _samples.popitem(last=False)


def current_heartbeat(project_id, env_key, agent_id):
    key = (project_id, _normalize_env_key(env_key), agent_id)
    with _lock:
        sample = _samples.get(key)
        if not sample:
            return None
        age = monotonic() - sample[0]
        if age >= _ttl:
            _samples.pop(key, None)
            return None
        return {**sample[1], "expires_in_ms": int((_ttl - age) * 1000)}
