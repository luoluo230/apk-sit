"""Match a topology retry to its pending request and claim an approval once."""
from datetime import datetime, timezone
from urllib.parse import quote, unquote

from data.approvals import APPROVALS_FILE, approval_expired, build_approval, notify_submitted
from repositories.admin import shared_documents


def authorize_run(req, node, actor, validation, *, purpose=""):
    if not validation.get("ok") or not validation.get("require_approval"):
        return validation
    project = node["project_id"]
    key = validation["approval_target_id"]
    if purpose:
        body = req["payload"]
        # Keep manual actions separate from topology runs and from other console/target choices.
        scope = (purpose, body.get("topology_node_id", ""), body.get("desired_role", ""),
                 int(body.get("launch_visible_console", False)))
        key = ":".join(quote(str(part), safe="") for part in scope) + ":" + key
    prefix = key.rsplit(":", 1)[0] + ":"
    result = dict(validation, approved=False, approved_ref=None, approval_target_id=key)
    candidate = build_approval("gm_ops_action", actor, "ops_runtime", key, req["reason"], project)
    with shared_documents.edit((APPROVALS_FILE, list)) as (rows,):
        for row in reversed(rows):
            if (row.get("type") != "gm_ops_action" or row.get("target_type") != "ops_runtime"
                    or row.get("project_id") != project or row.get("applicant") != actor
                    or not str(row.get("target_id") or "").startswith(prefix)
                    or row.get("claimed_at") or approval_expired(row)
                    or row.get("status") not in ("pending", "approved")):
                continue
            result["approval_id"] = row["id"]
            result["approval_target_id"] = row["target_id"]
            if row["status"] == "approved":
                row["claimed_at"] = datetime.now(timezone.utc).isoformat()
                req["ticket_id"] = unquote(row["target_id"][len(prefix):])
                result.update(ticket_id=req["ticket_id"], approved=True, approved_ref=dict(row))
            return result
        # The lookup and append share the document lock, including concurrent first requests.
        rows.append(candidate)
    notify_submitted(candidate, rows)
    result["approval_id"] = candidate["id"]
    return result


def authorize_agent_command(req, node, validation, purpose):
    """Reuse a pending ticket and never enqueue a job that the Agent cannot lease."""
    from flask import jsonify

    result = authorize_run(req, node, req["approver"], validation, purpose=purpose)
    if result.get("require_approval") and not result.get("approved"):
        aid = result["approval_id"]
        return result, (jsonify(ok=False, error="approval_required", approval_id=aid,
                                message=f"待审批，尚未派发。审批单 {aid}，审批通过后请重新操作。"), 412)
    return result, None
