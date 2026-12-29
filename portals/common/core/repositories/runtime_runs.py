"""Runtime orchestration records for SQLite and PostgreSQL, including node progress and logs."""
import json
from datetime import datetime, timezone

from models.db import get_cursor, init_db


def _decode(value, default):
    try:
        return json.loads(value) if value else default
    except (TypeError, ValueError):
        return default


def _row(row):
    data = dict(row)
    data["nodes"] = _decode(data.get("nodes"), [])
    result = _decode(data.get("result"), {})
    info = result.pop("_orchestration", {}) if isinstance(result, dict) else {}
    data["result"] = result
    if isinstance(info, dict):
        for key in ("topology_name", "items", "logs", "managed"):
            if key in info:
                data[key] = info[key]
    return data


def recent(project_id="", env_key="", topology_id=""):
    init_db()
    parts, values = [], []
    for key, value in (("project_id", project_id), ("env_key", env_key), ("topology_id", topology_id)):
        if value:
            parts.append(key + "=?")
            values.append(value)
    where = " WHERE " + " AND ".join(parts) if parts else ""
    with get_cursor() as cur:
        rows = cur.execute("SELECT * FROM ops_runtime_runs" + where +
                           " ORDER BY created_at DESC, run_id DESC LIMIT 80", tuple(values)).fetchall()
    return [_row(row) for row in rows]


def find(run_id):
    init_db()
    with get_cursor() as cur:
        row = cur.execute("SELECT * FROM ops_runtime_runs WHERE run_id=?", (run_id,)).fetchone()
    return _row(row) if row else None


def save(rows):
    init_db()
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    with get_cursor() as cur:
        for row in rows:
            if not isinstance(row, dict) or not str(row.get("run_id") or "").strip():
                continue
            result = row.get("result", {})
            extra = {k: row[k] for k in ("topology_name", "items", "logs", "managed") if k in row}
            if extra:
                result = {**result, "_orchestration": extra}
            cur.execute(
                """INSERT INTO ops_runtime_runs (run_id, project_id, env_key, topology_id,
                   op, status, nodes, result, error, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(run_id) DO UPDATE SET
                     status=excluded.status, nodes=excluded.nodes, result=excluded.result,
                     error=excluded.error, updated_at=excluded.updated_at
                   WHERE ops_runtime_runs.project_id=excluded.project_id
                     AND ops_runtime_runs.env_key=excluded.env_key
                     AND ops_runtime_runs.topology_id=excluded.topology_id
                     AND ops_runtime_runs.op=excluded.op
                     AND lower(ops_runtime_runs.status) IN ('running','queued','pending')""",
                (row["run_id"], row.get("project_id", ""), row.get("env_key", ""),
                 row.get("topology_id", ""), row.get("op", ""), row.get("status", ""),
                 json.dumps(row.get("nodes", []), ensure_ascii=False), json.dumps(result, ensure_ascii=False),
                 row.get("error", ""), row.get("created_at") or now, row.get("updated_at") or now),
            )
