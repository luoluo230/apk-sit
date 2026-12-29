"""Commit the active bundle, rollout plan, metrics and event as one transaction."""
from __future__ import annotations

import json

from models.db import get_cursor, init_db
from repositories.release_orders import append_event


def update_active(project_id, order, actor, now, *, ratio=None, reason=""):
    """A stale rollout cannot overwrite a hold, newer publication or another project."""
    init_db()
    oid, bid = order["release_order_id"], order["bundle_id"]
    with get_cursor() as cur:
        row = cur.execute(
            """
            SELECT b.payload AS bundle, o.payload AS plan, o.scope_id
              FROM release_orders o
              JOIN release_scopes s ON s.scope_id=o.scope_id AND s.project_id=o.project_id
              JOIN release_bundles b ON b.scope_id=s.scope_id AND b.project_id=s.project_id
             WHERE o.project_id=? AND o.release_order_id=? AND o.status=? AND o.updated_at=?
               AND b.release_order_id=o.release_order_id AND b.bundle_id=? AND o.bundle_id=b.bundle_id
               AND s.active_bundle_id=b.bundle_id AND b.publish_status='published'
            """, (project_id, oid, order["status"], order["updated_at"], bid),
        ).fetchone()
        if not row:
            raise ValueError("灰度发布单或线上包已变更，请刷新核实")
        bundle, plan = json.loads(row["bundle"]), json.loads(row["plan"])
        if str(plan.get("release_strategy") or "").strip().lower() != "gray":
            raise ValueError("仅灰度发布单允许调整比例")
        client = dict(bundle.get("client") or {})
        raw = client.get("rollout_percentage", bundle.get("rollout_percentage", plan.get("gray_ratio")))
        if type(raw) not in (int, str) or not str(raw).strip().isdigit():
            raise ValueError("当前灰度比例无效，请核实线上包")
        current = int(raw)
        if ratio is None:
            event, note = "gray_rollout_paused", "paused:" + reason
            detail = {"bundle_id": bid, "reason": reason}
            plan.update(gray_success_action="hold", gray_paused_at=now, gray_paused_reason=reason)
            bundle.update(gray_success_action="hold", gray_paused_at=now, gray_paused_reason=reason, gray_paused_by=actor)
        else:
            if any(item.get("gray_paused_at") or str(item.get("gray_success_action")).strip().lower() == "hold"
                   for item in (plan, bundle)):
                raise ValueError("灰度策略为保持当前比例，不可扩大放量")
            if order["status"] != "published" or type(ratio) is not int or not 0 <= current < ratio <= 100:
                raise ValueError("目标比例必须高于当前灰度比例且不超过 100")
            event, note = "gray_expanded", "expanded"
            detail = {"bundle_id": bid, "rollout_percentage": ratio}
            client["rollout_percentage"] = ratio
            bundle.update(client=client, rollout_percentage=ratio, gray_ratio=str(ratio),
                          gray_status="full" if ratio == 100 else "active", gray_expanded_at=now, gray_expanded_by=actor)
            plan["gray_ratio"] = str(ratio)
            if ratio == 100:
                plan["release_strategy"] = "standard"
        bundle["updated_at"] = now
        snapshots = list(plan.get("gray_metrics_snapshots") or [])
        snapshots.append(dict(at=now, rollout_percentage=ratio if ratio is not None else current,
                              bootstrap_ok=None, note=note[:200], actor=actor[:80]))
        plan["gray_metrics_snapshots"] = snapshots[-50:]
        saved = cur.execute(
            """UPDATE release_bundles SET payload=?, updated_at=?
                WHERE project_id=? AND bundle_id=? AND release_order_id=? AND scope_id=?
                  AND publish_status='published' AND payload=? RETURNING bundle_id""",
            (json.dumps(bundle, ensure_ascii=False), now, project_id, bid, oid, row["scope_id"], row["bundle"]),
        ).fetchone()
        if not saved:
            raise ValueError("线上包已变更，请刷新核实")
        saved = cur.execute(
            """UPDATE release_orders SET payload=?, updated_at=?
                WHERE project_id=? AND release_order_id=? AND bundle_id=? AND status=? AND updated_at=? AND payload=?
                  AND EXISTS (SELECT 1 FROM release_scopes WHERE scope_id=? AND project_id=? AND active_bundle_id=?)
                RETURNING release_order_id""",
            (json.dumps(plan, ensure_ascii=False), now, project_id, oid, bid, order["status"], order["updated_at"],
             row["plan"], row["scope_id"], project_id, bid),
        ).fetchone()
        if not saved:
            raise ValueError("灰度发布单已变更，请刷新核实")
        append_event(cur, oid, event, actor, order["status"], order["status"], detail)
