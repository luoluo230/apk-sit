"""Restore a previously published order and preserve both sides of the audit trail."""
import json

from models.db import get_cursor, init_db
from repositories.release_orders import append_event


def _save(cur, sql, params):
    if not cur.execute(sql + " RETURNING 1", params).fetchone():
        raise ValueError("回滚期间交付线或发布单已变更，请刷新核实")


def _bundle(cur, project, scope, bundle_id, expected):
    row = cur.execute(
        """SELECT bundle_id, release_order_id, payload, published_at, published_by
             FROM release_bundles
            WHERE project_id=? AND scope_id=? AND bundle_id=? AND publish_status=?""",
        (project, scope, bundle_id, expected),
    ).fetchone()
    if not row:
        raise ValueError("回滚包与当前项目、交付线或发布状态不符")
    data = json.loads(row["payload"])
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in (
        ("project_id", project), ("scope_id", scope), ("bundle_id", bundle_id),
    )):
        raise ValueError("回滚包标识与存储记录不符")
    return row, data


def _save_bundle(cur, row, data, previous, now):
    _save(cur, """UPDATE release_bundles
                     SET publish_status=?, payload=?, published_at=?, published_by=?, updated_at=?
                   WHERE project_id=? AND scope_id=? AND bundle_id=? AND publish_status=?
                     AND release_order_id=? AND payload=?""",
          (data["publish_status"], json.dumps(data, ensure_ascii=False), data["published_at"],
           data["published_by"], now, data["project_id"], data["scope_id"], row["bundle_id"],
           previous, row["release_order_id"], row["payload"]))


def restore(project, target, actor, now, *, expected_order_id="", check_transition, reason=""):
    init_db()
    scope, oid, bid = target["scope_id"], target["release_order_id"], target["bundle_id"]
    live = target["active_bundle_id"]
    if live == bid:
        raise ValueError("目标 Bundle 已经是当前生效版本，无需回滚")
    if not live:
        raise ValueError("当前交付线没有生效包，请刷新核实")
    check_transition(target["status"], "published")
    with get_cursor() as cur:
        _save(cur, """UPDATE release_scopes SET active_bundle_id=?, updated_at=?
                       WHERE project_id=? AND scope_id=? AND active_bundle_id=?
                         AND env_key=? AND channel_id=? AND platform=?""",
              (bid, now, project, scope, live, target["env_key"], target["channel_id"], target["platform"]))
        current, old = _bundle(cur, project, scope, live, "published")
        history, restored = _bundle(cur, project, scope, bid, "superseded")
        previous_id = current["release_order_id"]
        if expected_order_id and previous_id != expected_order_id:
            raise ValueError("线上版本已更换，不能回滚旧批次")
        if history["release_order_id"] != oid:
            raise ValueError("目标发布单与回滚包不匹配")
        previous = None
        if previous_id:
            previous = cur.execute(
                """SELECT * FROM release_orders WHERE project_id=? AND scope_id=?
                     AND release_order_id=? AND bundle_id=? AND env_key=? AND channel_id=? AND platform=?""",
                (project, scope, previous_id, live, target["env_key"], target["channel_id"], target["platform"]),
            ).fetchone()
            if not previous:
                raise ValueError("线上发布单与交付线不一致")
            check_transition(previous["status"], "rolled_back")
            _save(cur, """UPDATE release_orders SET status='rolled_back', updated_at=?
                            WHERE project_id=? AND release_order_id=? AND scope_id=? AND bundle_id=?
                              AND status=? AND updated_at=?""",
                  (now, project, previous_id, scope, live, previous["status"], previous["updated_at"]))
        old.update(publish_status="superseded", updated_at=now,
                   published_at=current["published_at"], published_by=current["published_by"])
        restored.update(publish_status="published", rollback_of_bundle_id=live,
                        published_at=now, published_by=actor, updated_at=now)
        _save_bundle(cur, current, old, "published", now)
        _save_bundle(cur, history, restored, "superseded", now)
        _save(cur, """UPDATE release_orders SET status='published', published_at=?, updated_at=?
                       WHERE project_id=? AND release_order_id=? AND scope_id=? AND bundle_id=?
                         AND status=? AND updated_at=?""",
              (now, now, project, oid, scope, bid, target["status"], target["updated_at"]))
        detail = {"reason": reason, "bundle_id": bid, "previous_bundle_id": live, "scope_id": scope}
        if previous:
            append_event(cur, previous_id, "rolled_back", actor, previous["status"], "rolled_back", detail)
        append_event(cur, oid, "rollback_restored", actor, target["status"], "published", detail)
        return dict(previous) if previous else None
