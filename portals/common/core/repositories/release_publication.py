"""Publish a bundle only while the confirmed delivery line still points to its predecessor."""
import json

from models.db import get_cursor, init_db
from repositories.release_orders import append_event


def _save(cur, sql, params):
    if not cur.execute(sql + " RETURNING 1", params).fetchone():
        raise ValueError("线上版本或发布单已变更，请刷新后重新核对")


def _replace_active(cur, order, now):
    active = cur.execute(
        """SELECT bundle_id, payload FROM release_bundles WHERE project_id=? AND scope_id=?
           AND env_key=? AND channel_id=? AND platform=? AND publish_status='published'""",
        (order["project_id"], order["scope_id"], order["env_key"], order["channel_id"], order["platform"]),
    ).fetchall()
    expected = order["active_bundle_id"]
    if [row["bundle_id"] for row in active] != ([expected] if expected else []):
        raise ValueError("线上包与交付线记录不一致，请核实")
    if not expected:
        return
    original = active[0]["payload"]
    previous = json.loads(original)
    if previous.get("bundle_id") != expected or previous.get("scope_id") != order["scope_id"]:
        raise ValueError("线上包标识不一致，请核实")
    previous.update(publish_status="superseded", updated_at=now)
    _save(cur, """UPDATE release_bundles SET publish_status='superseded', payload=?, updated_at=?
                   WHERE bundle_id=? AND publish_status='published' AND payload=?""",
          (json.dumps(previous, ensure_ascii=False), now, expected, original))


def publish(order, bundle, actor, now):
    init_db()
    project_id, order_id = order["project_id"], order["release_order_id"]
    bundle_id = bundle["bundle_id"]
    server = bundle["server"]
    topology_id, runtime_run_id = server["topology_id"], server["runtime_run_id"]
    keys = ("project_id", "release_order_id", "scope_id", "env_key", "channel_id")
    if any(order[k] != bundle.get(k) for k in keys) or bundle["client"].get("platform") != order["platform"]:
        raise ValueError("发布包与发布单交付范围不一致")
    bundle = {**bundle, "supersedes_bundle_id": order["active_bundle_id"]}
    with get_cursor() as cur:
        _save(cur, """UPDATE release_scopes SET active_bundle_id=?, updated_at=?
                       WHERE project_id=? AND scope_id=? AND env_key=? AND channel_id=? AND platform=?
                         AND COALESCE(active_bundle_id,'')=?""",
              (bundle_id, now, project_id, order["scope_id"], order["env_key"], order["channel_id"],
               order["platform"], order["active_bundle_id"]))
        _save(cur, """UPDATE release_orders SET status='published', bundle_id=?, topology_id=?, runtime_run_id=?,
                            topology_binding_source=?, published_at=?, updated_at=?
                       WHERE project_id=? AND release_order_id=? AND scope_id=? AND status='publishing'
                         AND env_key=? AND channel_id=? AND platform=? AND version_code=? AND version_name=?""",
              (bundle_id, topology_id, runtime_run_id, str(server.get("binding_source") or ""), now, now,
               project_id, order_id, order["scope_id"], order["env_key"], order["channel_id"], order["platform"],
               order["version_code"], order["version_name"]))
        _replace_active(cur, order, now)
        cur.execute(
            """
            INSERT INTO release_bundles (
                bundle_id, release_order_id, project_id, scope_id, env_key, channel_id,
                publish_status, topology_id, runtime_run_id, version_name, version_code,
                platform, payload, published_at, published_by, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                bundle_id, order_id, project_id, order["scope_id"], order["env_key"], order["channel_id"],
                "published", topology_id, runtime_run_id, order["version_name"], order["version_code"],
                order["platform"], json.dumps(bundle, ensure_ascii=False), now, actor, now, now,
            ),
        )
        append_event(cur, order_id, "published", actor, "publishing", "published",
                     {"bundle_id": bundle_id, "topology_id": topology_id, "runtime_run_id": runtime_run_id})
