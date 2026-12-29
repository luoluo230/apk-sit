from __future__ import annotations
import os
from datetime import datetime
from typing import Any, Dict
from repositories import release_approvals
from services.release.order_helpers import _now_iso
import logging

logger = logging.getLogger(__name__)

def _notify_awaiting_approval(project_id: str, order_id: str, order: Dict[str, Any], actor: str) -> None:
    """Outbound approval webhook (Feishu/DingTalk + generic webhook)."""
    approval_id = ""
    for row in order.get("approvals") or []:
        if isinstance(row, dict) and str(row.get("status") or "") == "pending":
            approval_id = str(row.get("approval_id") or "")
            break
    payload = {
        "project_id": project_id,
        "release_order_id": order_id,
        "approval_id": approval_id,
        "env_key": order.get("env_key"),
        "version_name": order.get("version_name"),
        "version_code": order.get("version_code"),
        "channel_id": order.get("channel_id"),
        "platform": order.get("platform"),
        "requested_by": actor,
    }
    try:
        from services.notify.outbound_webhook import notify_release_event

        notify_release_event(
            "release_awaiting_approval",
            payload,
            title="发布单待审批",
            summary=(
                f"project={project_id}\n"
                f"order={order_id}\n"
                f"approval={approval_id}\n"
                f"version={order.get('version_name')}/{order.get('version_code')}\n"
                f"env={order.get('env_key')}\n"
                f"actor={actor}"
            ),
        )
    except Exception:
        logger.exception("approval webhook notify failed order=%s", order_id)


def scan_approval_sla_timeouts(*, project_id: str = "") -> int:
    """Fire approval_sla_timeout webhook for pending approvals past SLA."""
    try:
        sla_hours = max(1, int(os.getenv("RELEASE_APPROVAL_SLA_HOURS", "24")))
    except (TypeError, ValueError):
        sla_hours = 24
    cutoff = datetime.now().timestamp() - sla_hours * 3600
    fired = 0
    for row in release_approvals.pending(project_id):
        try:
            created = datetime.fromisoformat(str(row["created_at"] or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if created.timestamp() > cutoff or not release_approvals.claim_timeout(row, sla_hours, _now_iso()):
            continue
        # Commit the marker and audit entry before starting asynchronous dispatch.
        try:
            from services.notify.outbound_webhook import notify_release_event

            fields = {key: row[key] for key in (
                "approval_id", "release_order_id", "project_id", "env_key", "version_name", "version_code",
            )}
            notify_release_event("approval_sla_timeout", {**fields, "sla_hours": sla_hours})
        except Exception:
            logger.exception("Approval timeout dispatch failed for %s", row["approval_id"])
        fired += 1
    return fired
