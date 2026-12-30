# -*- coding: utf-8 -*-
"""Admin approval page."""

import html
from datetime import datetime
from .record_pages import href, page_for, pager
from data.approvals import approval_expired, list_approvals
from repositories.admin.approvals_repo import decision_history
from services.authz import has_scope

from models.data import (
    APPROVAL_TYPES,
    get_pending_approvals_for_user,
)
from routes.admin.views.common import (
    approval_project_id as resolve_approval_project_id,
    clean_display_text,
    visible_project_choices,
)


def _approval_project_id_for_row(approval):
    explicit_project_id = str((approval or {}).get('project_id') or '').strip()
    if explicit_project_id:
        return explicit_project_id
    inferred_project_id = resolve_approval_project_id(approval)
    return str(inferred_project_id or '').strip()


def _detail_card(row, return_url, decision):
    if not row:
        return ""
    def field(value):
        return html.escape(str(value or "—"))

    status = row.get("status")
    if status == "pending" and approval_expired(row):
        status = "expired"
    label, tone = {"approved": ("已通过", "success"), "rejected": ("已拒绝", "danger"),
                   "expired": ("已过期", "warning")}.get(status, ("待审批", "warning"))
    history = "".join(
        f'<p>{field(item.get("at"))} · {field(item.get("approver"))} · '
        f'{"通过" if item.get("action") == "approve" else "驳回"}</p>'
        f'<p style="white-space:pre-wrap">{field(item.get("comment"))}</p>'
        for item in decision_history(row["id"]))
    return f"""
    <section class="studio-config-panel" id="approvalDetail" style="overflow-wrap:anywhere">
      <div class="studio-section-head"><h2>审批详情</h2>
        <span class="pm-tag pm-tag--{tone}">{label}</span>
        <a class="pm-btn pm-btn--compact" href="{return_url}">返回列表</a>
      </div>
      <p>{field(dict(APPROVAL_TYPES).get(row.get("type")))} · {field(row.get("target_id"))}</p>
      {"<p>本单需由其他审批人复核，审批通过不会自动回退。</p>" if row.get("type") == "version_rollback" else ""}
      <p>{field(row.get("applicant"))} · {field(row.get("created_at"))}</p>
      <p style="white-space:pre-wrap">{field(row.get("reason"))}</p>{history}{decision}
    </section>"""


def _urgent(row):
    if row.get("status") != "pending" or not row.get("expires_at"):
        return False
    try:
        deadline = datetime.fromisoformat(str(row["expires_at"]).strip().replace("Z", "+00:00"))
    except ValueError:
        return False
    return 0 < (deadline - datetime.now(deadline.tzinfo)).total_seconds() <= 86400


def _select_options(items, selected=""):
    return "".join(
        f'<option value="{html.escape(value)}"{" selected" if value == selected else ""}>{html.escape(label)}</option>'
        for value, label in items
    )


