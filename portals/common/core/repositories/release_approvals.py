"""Persistence and compare-and-set operations for release approvals."""
from models.db import get_cursor, init_db
from repositories.release_orders import append_event


def pending(project_id):
    init_db()
    sql = (
        "SELECT a.approval_id, a.release_order_id, a.created_at, a.note, o.project_id, o.env_key, "
        "o.version_name, o.version_code FROM release_approvals a "
        "JOIN release_orders o ON o.release_order_id=a.release_order_id "
        "WHERE a.status='pending' AND o.status='awaiting_approval'"
    )
    with get_cursor() as cur:
        return cur.execute(sql + " AND o.project_id=?", (project_id,)).fetchall() if project_id else cur.execute(sql).fetchall()


def claim_timeout(row, sla_hours, now):
    note = str(row["note"] or "")
    marker = "sla_timeout_notified"
    if marker in note.split(";"):
        return False
    with get_cursor() as cur:
        claimed = cur.execute(
            "UPDATE release_approvals SET note=?, updated_at=? WHERE approval_id=? AND release_order_id=? "
            "AND status='pending' AND COALESCE(note,'')=? AND EXISTS (SELECT 1 FROM release_orders "
            "WHERE project_id=? AND release_order_id=? AND status='awaiting_approval') RETURNING approval_id",
            ((note + ";" + marker).strip(";"), now, row["approval_id"], row["release_order_id"], note,
             row["project_id"], row["release_order_id"]),
        ).fetchone()
        if not claimed:
            return False
        append_event(cur, row["release_order_id"], "approval_sla_timeout", "system", "awaiting_approval",
                     "awaiting_approval", {"approval_id": row["approval_id"], "sla_hours": sla_hours})
    return True


def approve(project_id, order_id, actor, note, current, now, final_status, select_tier):
    with get_cursor() as cur:
        # Serialize tiers per order, including requests arriving from different workers.
        claimed = cur.execute(
            "UPDATE release_orders SET updated_at=? WHERE project_id=? AND release_order_id=? "
            "AND status='awaiting_approval' AND updated_at=? RETURNING release_order_id",
            (now, project_id, order_id, current["updated_at"]),
        ).fetchone()
        if not claimed:
            raise ValueError("审批状态已变更，请刷新后核对")
        rows = cur.execute(
            "SELECT approval_id, note FROM release_approvals WHERE release_order_id=? AND status='pending' "
            "ORDER BY created_at ASC", (order_id,),
        ).fetchall()
        selected = select_tier(rows, note)
        updated = cur.execute(
            "UPDATE release_approvals SET status='approved', approved_by=?, note=?, updated_at=? "
            "WHERE approval_id=? AND status='pending' AND COALESCE(note,'')=? RETURNING approval_id",
            (actor, str(selected["note"] or note), now, selected["approval_id"], str(selected["note"] or "")),
        ).fetchone()
        if not updated:
            raise ValueError("审批记录已变更，请刷新后核对")
        remaining = cur.execute(
            "SELECT COUNT(*) AS cnt FROM release_approvals WHERE release_order_id=? AND status='pending'",
            (order_id,),
        ).fetchone()["cnt"]
        details = {"note": note, "approval_id": selected["approval_id"]}
        if not remaining:
            cur.execute(
                "UPDATE release_orders SET status=?, approved_by=? WHERE project_id=? AND release_order_id=?",
                (final_status, actor, project_id, order_id),
            )
            append_event(cur, order_id, "approved", actor, current["status"], final_status, {**details, "all_tiers": True})
        else:
            append_event(cur, order_id, "approval_tier_passed", actor, current["status"], current["status"],
                         {**details, "remaining_tiers": remaining})


def find_for_webhook(approval_id, release_order_id):
    if not approval_id and not release_order_id:
        return {}
    init_db()
    sql = (
        "SELECT a.approval_id, a.release_order_id, a.status, o.project_id "
        "FROM release_approvals a JOIN release_orders o ON o.release_order_id=a.release_order_id "
    )
    with get_cursor() as cur:
        if approval_id:
            row = cur.execute(sql + "WHERE a.approval_id=?", (approval_id,)).fetchone()
            if row and (not release_order_id or row["release_order_id"] == release_order_id):
                return dict(row)
            return {}
        # An order-only callback must not advance multiple tiers when replayed.
        rows = cur.execute(
            sql + "WHERE a.release_order_id=? AND a.status IN ('pending','approved') LIMIT 2",
            (release_order_id,),
        ).fetchall()
        if len(rows) > 1:
            raise ValueError("approval_id required for multi-tier approval")
        return dict(rows[0]) if rows else {}
