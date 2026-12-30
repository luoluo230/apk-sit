"""Approval service layer."""

from __future__ import annotations

import re
from typing import Any, Dict, Tuple

from repositories.admin import approvals_repo
from services.admin.envelope import ok, fail, attach_legacy_error


def create_approval_request(data: Dict[str, Any], username: str, project_id: str = "") -> Tuple[Dict[str, Any], int]:
    fields = ("type", "target_type", "target_id", "reason")
    if not isinstance(data, dict) or any(not isinstance(data.get(key, ""), str) for key in fields):
        return {"error": "请检查申请内容"}, 400
    atype = (data.get("type") or data.get("target_type") or "").strip()
    valid_types = {t[0] for t in approvals_repo.list_approval_types()}
    if atype not in valid_types:
        return attach_legacy_error(fail("无效的审批类型", code="validation_error", legacy={"error": "无效的审批类型"})), 400
    target_id = data.get("target_id", "").strip()
    if not target_id:
        return {"error": "请填写关联对象 ID"}, 400
    if atype == "version_rollback" and not project_id:
        return {"error": "版本回退申请需要选择所属项目"}, 400
    reason = data.get("reason", "").strip()
    if "submission_id" in data:
        key = data["submission_id"]
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{32}", key):
            return {"error": "提交标识无效，请刷新后重试"}, 400
        aid, inserted = approvals_repo.create_once(atype, username, target_id, reason, project_id, key)
        if not aid:
            return {"error": "提交内容已变更，请核对原申请后重新提交"}, 409
    else:
        aid = approvals_repo.create(atype, username, atype, target_id, reason, project_id=project_id)
        inserted = True
    if inserted:
        approvals_repo.audit("approval_create", f"{atype} {target_id}")
        approvals_repo.notify(username, "approval_result", "审批已提交", f"类型：{atype}，对象：{target_id}",
                              f"/admin/approval?approval_id={aid}", aid, "approval")
    return ok({"id": aid, "type": atype, "target_id": target_id}, legacy={"success": True, "id": aid}), 200


def decide_approval(aid: str, action: str, username: str, comment: str = "") -> Tuple[Dict[str, Any], int]:
    if action not in ("approve", "reject"):
        return attach_legacy_error(fail("无效操作", code="validation_error", legacy={"error": "无效操作"})), 400
    accepted, err = approvals_repo.decide(aid, username, action, comment)
    if not accepted:
        if err == "无权处理该申请":
            return attach_legacy_error(fail(err, code="forbidden", legacy={"error": err})), 403
        status = 409 if (err and ("已" in err or "状态" in err)) else 400
        return attach_legacy_error(fail(err or "操作失败", code="conflict" if status == 409 else "bad_request", legacy={"error": err or "操作失败"})), status

    approval = approvals_repo.find_approval(aid)
    if approval:
        applicant = approval.get("applicant", "")
        approvals_repo.notify(
            applicant,
            "approval_result",
            "审批已%s" % ("通过" if action == "approve" else "驳回"),
            comment or ("已%s" % ("通过" if action == "approve" else "驳回")),
            f"/admin/approval?approval_id={aid}",
            aid,
            "approval",
        )
        target_status = "published" if action == "approve" else "rejected"
        approvals_repo.sync_publish_state(
            str(approval.get("type") or ""),
            str(approval.get("target_id") or ""),
            target_status,
            str(approval.get("id") or ""),
        )
    approvals_repo.audit("approval_%s" % action, aid)
    return ok({"id": aid, "action": action}, legacy={"success": True}), 200