def render_approval_page(username, selected_project_id, get_csrf_token, detail=None, args=None):
    args = args or {}
    kind = args.get("type", "").strip()
    urgent = args.get("urgent") == "1"
    labels = dict(APPROVAL_TYPES)
    pending = get_pending_approvals_for_user(username) if has_scope("approval.manage") else []
    actionable = detail and any(item["id"] == detail["id"] for item in pending)
    mine = [item for item in list_approvals() if item.get("applicant") == username]
    mine.sort(key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)

    def matches(item):
        return ((not kind or item.get("type") == kind)
                and (not urgent or _urgent(item))
                and (not selected_project_id or _approval_project_id_for_row(item) == selected_project_id))

    pending = list(filter(matches, pending))
    mine = list(filter(matches, mine))
    path = "/admin/approval"
    params = dict(project_id=selected_project_id, type=kind, urgent="1" if urgent else "")
    for key, items in (("pending_page", pending), ("mine_page", mine)):
        index = page_for(args.get(key), len(items))
        if index:
            params[key] = index
    project_items = [(item["id"], item["name"]) for item in visible_project_choices(username)]
    project_opts = _select_options(project_items, selected_project_id)
    projects = dict(project_items)
    type_opts = _select_options(APPROVAL_TYPES)
    type_filters = _select_options(APPROVAL_TYPES, kind)
    if kind and kind not in labels:
        type_filters += _select_options([(kind, "未知类型")], kind)
    decision = ""
    if actionable:
        aid = html.escape(detail["id"])
        decision = f"""
        <div class="ap-decision" data-id="{aid}">
          <button type="button" class="record-btn primary" disabled data-decision="approve">通过</button>
          <button type="button" class="record-btn danger" disabled data-decision="reject">驳回</button>
        </div>"""

    def record(item, own):
        url = href(path, {**params, "approval_id": item["id"]})
        stamp = html.escape((item.get("created_at") or "").replace("T", " ")[:19])
        kind_name = html.escape(labels.get(item.get("type"), item.get("type") or "审批事项"))
        subject = html.escape(clean_display_text(item.get("target_id"), "未命名对象"))
        target = f'<td><a href="{url}">{subject}</a></td>'
        start = f'<tr><td title="{stamp}">{stamp[5:16] if own else stamp[:16]}</td><td>{kind_name}</td>'
        if own:
            status = item.get("status")
            if status == "pending" and approval_expired(item):
                status = "expired"
            label, tone = {"approved": ("已通过", "green"), "rejected": ("已拒绝", "red"),
                           "expired": ("已过期", "amber")}.get(status, ("待审批", "amber"))
            return start + target + f'<td><span class="record-tag {tone}">{label}</span></td></tr>'
        pid = _approval_project_id_for_row(item)
        project = projects.get(pid) or pid or "未绑定项目"
        reason = html.escape(clean_display_text(item.get("reason"), "未填写申请说明"))
        name = html.escape(clean_display_text(item.get("applicant"), "—"))
        return (start + f'<td>{name}</td><td>{html.escape(project)}</td>' + target +
                f'<td>{reason}</td><td><a href="{url}">查看详情</a></td></tr>')

    def table(items, key, title, table_id, columns, empty):
        index = params.get(key, 0)
        own = key == "mine_page"
        rows = "".join(record(item, own) for item in items[index * 8:index * 8 + 8])
        if not rows:
            rows = f'<tr><td colspan="{len(columns)}" class="record-empty">{empty}</td></tr>'
        pagination = pager(path, title, params, key, index, len(items)) if len(items) > 8 else ""
        count = "" if own else f"<span>{len(items)}</span>"
        headings = "".join(f"<th>{c}</th>" for c in columns)
        return f"""
        <section class="record-card">
          <h2>{title}{count}</h2>
          <div class="record-scroll">
            <table id="{table_id}" aria-label="{title}">
              <thead><tr>{headings}</tr></thead><tbody>{rows}</tbody>
            </table>
          </div>
          {pagination}
        </section>"""

    pending_table = table(pending, "pending_page", "待我审批", "apPendingTable",
                          "申请时间 类型 申请人 项目 对象 说明 操作".split(), "暂无待审批")
    mine_table = table(mine, "mine_page", "我的申请", "apMineTable",
                       "申请时间 类型 对象 状态".split(), "暂无申请记录")
    return f'''
    <link rel="stylesheet" href="/static/admin/records.css?v=20261230-4">
    <section class="record-page approval-page">
      <div class="record-heading">
        <h1>审批中心</h1>
        <button type="button" class="record-btn primary add" aria-controls="createApprovalForm" aria-expanded="false" disabled id="newApproval">发起申请</button>
      </div>
      {_detail_card(detail, href(path, params), decision)}
      <form class="record-filter" method="get" action="/admin/approval">
        <select name="type" aria-label="类型"><option value="">全部类型</option>{type_filters}</select>
        <select name="urgent" aria-label="紧急程度" title="紧急指 24 小时内到期的待处理单">
          <option value="">全部时限</option><option value="1"{" selected" if urgent else ""}>仅显示紧急</option>
        </select>
        <select name="project_id" aria-label="项目"><option value="">全部项目</option>{project_opts}</select>
        <button type="submit" class="record-btn primary">筛选</button>
        <a class="record-btn" href="/admin/approval">重置</a>
      </form>
      {'<p class="ap-note">仅显示 24 小时内到期的待处理单。</p>' if urgent else ''}
      <div id="approvalFeedback" role="status" class="studio-feedback is-hidden">
        <p id="approvalFeedbackText"></p>
      </div>
      <div id="createApprovalForm" class="studio-config-panel is-hidden">
        <form id="approvalCreate" class="studio-form-grid">
          <div class="studio-form-field"><label for="approvalType">审批类型</label><select id="approvalType" required>{type_opts}</select></div>
          <div class="studio-form-field"><label for="approvalProjectId">所属项目</label><select id="approvalProjectId"><option value="">未绑定项目</option>{project_opts}</select></div>
          <div class="studio-form-field"><label for="approvalTargetId">关联对象 ID</label><input type="text" id="approvalTargetId" placeholder="如项目 ID 或版本号"></div>
          <div class="studio-form-field studio-form-field--full"><label for="approvalReason">申请说明</label><input type="text" id="approvalReason" placeholder="简要说明"></div>
          <p id="rollbackNotice" class="studio-form-field--full" hidden>填写拟回退的版本。其他审批人复核后仅记录决定，不会自动回退。</p>
          <div class="studio-form-field studio-form-field--full"><button type="submit" class="pm-btn pm-btn--primary">提交申请</button></div>
        </form>
      </div>
      {pending_table}
      {mine_table}
    </section>
    <div id="approveModal" class="pm-modal-root is-hidden" role="dialog" aria-modal="true" aria-label="审批意见">
      <div class="pm-modal-mask"></div>
      <div class="pm-modal pm-modal--480" onclick="event.stopPropagation()">
        <div class="pm-modal-head"><div><h2>审批意见</h2><p>可选填写说明后确认。</p></div></div>
        <div class="pm-modal-body">
          <input type="hidden" id="approveId">
          <input type="hidden" id="approveAction">
          <div class="studio-form-field"><label>意见</label><textarea id="approveComment" rows="3" placeholder="选填"></textarea></div>
        </div>
        <div class="pm-modal-foot">
          <button type="button" class="pm-btn" id="decisionCancel">取消</button>
          <span id="decisionError" role="alert" style="color:var(--color-danger)"></span>
          <button id="decisionSubmit" type="button" class="pm-btn pm-btn--primary">确定</button>
        </div>
      </div>
    </div>
    <meta name="csrf-token" content="{html.escape(get_csrf_token())}">
    <script src="/static/admin/approval.js?v=20261230-4"></script>
    '''
