# -*- coding: utf-8 -*-
"""Admin notifications page."""

from services.admin import notification_page_service


def render_notifications_page(username, type_filter, page=1):
    view_model = notification_page_service.build_notifications_view_model(username, type_filter, page)
    type_opts = view_model["type_options"]
    rows_html = view_model["rows_html"]
    content = f"""
    <header class="pm-page-head">
        <div class="pm-page-head-copy"><div>
            <h1>消息</h1>
            <p>任务分配、审批结果、构建完成等提醒。</p>
        </div></div>
        <div class="pm-page-head-actions">
            <button type="button" class="pm-btn" onclick="readNotice(this)">全部标为已读</button>
        </div>
    </header>
    <form class="pm-filter-bar" method="get" action="/admin/notifications">
        <label class="pm-filter-item"><span class="pm-filter-label">类型</span>
        <select name="type" onchange="this.form.submit()">{type_opts}</select></label>
    </form>
    <div class="pm-table-panel overflow-x-auto">
        <table class="pm-table"><thead><tr>
            <th>时间</th><th>类型</th><th>标题</th><th>操作</th>
        </tr></thead><tbody>{rows_html}</tbody></table>
    </div>
    {view_model["pager"]}
    <div id="noticeError" class="text-red-600" role="alert"></div>
    <script>
    async function readNotice(button) {{
        const message = document.getElementById("noticeError");
        button.disabled = true;
        message.textContent = "";
        try {{
            const id = button.dataset.notice;
            const path = id ? encodeURIComponent(id) + "/read" : "read-all";
            const res = await fetch("/admin/notifications/" + path, {{method: "POST"}});
            if (!res.ok || !(await res.json()).success) throw new Error();
            location.reload();
        }} catch {{
            message.textContent = "标记失败，请重试";
            button.disabled = false;
        }}
    }}
    </script>"""
    return content
