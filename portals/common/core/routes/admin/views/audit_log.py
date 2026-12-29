# -*- coding: utf-8 -*-
"""Admin audit log page."""

import html
from .record_pages import href, page_for, pager, size_for

from services.admin import audit_service

AUDIT_SENSITIVE_ACTIONS = {"delete_user", "delete_project", "task_delete", "task_batch_delete", "channel_delete", "delete_version", "delete_jenkins"}


def render_audit_log_page(request, audit_log_db):
    user_filter = (request.args.get('user') or '').strip()
    action_filter = (request.args.get('action') or '').strip()
    date_from = (request.args.get('date_from') or '').strip()[:10]
    date_to = (request.args.get('date_to') or '').strip()[:10]
    keyword = (request.args.get('keyword') or '').strip()
    page_size = size_for(request.args.get("page_size"))
    entries = audit_service.filter_entries(list(reversed(audit_log_db)), user_filter, action_filter,
                                           date_from, date_to, keyword)
    total = len(entries)
    page = page_for(request.args.get("page"), total, page_size)
    entries = entries[page * page_size:(page + 1) * page_size]
    actions_set = sorted({e.get('action') or '' for e in audit_log_db} | {action_filter})
    action_opts = ''.join(
        f'<option value="{html.escape(a)}"' + (' selected' if a == action_filter else '') + f'>{html.escape(audit_service.action_label(a))}</option>'
        for a in actions_set if a
    )
    users_set = sorted({(e.get('user') or '').strip() for e in audit_log_db} | {user_filter})
    user_opts = ''.join(
        f'<option value="{html.escape(u)}"' + (' selected' if u == user_filter else '') + f'>{html.escape(u)}</option>'
        for u in users_set if u
    )
    rows = []
    for e in entries:
        action = e.get('action', '-')
        badge = "red" if action in AUDIT_SENSITIVE_ACTIONS else "blue"
        timestamp = html.escape((e.get("timestamp") or "—").replace("T", " ")[:19])
        details = html.escape(str(e.get("details") or "暂无"))
        rows.append(
            f'<tr><td title="{timestamp}">{timestamp[:16]}</td>'
            f'<td>{html.escape(e.get("user") or "—")}</td>'
            f'<td><span class="record-tag {badge}" title="{html.escape(action or "")}">'
            f'{html.escape(audit_service.action_label(action))}</span></td>'
            f'<td class="audit-details">{details}</td>'
            f'<td>{html.escape(e.get("ip") or "暂无")}</td></tr>'
        )
    rows_html = "".join(rows) or '<tr><td colspan="5" class="record-empty">暂无操作记录，请调整筛选条件。</td></tr>'
    params = dict(user=user_filter, action=action_filter, date_from=date_from, date_to=date_to, keyword=keyword)
    export_url = href("/admin/audit-log/export", params)
    pagination = pager("/admin/audit-log", "操作日志", {**params, "page_size": page_size},
                       "page", page, total, page_size)
    return f"""
    <link rel="stylesheet" href="/static/admin/records.css?v=20261230-2">
    <section class="record-page audit-page">
      <div class="record-heading"><h1>操作日志</h1>
        <a class="record-btn export" href="{export_url}">导出 CSV</a>
      </div>
      <form method="get" action="/admin/audit-log" class="record-filter">
        <input type="search" name="keyword" aria-label="搜索用户、操作、详情和 IP" value="{html.escape(keyword)}" placeholder="搜索用户、操作">
        <select name="user" aria-label="用户"><option value="">全部用户</option>{user_opts}</select>
        <select name="action" aria-label="操作"><option value="">全部操作</option>{action_opts}</select>
        <div class="audit-dates">
          <input type="date" name="date_from" aria-label="开始日期" value="{html.escape(date_from)}">至
          <input type="date" name="date_to" aria-label="结束日期" value="{html.escape(date_to)}">
        </div>
        <input type="hidden" name="page_size" value="{page_size}">
        <button type="submit" class="record-btn primary">筛选</button>
        <a class="record-btn" href="/admin/audit-log">重置</a>
      </form>
      <div class="record-card">
        <div class="record-scroll">
          <table aria-label="操作日志">
            <thead><tr><th>时间</th><th>用户</th><th>操作</th><th>详情</th><th>IP</th></tr></thead>
            <tbody>{rows_html}</tbody>
          </table>
        </div>
        {pagination}
      </div>
    </section>
    """
