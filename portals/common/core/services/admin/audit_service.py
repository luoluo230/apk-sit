"""Audit filter/export service."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Any, Dict, List, Tuple

from repositories.admin import audit_repo


AUDIT_ACTION_ZH = {
    "system_settings_update": "保存配置",
    "jenkins_update": "更新构建节点",
    "task_handoff": "任务交接",
    "task_comment": "任务评论",
    "task_update_status": "任务状态变更",
    "project_member": "成员权限变更",
    "users_import": "导入用户",
    "reset_password": "重置密码",
    "create_task": "创建任务",
    "task_delete": "删除任务",
    "task_batch_delete": "批量删除任务",
    "create_project": "创建项目",
    "delete_project": "删除项目",
    "create_project_version": "创建版本",
    "change_password": "修改密码",
    "approval_create": "发起审批",
    "approval_approve": "审批通过",
    "version_publish": "版本发布",
    "task_upload": "上传附件",
    "approval_reject": "驳回审批",
    "channel_create": "创建渠道",
    "channel_update": "更新渠道",
    "channel_delete": "删除渠道",
    "commercial_release": "商业发布",
    "ops_platform_change_freeze": "变更冻结",
    "delete_user": "删除用户",
    "create_user": "创建用户",
    "update_user": "更新用户",
    "login": "登录",
    "logout": "退出登录",
}


def date_range(args):
    """Reject ambiguous or malformed bounds instead of silently widening the export."""
    values = []
    errors = []
    for key, label in (("date_from", "开始日期"), ("date_to", "结束日期")):
        supplied = args.getlist(key)
        value = (args.get(key) or "").strip()
        if len(supplied) > 1:
            errors.append(f"{label}只能指定一次")
            value = ""
        if value:
            try:
                if len(value) != 10 or date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except ValueError:
                errors.append(f"{label}无效，请重新选择")
                value = ""
        values.append(value)
    start, end = values
    if start and end and start > end:
        errors.append("开始日期不能晚于结束日期")
    return start, end, "，".join(errors)


def action_label(action: str) -> str:
    key = str(action or "").strip()
    if not key or key == "-":
        return "暂无"
    return AUDIT_ACTION_ZH.get(key, key.replace("_", " "))


def filter_entries(entries: List[Dict[str, Any]], user_filter: str, action_filter: str, date_from: str, date_to: str, keyword: str = "") -> List[Dict[str, Any]]:
    out = entries
    if user_filter:
        out = [e for e in out if (e.get("user") or "").strip() == user_filter.strip()]
    if action_filter:
        out = [e for e in out if (e.get("action") or "").strip() == action_filter.strip()]
    if date_from:
        out = [e for e in out if (e.get("timestamp") or "")[:10] >= date_from]
    if date_to:
        out = [e for e in out if (e.get("timestamp") or "")[:10] <= date_to]
    if keyword and keyword.strip():
        kw = keyword.strip().lower()
        out = [e for e in out if any(kw in str(field or "").lower() for field in (
            e.get("user"), e.get("action"), action_label(e.get("action")), e.get("details"), e.get("ip"),
            "通过审批" if e.get("action") == "approval_approve" else ""
        ))]
    return out


def query_entries(user_filter: str, action_filter: str, date_from: str, date_to: str, keyword: str = "") -> List[Dict[str, Any]]:
    entries = list(reversed(audit_repo.list_entries()))
    return filter_entries(entries, user_filter, action_filter, date_from, date_to, keyword)


def export_csv(user_filter: str, action_filter: str, date_from: str, date_to: str, keyword: str = "") -> Tuple[bytes, str]:
    entries = query_entries(user_filter, action_filter, date_from, date_to, keyword)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["时间", "用户", "操作", "详情", "IP"])
    for e in entries:
        w.writerow([
            (e.get("timestamp") or "")[:19],
            e.get("user") or "",
            e.get("action") or "",
            e.get("details") or "",
            e.get("ip") or "",
        ])
    data = buf.getvalue().encode("utf-8-sig")
    fn = "audit_log_" + datetime.now().strftime("%Y%m%d_%H%M") + ".csv"
    return data, fn
