"""Release order SQL. Persist each change, its dependent rows and audit event together."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List

from models.db import _db_lock, _get_conn, get_cursor, init_db


def append_event(cur, order_id: str, event_type: str, actor: str, from_status: str = "", to_status: str = "", payload=None):
    cur.execute(
        """
        INSERT INTO release_order_events (
            release_order_id, event_type, from_status, to_status, actor, payload, created_at
        ) VALUES (?,?,?,?,?,?,?)
        """,
        (order_id, event_type, from_status, to_status, actor, json.dumps(payload or {}, ensure_ascii=False), datetime.now().isoformat()),
    )


def list_rows(project_id, filters=None, limit=None):
    init_db()
    filters = filters or {}
    sql = (
        "SELECT o.*, s.active_bundle_id AS scope_bundle FROM release_orders o "
        "LEFT JOIN release_scopes s ON s.scope_id=o.scope_id WHERE o.project_id=?"
    )
    params: List[str] = [project_id]
    for key in ("env_key", "channel_id", "platform", "version_name", "version_code", "status"):
        value = str(filters.get(key) or "").strip()
        if value and value != "all":
            sql += f" AND o.{key}=?"
            params.append(value)
    sql += " ORDER BY o.updated_at DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(str(max(1, int(limit))))
    with _db_lock:
        rows = _get_conn().execute(sql, params).fetchall()
    return rows


def search_candidates(project_ids):
    """Page a batch of visible projects without a global cutoff or offset drift."""
    if not project_ids:
        return
    init_db()
    page_size = 400
    marks = ",".join("?" for _ in project_ids)
    select = (
        "SELECT project_id, release_order_id, version_name, version_code, status, payload, updated_at "
        f"FROM release_orders WHERE project_id IN ({marks})"
    )
    cursor = None
    while True:
        sql = select
        params = list(project_ids)
        if cursor:
            sql += " AND (updated_at, release_order_id) < (?, ?)"
            params.extend(cursor)
        sql += " ORDER BY updated_at DESC, release_order_id DESC LIMIT ?"
        with get_cursor() as cur:
            rows = cur.execute(sql, [*params, page_size]).fetchall()
        yield from rows
        if len(rows) < page_size:
            return
        cursor = rows[-1]["updated_at"], rows[-1]["release_order_id"]


def list_release_order_heads() -> List[Dict[str, str]]:
    """Newest-first order fields for every project. Does not poll Jenkins."""
    init_db()
    sql = (
        "SELECT project_id, release_order_id, version_name, status, updated_at, created_at "
        "FROM release_orders ORDER BY updated_at DESC"
    )
    with _db_lock:
        rows = _get_conn().execute(sql).fetchall()
    return [
        {
            "project_id": str(row["project_id"] or ""),
            "release_order_id": str(row["release_order_id"] or ""),
            "version_name": str(row["version_name"] or ""),
            "status": str(row["status"] or ""),
            "updated_at": str(row["updated_at"] or ""),
            "created_at": str(row["created_at"] or ""),
        }
        for row in rows
    ]


def get_row(project_id, order_id):
    init_db()
    with _db_lock:
        row = _get_conn().execute(
            "SELECT * FROM release_orders WHERE project_id=? AND release_order_id=?",
            (project_id, order_id),
        ).fetchone()
    return row


def insert(*, order_id, project_id, env_key, channel_id, platform, version, scope, binding,
           status, reason, record_payload, actor, now, batch_id="", artifacts=()):
    init_db()
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO release_orders (
                release_order_id, project_id, env_key, channel_id, platform, version_id,
                version_name, version_code, scope_id, topology_id, topology_binding_source,
                runtime_run_id, bundle_id, status, reason, payload, created_by, approved_by,
                created_at, updated_at, published_at, batch_id
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                order_id, project_id, env_key, channel_id, platform, str(version.get("id") or ""),
                str(version.get("version_name") or ""), str(version.get("version_code") or ""),
                str(scope.get("scope_id") or ""), str(binding.get("topology_id") or ""),
                str(binding.get("binding_source") or ""), "", "", status, reason,
                json.dumps(record_payload, ensure_ascii=False), actor, "", now, now, "", batch_id,
            ),
        )
        for artifact_type, url, path in artifacts:
            cur.execute(
                """
                INSERT INTO release_order_artifacts (
                    release_order_id, artifact_type, artifact_url, artifact_path, status, payload, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?)
                """,
                (order_id, artifact_type, url, path, "registered" if url or path else "missing", "{}", now, now),
            )
        append_event(cur, order_id, "created", actor, "", status, {"scope_id": scope.get("scope_id"), "topology_id": binding.get("topology_id")})


def _guarded_update(cur, statement, params, project_id, order_id, current):
    row = cur.execute(
        statement + " WHERE project_id=? AND release_order_id=? AND status=? AND updated_at=? RETURNING release_order_id",
        [*params, project_id, order_id, current["status"], current["updated_at"]],
    ).fetchone()
    if not row:
        raise ValueError("发布单已变更，请刷新后重新核对")


def transition(project_id, order_id, current, to_status, event_type, actor, payload, fields):
    init_db()
    sets = ["status=?", "updated_at=?"]
    params: List[Any] = [to_status, datetime.now().isoformat()]
    for key, value in fields.items():
        if key not in {"scope_id", "topology_id", "topology_binding_source", "runtime_run_id", "bundle_id", "approved_by", "published_at"}:
            continue
        sets.append(f"{key}=?")
        params.append(value)
    with get_cursor() as cur:
        _guarded_update(cur, f"UPDATE release_orders SET {', '.join(sets)}", params, project_id, order_id, current)
        append_event(cur, order_id, event_type, actor, current["status"], to_status, payload)


def edit_plan(project_id, order_id, order, reason, record_payload, now, actor, changed_fields):
    init_db()
    with get_cursor() as cur:
        _guarded_update(
            cur, "UPDATE release_orders SET reason=?, payload=?, updated_at=?",
            [reason, json.dumps(record_payload, ensure_ascii=False), now], project_id, order_id, order,
        )
        cur.execute("DELETE FROM release_order_prechecks WHERE release_order_id=?", (order_id,))
        cur.execute(
            "UPDATE release_approvals SET status='invalidated', updated_at=? WHERE release_order_id=? AND status='pending'",
            (now, order_id),
        )
        append_event(cur, order_id, "draft_updated", actor, order["status"], order["status"], {"changed_fields": changed_fields})


def active_bundle(scope_id):
    with _db_lock:
        row = _get_conn().execute(
            "SELECT active_bundle_id FROM release_scopes WHERE scope_id=?", (scope_id,)
        ).fetchone()
    return row["active_bundle_id"] if row else ""


def details(order_id):
    with _db_lock:
        conn = _get_conn()
        events = conn.execute(
            "SELECT * FROM release_order_events WHERE release_order_id=? ORDER BY id DESC", (order_id,)
        ).fetchall()
        artifacts = conn.execute(
            "SELECT * FROM release_order_artifacts WHERE release_order_id=? ORDER BY id", (order_id,)
        ).fetchall()
        precheck = conn.execute(
            "SELECT * FROM release_order_prechecks WHERE release_order_id=? ORDER BY id DESC LIMIT 1", (order_id,)
        ).fetchone()
        approvals = conn.execute(
            "SELECT * FROM release_approvals WHERE release_order_id=? ORDER BY created_at DESC", (order_id,)
        ).fetchall()
    return events, artifacts, precheck, approvals
