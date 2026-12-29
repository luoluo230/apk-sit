# -*- coding: utf-8 -*-
"""Admin notifications page."""

from services.admin import notification_page_service
from .record_pages import pager


def render_notifications_page(username, type_filter, page=1):
    view_model = notification_page_service.build_notifications_view_model(username, type_filter, page)
    type_opts = view_model["type_options"]
    rows_html = view_model["rows_html"]
    navigation = pager("/admin/notifications", "消息", {"type": type_filter}, "page",
                       view_model["page"] - 1, view_model["total"], view_model["size"], base=1) if view_model["total"] else ""
    disabled = "" if view_model["unread"] else "disabled"
    return f"""
    <link rel="stylesheet" href="/static/admin/records.css?v=20261230-4">
    <section class="record-page notice-page">
      <div class="record-heading">
        <h1>消息中心</h1>
        <button type="button" class="record-btn" id="markAllNotices" title="标记当前账号所有类型的消息" {disabled}>全部标为已读</button>
      </div>
      <form class="record-filter" method="get" action="/admin/notifications">
        <label for="noticeType">类型</label>
        <select name="type" id="noticeType" onchange="this.form.submit()">{type_opts}</select>
      </form>
      <div id="noticeError" role="alert"></div>
      <div class="record-card">
        <div class="record-scroll">
          <table aria-label="消息中心"><thead><tr>
            <th>时间</th><th>类型</th><th>标题</th><th>操作</th>
          </tr></thead><tbody>{rows_html}</tbody></table>
        </div>
        {navigation}
      </div>
    </section>
    <script src="/static/admin/notifications.js?v=20261230-1"></script>"""
