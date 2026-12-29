"""Change a confirmed release scope and its bundle history in a single transaction."""
import json

from models.db import get_cursor, init_db
from repositories.release_orders import append_event
from repositories.release_publication import _save


def _read_bundle(cur, keys, bid):
    row = cur.execute(
        """SELECT release_order_id, publish_status, payload FROM release_bundles
           WHERE project_id=? AND scope_id=? AND env_key=? AND channel_id=? AND platform=? AND bundle_id=?""",
        (*keys, bid),
    ).fetchone()
    if not row:
        raise ValueError("发布包不存在或不属于该交付线")
    data = json.loads(row["payload"])
    expected = (*keys[:4], bid, row["release_order_id"], row["publish_status"])
    actual = tuple(data.get(key) for key in (
        "project_id", "scope_id", "env_key", "channel_id", "bundle_id", "release_order_id", "publish_status"
    ))
    if expected != actual or (data.get("client") or {}).get("platform") != keys[4]:
        raise ValueError("发布包内容与交付线记录不一致")
    return row, data


def _write_bundle(cur, original, data, now, *, activate=False):
    fields = "published_at=?, published_by=?, " if activate else ""
    extra = (now, data["published_by"]) if activate else ()
    _save(cur, f"""UPDATE release_bundles SET {fields}publish_status=?, payload=?, updated_at=?
                   WHERE bundle_id=? AND release_order_id=? AND publish_status=? AND payload=?""",
          (*extra, data["publish_status"], json.dumps(data, ensure_ascii=False), now, data["bundle_id"],
           original["release_order_id"], original["publish_status"], original["payload"]))
    _sync_version(cur, data, now, activate)


def _sync_version(cur, bundle, now, activate):
    """Update only the matching version projection, never an unrelated channel."""
    row = cur.execute(
        """SELECT v.version_id, v.payload FROM project_versions v JOIN release_orders o
             ON o.project_id=v.project_id AND o.version_id=v.version_id
           WHERE o.project_id=? AND o.scope_id=? AND o.release_order_id=? AND o.bundle_id=?""",
        (bundle["project_id"], bundle["scope_id"], bundle["release_order_id"], bundle["bundle_id"]),
    ).fetchone()
    if not row:
        return
    version = json.loads(row["payload"])
    if version.get("scope_id") and version["scope_id"] != bundle["scope_id"]:
        return
    if not activate and version.get("active_bundle_id") != bundle["bundle_id"]:
        return
    version.update(active_bundle_id=bundle["bundle_id"] if activate else "", scope_id=bundle["scope_id"],
                   publish_status=bundle["publish_status"], updated_at=now)
    _save(cur, """UPDATE project_versions SET payload=?, updated_at=?
                  WHERE project_id=? AND version_id=? AND payload=?""",
          (json.dumps(version, ensure_ascii=False), now, bundle["project_id"], row["version_id"], row["payload"]))


def _validate_order(cur, keys, data, order_id):
    oid = data["release_order_id"]
    if not oid or (order_id and order_id != oid):
        raise ValueError("目标包与发布单不匹配")
    # A direct switch can only select an existing, previously published order.
    _save(cur, """UPDATE release_orders SET status=status
                  WHERE project_id=? AND scope_id=? AND env_key=? AND channel_id=? AND platform=?
                  AND release_order_id=? AND bundle_id=? AND status IN ('published','verified')""",
          (*keys, oid, data["bundle_id"]))


def change(scope, expected, actor, now, *, target="", order_id="", mode="", gray_ratio="", reason=""):
    init_db()
    keys = tuple(scope[k] for k in ("project_id", "scope_id", "env_key", "channel_id", "platform"))
    sid = scope["scope_id"]
    live = scope.get("active_bundle_id") or ""
    if expected != live:
        raise ValueError("生效包已变化，请刷新后核对")
    if not live and not target:
        raise ValueError("当前 Scope 没有线上生效 Bundle")
    if mode == "rollback" and not live:
        raise ValueError("没有生效包，无法回滚")
    detail = {"scope_id": sid, "previous_bundle_id": live, "bundle_id": target, "reason": reason, "mode": mode}
    with get_cursor() as cur:
        # Serialize all mutations of the same delivery line before touching either bundle.
        _save(cur, """UPDATE release_scopes SET active_bundle_id=?, updated_at=?
                      WHERE project_id=? AND scope_id=? AND env_key=? AND channel_id=? AND platform=?
                        AND COALESCE(active_bundle_id,'')=? AND updated_at=?""",
              (target, scope["updated_at"] if live == target else now, *keys, live, scope["updated_at"]))
        rows = cur.execute("SELECT bundle_id FROM release_bundles WHERE scope_id=? AND publish_status='published'",
                           (sid,)).fetchall()
        if [row["bundle_id"] for row in rows] != ([live] if live else []):
            raise ValueError("生效包与交付线指针不一致")
        if target:
            original, bundle = _read_bundle(cur, keys, target)
            _validate_order(cur, keys, bundle, order_id)
            if live == target:
                return {"scope_id": sid, "bundle_id": target, "status": "already_active", "bundle": bundle}
            if bundle["publish_status"] != "superseded":
                raise ValueError("只能切换到该交付线已被替换的历史发布包")
        if live:
            current, previous = _read_bundle(cur, keys, live)
            previous.update(publish_status="superseded" if target else "revoked", updated_at=now)
            if not target:
                previous.update(revoked_by=actor, revoked_at=now, revoke_reason=reason)
            _write_bundle(cur, current, previous, now)
        if not target:
            append_event(cur, previous["release_order_id"], "scope_revoked", actor, "published", "revoked", detail)
            return {"scope_id": sid, "revoked_bundle_id": live, "status": "revoked"}
        bundle.update(publish_status="published", publish_mode=mode, published_at=now, published_by=actor,
                      updated_at=now, supersedes_bundle_id=live, publish_reason=reason)
        if gray_ratio:
            bundle["gray_ratio"] = gray_ratio
        _write_bundle(cur, original, bundle, now, activate=True)
        append_event(cur, bundle["release_order_id"], "scope_activated", actor, "superseded", "published", detail)
        return {"scope_id": sid, "bundle_id": target, "status": "published", "bundle": bundle}
