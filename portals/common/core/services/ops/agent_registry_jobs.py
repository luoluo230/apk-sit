# -*- coding: utf-8 -*-
"""Agent registry job enqueue / reconcile helpers."""

from __future__ import annotations

from services.ops import shared_bootstrap as _boot
from services.ops.agent_scope import job_transaction

globals().update({k: getattr(_boot, k) for k in dir(_boot) if not k.startswith("__")})

def _idempotency_key(node_id: str, action_type: str, target: str, payload: Dict[str, Any], ticket_id: str) -> str:
    body = {
        "node_id": str(node_id or ""),
        "action_type": str(action_type or ""),
        "target": str(target or ""),
        "payload": payload if isinstance(payload, dict) else {},
        "ticket_id": str(ticket_id or ""),
    }
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

@job_transaction()
def _enqueue_agent_job(node_id: str, action_type: str, target: str, payload: Dict[str, Any], validation: Dict[str, Any]) -> Dict[str, Any]:
    jobs = _load_agent_jobs()
    idem_key = _idempotency_key(node_id, action_type, target, payload, str(validation.get("ticket_id") or ""))
    for x in reversed(jobs):
        if not isinstance(x, dict):
            continue
        if str(x.get("idempotency_key") or "") != idem_key:
            continue
        st = str(x.get("status") or "").upper()
        if st in ("PENDING", "RUNNING", "SUCCESS"):
            return x
    job_id = "job-" + uuid.uuid4().hex[:16]
    now = _now_iso()
    item = {
        "job_id": job_id,
        "node_id": str(node_id or ""),
        "action_type": str(action_type or ""),
        "target": str(target or ""),
        "payload": payload if isinstance(payload, dict) else {},
        "risk": str(validation.get("risk") or ""),
        "ticket_id": str(validation.get("ticket_id") or ""),
        "reason": str(validation.get("reason") or ""),
        "requested_by": str(session.get("user") or "intranet-ops"),
        "require_approval": bool(validation.get("require_approval")),
        "approved": bool(validation.get("approved")),
        "approval_id": str((validation.get("approved_ref") or {}).get("id") or ""),
        "approval_target_id": str(validation.get("approval_target_id") or ""),
        "status": "PENDING",
        "created_at": now,
        "updated_at": now,
        "lease": {},
        "attempt": 0,
        "max_retries": int(_load_agent_policy().get("max_retries") or 2),
        "priority": int((payload or {}).get("priority") or 100),
        "preempt": bool((payload or {}).get("preempt") or False),
        "idempotency_key": idem_key,
        "result": {},
    }
    jobs.append(item)
    _save_agent_jobs(jobs)
    return item

def _agent_status_terminal(status: str) -> bool:
    s = str(status or "").upper()
    return s in ("SUCCESS", "FAILED", "CANCELED", "TIMEOUT")

def _parse_iso_datetime(value: str) -> Optional[datetime]:
    v = str(value or "").strip()
    if not v:
        return None
    try:
        if v.endswith("Z"):
            v = v[:-1] + "+00:00"
        return datetime.fromisoformat(v)
    except Exception:
        return None

def _agent_managed_service_ids(agent_id: str, pull_node_id: str = "") -> set:
    ids: set = set()
    pull_nid = str(pull_node_id or "").strip()
    if pull_nid:
        ids.add(pull_nid)
    aid = str(agent_id or "").strip()
    if not aid:
        return ids
    reg = _load_agent_registry_v2()
    agent = reg.get(aid) if isinstance(reg.get(aid), dict) else {}
    for svc in agent.get("services") if isinstance(agent.get("services"), list) else []:
        if not isinstance(svc, dict):
            continue
        for key in ("service_id", "node_id"):
            val = str(svc.get(key) or "").strip()
            if val:
                ids.add(val)
    if aid == CANONICAL_LOCAL_AGENT_ID:
        ids.update(_GAMESERVER_PROCESS_SERVICE_IDS)
    return ids

def _job_desired_service_id(job: Dict[str, Any]) -> str:
    if not isinstance(job, dict):
        return ""
    payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
    for key in ("desired_server_id", "desired_service_id"):
        val = str(payload.get(key) or "").strip()
        if val:
            return val
    return str(job.get("target") or job.get("node_id") or "").strip()

def _job_matches_agent(job: Dict[str, Any], agent_id: str, pull_node_id: str) -> bool:
    if not isinstance(job, dict):
        return False
    job_nid = str(job.get("node_id") or "").strip()
    desired = _job_desired_service_id(job)
    service_ids = _agent_managed_service_ids(agent_id, pull_node_id)
    if job_nid and job_nid in service_ids:
        return True
    if desired and desired in service_ids:
        return True
    return False

def _reconcile_agent_jobs(
    node_id: str,
    jobs: List[Dict[str, Any]],
    *,
    lease_timeout_sec: int,
    max_retries: int,
    agent_id: str = "",
) -> bool:
    changed = False
    now = datetime.now(timezone.utc)
    service_ids = _agent_managed_service_ids(agent_id, node_id) if agent_id else {str(node_id or "").strip()}
    for item in jobs:
        if not isinstance(item, dict):
            continue
        job_nid = str(item.get("node_id") or "").strip()
        desired = _job_desired_service_id(item)
        if agent_id:
            if job_nid not in service_ids and desired not in service_ids:
                continue
        elif job_nid != node_id:
            continue
        status = str(item.get("status") or "").upper()
        if status != "RUNNING":
            continue
        lease = item.get("lease") if isinstance(item.get("lease"), dict) else {}
        leased_at = _parse_iso_datetime(str(lease.get("leased_at") or item.get("updated_at") or ""))
        if not leased_at:
            continue
        age = (now.replace(tzinfo=None) - leased_at.replace(tzinfo=None)).total_seconds()
        if age < max(5, int(lease_timeout_sec)):
            continue
        attempts = int(item.get("attempt") or 0)
        if attempts < max_retries:
            item["status"] = "PENDING"
            item["updated_at"] = _now_iso()
            item["attempt"] = attempts + 1
            item["lease"] = {}
        else:
            item["status"] = "TIMEOUT"
            item["updated_at"] = _now_iso()
            item["result"] = {"message": "lease timeout reached max retries"}
        changed = True
    return changed

def _desired_agent_upgrade(agent_id: str, policy: Dict[str, Any]) -> Dict[str, Any]:
    rollout = policy.get("rollout") if isinstance(policy.get("rollout"), dict) else {}
    if not rollout.get("enabled"):
        return {"upgrade": False}
    desired_version = str(rollout.get("desired_version") or "").strip()
    if not desired_version:
        return {"upgrade": False}
    allow_ids = rollout.get("allow_ids") if isinstance(rollout.get("allow_ids"), list) else []
    channel = str(rollout.get("channel") or "stable")
    percent = int(rollout.get("percent") or 0)
    if allow_ids and agent_id in allow_ids:
        return {"upgrade": True, "desired_version": desired_version, "channel": channel}
    if percent <= 0:
        return {"upgrade": False}
    slot = int(hashlib.sha256(str(agent_id or "").encode("utf-8")).hexdigest()[:8], 16) % 100
    if slot < percent:
        return {"upgrade": True, "desired_version": desired_version, "channel": channel}
    return {"upgrade": False}
