"""Match a topology retry to its pending request and claim an approval once."""
from datetime import datetime, timezone
from urllib.parse import unquote

from data.approvals import APPROVALS_FILE, approval_expired, create_approval
from repositories.admin import shared_documents


def authorize_run(req, node, actor, validation):
    if not validation.get("ok") or not validation.get("require_approval"):
        return validation
    project = node["project_id"]
    key = validation["approval_target_id"]
    prefix = key.rsplit(":", 1)[0] + ":"
    result = dict(validation, approved=False, approved_ref=None)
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
    result["approval_id"] = create_approval("gm_ops_action", actor, "ops_runtime", key,
                                            reason=req["reason"], project_id=project)
    return result
