"""Environment-local observations used by overview, events and Agent details."""
from datetime import datetime, timezone
from hashlib import sha256

from services.ops.constants import OPS_ALERT_SNAPSHOT_KEY


def alert_key(project_id, env_key):
    from services.ops.topology_service import _normalize_env_key

    scope = f"{project_id}\0{_normalize_env_key(env_key)}".encode("utf-8")
    return f"{OPS_ALERT_SNAPSHOT_KEY}_{sha256(scope).hexdigest()}"


def read_alerts(project_id, env_key):
    from services.ops.storage import _load_json_config

    snapshot = _load_json_config(alert_key(project_id, env_key), {})
    if "alerts" not in snapshot:
        # Read pre-migration alerts only until this scope has its first sample.
        snapshot = _load_json_config(OPS_ALERT_SNAPSHOT_KEY, {})
    rows = snapshot.get("alerts")
    if not isinstance(rows, list):
        return []
    # Consumers check ownership. Agent detail also matches exact legacy Agent IDs.
    return [row for row in rows if isinstance(row, dict)]


def running_jobs(project_id, env_key):
    from services.ops.agent_registry_jobs import _parse_iso_datetime
    from services.ops.agent_scope import job_in_scope
    from services.ops.agent_service import _load_agent_policy
    from services.ops.storage import _load_agent_jobs

    cutoff = max(5, int(_load_agent_policy().get("lease_timeout_sec") or 60))
    now = datetime.now(timezone.utc)
    count = 0
    for job in _load_agent_jobs():
        if not isinstance(job, dict) or job.get("status") != "RUNNING":
            continue
        if not job_in_scope(job, project_id, env_key):
            continue
        lease = job.get("lease")
        stamp = _parse_iso_datetime(lease.get("leased_at")) if isinstance(lease, dict) else None
        if not stamp:
            continue
        if not stamp.tzinfo:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if 0 <= (now - stamp).total_seconds() < cutoff:
            count += 1
    return count
