# -*- coding: utf-8 -*-
"""Change window and freeze governance service layer."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict
from services.ops.agent_scope import event_in_scope

from data.approvals import approval_expired, list_approvals
from services.ops import deps as ops_helpers
from services.ops.constants import OPS_EVENT_LOG_KEY


def build_summary(project_id: str = "", env_key: str = "production") -> Dict[str, Any]:
    pid = str(project_id or "").strip()
    env = ops_helpers._resolve_ops_env_key(env_key)
    events = ops_helpers._load_json_config(OPS_EVENT_LOG_KEY, [])
    if not isinstance(events, list):
        events = []
    recent = [x for x in events if event_in_scope(x, pid, env)]
    now = datetime.now(timezone.utc)
    high_risk = failed = succeeded = change_evt = samples = 0
    for item in recent:
        try:
            instant = datetime.fromisoformat(str(item.get("time") or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if not now - timedelta(days=1) <= instant.astimezone(timezone.utc) <= now:
            continue
        level = str(item.get("risk") or item.get("level") or item.get("severity") or "").lower()
        action = str(item.get("action") or "").lower()
        samples += 1
        if level in ("high", "critical"):
            high_risk += 1
        if item.get("ok") is False:
            failed += 1
        elif item.get("ok") is True:
            succeeded += 1
        if any(k in action for k in ("deploy", "migration", "release", "rollback")):
            change_evt += 1
    pending_approvals = 0
    for item in list_approvals():
        if not isinstance(item, dict):
            continue
        if str(item.get("status") or "").lower() in ("pending", "open"):
            if item.get("project_id") != pid or approval_expired(item):
                continue
            pending_approvals += 1
    reported = succeeded + failed
    metrics = {
        "recorded_events_24h": samples,
        "reported_results_24h": reported,
        "success_rate_24h": round(succeeded * 100 / reported, 1) if reported else None,
        "failure_rate_24h": round(failed * 100 / reported, 1) if reported else None,
        "pending_approvals": pending_approvals,
        "high_risk_actions_24h": high_risk,
        "failed_actions_24h": failed,
        "change_events_24h": change_evt,
    }
    freeze = ops_helpers._change_freeze_for_project(pid)
    choices = ops_helpers._list_topologies(pid, env) if pid else []
    row = next((item for item in choices if item.get("is_default")), {})
    tid = str(row.get("topology_id") or "")
    runtime = ops_helpers._runtime_active_for_scope(pid, env, tid) if tid else {}
    window = {
        "runtime_active": bool(runtime.get("active")),
        "runtime_live_verified": bool(runtime.get("live_verified")),
        "runtime_live_count": runtime.get("live_count", 0),
        "runtime_live_total": runtime.get("live_total", 0),
        "runtime_run_id": runtime.get("run_id", ""),
        "runtime_reason": runtime.get("reason", ""),
        "runtime_status": runtime.get("status", ""),
        "freeze_active": bool(freeze.get("active")),
        "freeze_reason": str(freeze.get("reason") or ""),
        "freeze_updated_at": str(freeze.get("updated_at") or ""),
        "topology_id": tid,
        "env_key": str(row.get("env_key") or env),
    }
    return {"ok": True, "project_id": pid, "metrics": metrics, "events": recent[:20], "window": window}


def set_freeze(project_id: str, active: bool, reason: str, actor: str) -> Dict[str, Any]:
    pid = str(project_id or "").strip()
    if not pid:
        return {"ok": False, "error": "missing_project_id"}
    saved = ops_helpers._save_change_freeze(pid, active, reason, actor)
    return {"ok": True, "project_id": pid, "window": saved}
