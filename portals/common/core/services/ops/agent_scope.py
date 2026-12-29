"""Bind agent polling, retries and reports to the enrolled node and project."""
from contextlib import contextmanager
from threading import RLock

from services.ops.topology_service import _normalize_env_key


_queue_lock = RLock()


@contextmanager
def job_transaction():
    """Keep selection and lease updates together without locking unrelated registry writes."""
    from models import db
    from services.ops.storage import _use_sqlite

    if not _use_sqlite():
        with _queue_lock:
            yield
        return
    db.init_db()
    with db.get_cursor() as cur:
        if db.__name__.endswith("db_postgres"):
            cur.execute("LOCK TABLE ops_agent_jobs IN SHARE ROW EXCLUSIVE MODE")
        else:
            cur.execute("UPDATE ops_agent_jobs SET status=status WHERE 0")
        yield


def same_scope(node, payload):
    project_id = str(node.get("project_id") or "").strip()
    env = node.get("env_key") or node.get("env")
    requested = payload.get("env_key") or payload.get("env")
    if payload.get("project_id") and project_id != payload["project_id"]:
        return False
    return not requested or _normalize_env_key(env) == _normalize_env_key(requested)


def owned_by(record, scope):
    return bool(record and scope.get("project_id") and scope.get("env_key")
                and record.get("project_id") == scope["project_id"] and same_scope(record, scope))


def job_in_scope(job, project_id, env_key):
    """Legacy unscoped jobs are visible only in the global administrator queue."""
    if not project_id and not env_key:
        return True
    payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
    owner = job.get("project_id") or payload.get("project_id")
    env = job.get("env_key") or job.get("env") or payload.get("env_key") or payload.get("env")
    if not owner or not env:
        return False
    scope = {"project_id": project_id or owner, "env_key": env_key or env}
    return same_scope(scope, job) and same_scope(scope, payload)


def binding_keys(bindings, agent_ids, scope):
    from services.ops.topology_service import _load_topology_registry

    topologies = {row["topology_id"] for row in _load_topology_registry()
                  if isinstance(row, dict) and row.get("topology_id") and owned_by(row, scope)}
    return [key for key, aid in bindings.items()
            if aid in agent_ids and "::" in key and key.split("::", 1)[0] in topologies]


def enrolled(node, agent_id, node_id, registry, *, registering=False):
    if not agent_id or not node_id or node.get("id") != node_id or not node.get("enabled", True):
        return False
    record = registry.get(agent_id)
    if not record:
        return registering
    if not registering and record.get("stale"):
        return False
    if record.get("node_id") and record["node_id"] != node_id:
        return False
    if registering and record.get("node_id") == node_id:
        # Previously, registration implicitly persisted production for every environment.
        return not record.get("project_id") or record["project_id"] == node.get("project_id")
    return same_scope(node, record)


def scoped_jobs(jobs, node, agent_id):
    for job in jobs:
        body = job.get("payload") or {}
        if not same_scope(node, job) or not same_scope(node, body):
            continue
        lease = job.get("lease") or {}
        if job.get("status") == "RUNNING" and lease.get("agent_id") and lease["agent_id"] != agent_id:
            continue
        if body.get("desired_agent_id") and body["desired_agent_id"] != agent_id:
            continue
        if job.get("node_id") != node["id"]:
            if not (job.get("project_id") or body.get("project_id")):
                continue
            # A specifically addressed node cannot be replaced by a same-named service.
            if body.get("dispatch_node_id") and not body.get("desired_agent_id"):
                continue
        yield job
