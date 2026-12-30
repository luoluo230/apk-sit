"""Separate orchestration progress from service availability."""
import logging
from datetime import datetime, timezone

from services.ops.runtime_readiness import sample
from services.ops.storage import _load_runtime_runs
from services.ops.topology_service import _normalize_env_key


def _created(row):
    # Reading a flow's status may update updated_at. It must never reorder start and stop.
    try:
        dt = datetime.fromisoformat(str(row.get("created_at") or row.get("updated_at") or "").replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def pending_transition(scope):
    """Read the latest transition without running live probes under the edit lock."""
    pid, env, tid = (scope.get(k) for k in ("project_id", "env_key", "topology_id"))
    if not (pid and env and tid):
        return None
    rows = (r for r in _load_runtime_runs(pid, env, tid)
            if r.get("project_id") == pid and r.get("topology_id") == tid
            and _normalize_env_key(r.get("env_key")) == _normalize_env_key(env)
            and r.get("op") in ("start", "stop"))
    last = max(rows, key=_created, default=None)
    if last and last.get("status") in ("queued", "pending", "running"):
        return last
    return None


def _runtime_active_for_scope(project_id, env_key, topology_id):
    pid = str(project_id or "").strip()
    env = _normalize_env_key(env_key)
    tid = str(topology_id or "").strip()
    rows = [r for r in _load_runtime_runs(pid, env, tid)
            if isinstance(r, dict) and r.get("project_id") == pid and _normalize_env_key(r.get("env_key")) == env
            and (not tid or r.get("topology_id") == tid)]
    result = dict(active=False, live_verified=False, live_count=0, live_total=0,
                  run_id="", status="", reason="no_start_run", topology_id=tid)
    start = max((r for r in rows if r.get("op") == "start"), key=_created, default=None)
    if start:
        tid = start.get("topology_id") or ""
    stop = max((r for r in rows if r.get("op") == "stop" and r.get("topology_id") == tid),
               key=_created, default=None)
    if stop and (not start or _created(stop) >= _created(start)):
        status = str(stop.get("status") or "").lower()
        reason = "stop_in_progress" if status in ("queued", "pending", "running") else (
            "stopped_after_start" if status == "success" else "stop_failed")
        return dict(result, topology_id=tid, run_id=stop.get("run_id"), status=status, reason=reason)
    if not start:
        return result
    status = str(start.get("status") or "").lower()
    result.update(topology_id=tid, run_id=start.get("run_id"), status=status)
    if status in ("queued", "pending", "running"):
        return dict(result, reason="start_in_progress")
    if status != "success" or not result["run_id"]:
        return dict(result, reason="start_failed")
    try:
        result.update(sample(pid, env, tid, start))
    except Exception:
        logging.getLogger(__name__).exception("Runtime probe failed for %s/%s/%s", pid, env, tid)
        return dict(result, reason="probe_failed")
    if result["live_total"] and result["live_count"] == result["live_total"]:
        return dict(result, active=True, live_verified=True, reason="start_alive")
    return dict(result, reason="not_ready")
