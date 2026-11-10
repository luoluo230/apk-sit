# -*- coding: utf-8 -*-
"""P6-01 Wave4: minimal release-ops KPI cards (7-day window)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict


def build_release_ops_kpis(project_id: str, days: int = 7) -> Dict[str, Any]:
    pid = str(project_id or "").strip()
    window = max(1, min(int(days or 7), 30))
    since = datetime.now(timezone.utc) - timedelta(days=window)
    builds = 0
    publish_fail = 0
    rollbacks = 0
    in_flight = 0
    try:
        from models.data import release_orders_db

        for _oid, row in (release_orders_db or {}).items():
            if not isinstance(row, dict):
                continue
            if str(row.get("project_id") or "") != pid:
                continue
            st = str(row.get("status") or "")
            if st in ("building", "precheck", "pending_approval", "publishing", "verifying", "draft", "planned"):
                in_flight += 1
            ts = _parse_ts(row.get("updated_at") or row.get("created_at"))
            if ts and ts >= since:
                if st in ("build_failed", "failed", "publish_failed", "verify_failed"):
                    publish_fail += 1
                if st == "rolled_back" or bool(row.get("rollback_at")):
                    rollbacks += 1
                if st in ("building", "artifacts_ready", "published", "verified", "build_failed"):
                    builds += 1
    except Exception:
        pass

    try:
        from services.build_history_service import count_recent_builds_for_project

        extra = count_recent_builds_for_project(pid, days=window)
        if isinstance(extra, int) and extra > builds:
            builds = extra
    except Exception:
        pass

    return {
        "window_days": window,
        "dev_build_count": builds,
        "prod_publish_fail_count": publish_fail,
        "rollback_count": rollbacks,
        "in_flight_order_count": in_flight,
    }


def _parse_ts(raw: Any):
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return datetime.fromisoformat(text)
    except Exception:
        return None
