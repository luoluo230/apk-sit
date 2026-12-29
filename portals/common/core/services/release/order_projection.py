from __future__ import annotations
from typing import Any, Dict
from models.db import _get_conn
from services.release.order_diagnostics import _build_pipeline_snapshot, summarize_order_diagnostic_issues
from services.release.order_helpers import _channel_name, _decode
from services.release.version_id_utils import canonicalize_version_id


def _order_from_row(row, *, include_details: bool = False) -> Dict[str, Any]:
    payload = _decode(row["payload"], {}) or {}
    scope_row = _get_conn().execute(
        "SELECT active_bundle_id FROM release_scopes WHERE scope_id=?",
        (row["scope_id"],),
    ).fetchone()
    result = {
        "release_order_id": row["release_order_id"],
        "project_id": row["project_id"],
        "env_key": row["env_key"],
        "channel_id": row["channel_id"],
        "channel_name": _channel_name(row["channel_id"]),
        "platform": row["platform"],
        "version_id": canonicalize_version_id(row["project_id"], row["version_id"]),
        "version_name": row["version_name"],
        "version_code": row["version_code"],
        "scope_id": row["scope_id"],
        "topology_id": row["topology_id"],
        "topology_binding_source": row["topology_binding_source"],
        "runtime_run_id": row["runtime_run_id"],
        "bundle_id": row["bundle_id"],
        "active_bundle_id": str(scope_row["active_bundle_id"] or "") if scope_row else "",
        "status": row["status"],
        "reason": row["reason"],
        "created_by": row["created_by"],
        "approved_by": row["approved_by"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "published_at": row["published_at"],
        "batch_id": str(row["batch_id"] or "") if "batch_id" in row.keys() else "",
        "payload": payload,
    }
    if include_details:
        order_id = row["release_order_id"]
        conn = _get_conn()
        result["events"] = [
            {
                **dict(event),
                "payload": _decode(event["payload"], {}) or {},
            }
            for event in conn.execute(
                "SELECT * FROM release_order_events WHERE release_order_id=? ORDER BY id DESC", (order_id,)
            ).fetchall()
        ]
        result["artifacts"] = [
            {**dict(item), "payload": _decode(item["payload"], {}) or {}}
            for item in conn.execute(
                "SELECT * FROM release_order_artifacts WHERE release_order_id=? ORDER BY id", (order_id,)
            ).fetchall()
        ]
        precheck = conn.execute(
            "SELECT * FROM release_order_prechecks WHERE release_order_id=? ORDER BY id DESC LIMIT 1", (order_id,)
        ).fetchone()
        result["latest_precheck"] = (
            {"ok": bool(precheck["ok"]), "payload": _decode(precheck["payload"], {}) or {}, "created_at": precheck["created_at"]}
            if precheck
            else {}
        )
        result["approvals"] = [dict(item) for item in conn.execute(
            "SELECT * FROM release_approvals WHERE release_order_id=? ORDER BY created_at DESC", (order_id,)
        ).fetchall()]
        precheck_payload = (result.get("latest_precheck") or {}).get("payload") or {}
        pipeline_snapshot = _build_pipeline_snapshot(
            str(row["project_id"]),
            str(row["version_id"] or ""),
            str(row["channel_id"] or ""),
        )
        if pipeline_snapshot:
            result["pipeline_snapshot"] = pipeline_snapshot
        result["diagnostic_issues"] = summarize_order_diagnostic_issues(
            result,
            precheck_payload,
            pipeline_snapshot=pipeline_snapshot,
        )
        from services.release.client_health_service import build_client_health_panel

        result["client_health"] = build_client_health_panel(
            events=result.get("events") or [],
            scope_id=str(result.get("scope_id") or ""),
        )
    return result
