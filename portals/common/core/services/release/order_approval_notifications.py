from __future__ import annotations
import os
from datetime import datetime
from typing import Any, Dict, List
from models.db import get_cursor, init_db
from services.release.order_helpers import _event, _now_iso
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
    init_db()
    with get_cursor() as cur:
        sql = (
            "SELECT a.approval_id, a.release_order_id, a.created_at, o.project_id, o.env_key, "
            "o.version_name, o.version_code FROM release_approvals a "
            "JOIN release_orders o ON o.release_order_id = a.release_order_id "
            "WHERE a.status='pending'"
        )
        params: List[Any] = []
        if project_id:
            sql += " AND o.project_id=?"
            params.append(project_id)
        rows = cur.execute(sql, params).fetchall()
        for row in rows:
            created = str(row["created_at"] or "")
            try:
                ts = datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
            except (TypeError, ValueError):
                continue
            if ts > cutoff:
                continue
            note = str(row["note"] or "")
            if "sla_timeout_notified" in note:
                continue
            cur.execute(
                "UPDATE release_approvals SET note=?, updated_at=? WHERE approval_id=?",
                ((note + ";sla_timeout_notified").strip(";"), _now_iso(), row["approval_id"]),
            )
            _event(
                cur,
                str(row["release_order_id"]),
                "approval_sla_timeout",
                "system",
                "awaiting_approval",
                "awaiting_approval",
                {"approval_id": row["approval_id"], "sla_hours": sla_hours},
            )
            try:
                from services.notify.outbound_webhook import notify_release_event

                notify_release_event(
                    "approval_sla_timeout",
                    {
                        "approval_id": row["approval_id"],
                        "release_order_id": row["release_order_id"],
                        "project_id": row["project_id"],
                        "env_key": row["env_key"],
                        "version_name": row["version_name"],
                        "version_code": row["version_code"],
                        "sla_hours": sla_hours,
                    },
                )
            except Exception:
                pass
            fired += 1
    return fired
