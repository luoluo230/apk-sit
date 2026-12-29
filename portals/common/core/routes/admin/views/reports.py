# -*- coding: utf-8 -*-
"""Admin reports page."""

import html

from urllib.parse import urlencode

from repositories.admin import reports_repo
from routes.admin.views.common import clean_display_text
from routes.admin.views.list_pager import list_page
from services.admin.report_scope import ReportScope
from services.authz import can_access_module
from services.admin.report_service import template_scope


def render_reports_page(username, selected_project_id):
    scope = ReportScope(username, selected_project_id)

    def project_label(pid):
        return clean_display_text((scope.projects.get(pid) or {}).get("name"), pid or "全部项目")

    project_choices = sorted(({"id": pid, "name": project_label(pid)} for pid in scope.visible),
                             key=lambda item: (item["name"], item["id"]))
    visible_ids = scope.visible | {""}
    template_projects = {}
    templates = []
    for row in reports_repo.list_templates():
        if not isinstance(row, dict):
            continue
        pid = template_scope(row, scope.projects)
        if pid not in visible_ids:
            continue
        template_projects[row["id"]] = pid
        if not selected_project_id or pid == selected_project_id:
            templates.append(row)
    templates.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    templates, template_nav = list_page(templates, "templates_page")

    recs = []
    for record in reversed(reports_repo.list_exports()):
        if not isinstance(record, dict) or record.get("user") != username:
            continue
        pid = template_projects.get(record.get("template_id"))
        recorded = template_scope({"project_id": record.get("project_id"), "config": record.get("params")}, scope.projects)
        if pid is None or recorded is None or (recorded and recorded != pid):
            continue
        if not selected_project_id or selected_project_id == pid:
            recs.append(dict(record, project_id=pid))
    recs, export_nav = list_page(recs, "exports_page")
    analytics = ""
    if can_access_module("dashboard"):
        query = "?" + urlencode({"project": selected_project_id}) if selected_project_id else ""
        analytics = f'<a class="pm-btn" href="/dashboard/export{query}">数据分析导出</a>'

    project_filter_opts = ''.join(
        f'<option value="{html.escape(item["id"])}"'
        + (' selected' if selected_project_id == item['id'] else '')
        + f'>{html.escape(item["name"])}</option>'
        for item in ([{'id': '', 'name': '全部项目'}] + project_choices)
    )
    project_create_opts = project_filter_opts

    trows = ''.join(
        '<tr>'
        f'<td>{html.escape(t.get("name") or "")}</td>'
        f'<td>{html.escape(project_label(template_projects[t["id"]]))}</td>'
        f'<td>{html.escape((t.get("created_at") or "")[:19])}</td>'
        f'<td><a class="pm-btn pm-btn--compact" href="/admin/reports/run/{t.get("id")}">一键生成</a></td>'
        '</tr>'
        for t in templates
    ) if templates else (
        '<tr><td colspan="4"><div class="pm-placeholder-page">'
        '<h2>暂无模板</h2><p>先创建报表模板，再一键生成 CSV。</p></div></td></tr>'
    )
    rrows = ''.join(
        '<tr>'
        f'<td>{(r.get("exported_at") or "")[:19]}</td>'
        f'<td>{html.escape(r.get("template_name") or "")}</td>'
        f'<td>{html.escape(project_label(r["project_id"]))}</td>'
        f'<td>{html.escape(str(r.get("format") or "csv"))}</td>'
        '</tr>'
        for r in recs
    ) if recs else (
        '<tr><td colspan="4"><div class="pm-placeholder-page">'
        '<h2>暂无导出记录</h2><p>生成模板后会出现在这里。</p></div></td></tr>'
    )

    return f'''
    <header class="pm-page-head">
      <div class="pm-page-head-copy"><div>
        <h1>报表中心</h1>
        <p>创建报表模板并一键生成 CSV，也可跳转数据分析导出。</p>
      </div></div>
      <div class="pm-page-head-actions">
        {analytics}
      </div>
    </header>
    <form class="pm-filter-bar" method="get">
      <select name="project_id">{project_filter_opts}</select>
      <button type="submit" class="pm-btn pm-btn--primary">筛选</button>
      <a class="pm-btn" href="/admin/reports">重置</a>
    </form>
    <section class="studio-section" id="templates_page">
      <div class="studio-section-head"><h2>报表模板</h2></div>
      <div class="studio-config-panel">
        <form id="reportTemplateForm" class="studio-form-grid">
          <div class="studio-form-field"><label>所属项目</label><select id="tplProjectId">{project_create_opts}</select></div>
          <div class="studio-form-field"><label>模板名称</label><input type="text" id="tplName" placeholder="如：周报汇总" required></div>
          <div class="studio-form-field"><label>说明</label><input type="text" id="tplDesc" placeholder="选填"></div>
          <div class="studio-form-field"><label>&nbsp;</label><button type="submit" class="pm-btn pm-btn--primary">创建模板</button></div>
        </form>
        <div id="reportFeedback" role="alert" style="color:#a8071a;overflow-wrap:anywhere"></div>
      </div>
      <div class="pm-table-panel overflow-x-auto">
        <table class="pm-table">
          <thead><tr><th>名称</th><th>项目</th><th>创建时间</th><th>操作</th></tr></thead>
          <tbody>{trows}</tbody>
        </table>
      </div>
      {template_nav}
    </section>
    <section class="studio-section" id="exports_page">
      <div class="studio-section-head"><h2>导出记录</h2></div>
      <div class="pm-table-panel overflow-x-auto">
        <table class="pm-table">
          <thead><tr><th>导出时间</th><th>模板</th><th>项目</th><th>格式</th></tr></thead>
          <tbody>{rrows}</tbody>
        </table>
      </div>
      {export_nav}
    </section>
    <script src="/static/admin/report_templates.js?v=20261229-1"></script>
    '''
