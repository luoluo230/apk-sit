# -*- coding: utf-8 -*-
"""Approval workflow."""

import uuid
from datetime import datetime
from repositories.admin import shared_documents

from data._store import APPROVALS_FILE, APPROVAL_RECORDS_FILE, load_document, save_document
from data.projects import resolve_project_id
from repositories.admin import users_repo as _users_repo


def _user_role(username: str) -> str:
    row = _users_repo.get_user(username) or {}
    return str(row.get("role") or "user")

approvals_db = load_document(APPROVALS_FILE, [])
approval_records_db = load_document(APPROVAL_RECORDS_FILE, {})


def list_approvals():
    return shared_documents.read(APPROVALS_FILE)


def approval_expired(approval):
    value = approval.get('expires_at')
    if value is None or value == '':
        return False
    try:
        deadline = datetime.fromisoformat(str(value).strip().replace('Z', '+00:00'))
    except ValueError:
        return True
    return deadline <= datetime.now(deadline.tzinfo)

APPROVAL_TYPES = [
    ('version_publish', '版本发布'),
    ('version_rollback', '版本回退'),
    ('delete_project', '删除项目'),
    ('delete_version', '删除版本'),
    ('delete_jenkins', '删除 Jenkins 实例'),
    ('batch_delete_tasks', '批量删除任务'),
    ('news_publish', '新闻发布'),
    ('welfare_publish', '福利发布'),
    ('forum_post_publish', '官方帖子发布'),
    ('gm_ops_action', '运维高危动作'),
]


def save_approvals():
    save_document(APPROVALS_FILE, approvals_db)


def save_approval_records():
    save_document(APPROVAL_RECORDS_FILE, approval_records_db)


def get_approved_approval(atype, target_id):
    """获取已通过的审批单（用于高危操作前置校验）。target_id 需与创建时一致。"""
    tid = (target_id or '').strip()
    for a in list_approvals():
        if a.get('type') == atype and (a.get('target_id') or '').strip() == tid and a.get('status') == 'approved':
            if not approval_expired(a):
                return a
    return None


def build_approval(atype, applicant, target_type, target_id, reason='', project_id=''):
    """构建记录，供单独创建和需要原子检查的审批共用。"""
    aid = uuid.uuid4().hex[:16]
    resolved_project_id = resolve_project_id(project_id) or str(project_id or '').strip()
    return {
        'id': aid, 'type': atype, 'status': 'pending', 'applicant': applicant,
        'target_type': target_type, 'target_id': target_id, 'reason': reason or '',
        'project_id': resolved_project_id,
        'created_at': datetime.now().isoformat(), 'updated_at': datetime.now().isoformat(),
        'approvers': [],  # 可扩展为配置的审批人列表
    }


def notify_submitted(row, rows):
    approvals_db[:] = rows
    atype, applicant, aid = row["type"], row["applicant"], row["id"]
    try:
        from services.webhook import fire_feishu

        fire_feishu("approval_submitted", f"类型={atype} 申请人={applicant} id={aid}")
    except Exception:
        pass


def create_approval(atype, applicant, target_type, target_id, reason='', project_id=''):
    """创建审批单，返回 id。"""
    row = build_approval(atype, applicant, target_type, target_id, reason, project_id)
    rows = shared_documents.append(APPROVALS_FILE, row)
    notify_submitted(row, rows)
    return row["id"]


def submit_once(atype, applicant, target_id, reason, project_id, submission_id):
    """Return (id, inserted). A conflicting reuse has no matching approval ID."""
    row = build_approval(atype, applicant, atype, target_id, reason, project_id)
    row["submission_id"] = submission_id
    with shared_documents.edit((APPROVALS_FILE, list)) as (rows,):
        for existing in rows:
            if existing.get("applicant") != applicant or existing.get("submission_id") != submission_id:
                continue
            fields = ("type", "target_id", "project_id", "reason")
            if any(existing.get(field) != row[field] for field in fields):
                return None, False
            return existing["id"], False
        rows.append(row)
    notify_submitted(row, rows)
    return row["id"], True


def _own_rollback(row, username):
    return row.get("type") == "version_rollback" and row.get("applicant") == username


def get_pending_approvals_for_user(username):
    """待当前用户审批的列表（管理员或配置的审批人）。"""
    role = _user_role(username)
    is_admin_user = role in ('super_admin', 'admin')
    out = []
    for a in list_approvals():
        if a.get('status') != 'pending' or approval_expired(a) or _own_rollback(a, username):
            continue
        if is_admin_user:
            out.append(a)
        else:
            approvers = a.get('approvers') or []
            if username in approvers:
                out.append(a)
    out.sort(key=lambda x: x.get('created_at') or '', reverse=True)
    return out


def approve_or_reject(approval_id, username, action, comment=''):
    """审批通过或驳回。返回 (True, None) 或 (False, error_msg)。"""
    if action not in ("approve", "reject"):
        return False, '无效操作'
    admin = _user_role(username) in ("super_admin", "admin")
    with shared_documents.edit((APPROVALS_FILE, list), (APPROVAL_RECORDS_FILE, dict)) as (rows, records):
        row = next((item for item in rows if item.get("id") == approval_id), None)
        if not row:
            return False, '审批单不存在'
        if _own_rollback(row, username) or (not admin and username not in (row.get("approvers") or [])):
            return False, '无权处理该申请'
        if row.get('status') != 'pending':
            return False, '该申请已处理'
        if approval_expired(row):
            return False, '该申请已过期，请重新提交'
        now = datetime.now().isoformat()
        row.update(status='approved' if action == 'approve' else 'rejected', updated_at=now)
        records.setdefault(approval_id, []).append({
            'approver': username, 'action': action, 'comment': comment or '', 'at': now,
        })
    approvals_db[:] = rows
    approval_records_db.update(records)
    try:
        from services.webhook import fire_feishu

        title = "approval_approved" if action == "approve" else "approval_rejected"
        fire_feishu(title, f"审批单={approval_id} 操作人={username}")
    except Exception:
        pass
    return True, None
