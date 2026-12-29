# -*- coding: utf-8 -*-
"""Admin reports page."""

import html

from urllib.parse import quote, urlencode

from repositories.admin import reports_repo
from routes.admin.views.common import clean_display_text
from routes.admin.views.list_pager import list_page
from services.admin.report_scope import ReportScope
from services.authz import can_access_module
from services.ui_assets import platform_icon_src
from services.admin.report_service import template_scope


def render_reports_page(username, selected_project_id, *, history_only=False):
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
    templates, template_nav = list_page(templates, "templates_page", label="报表模板", omit_single_page=True)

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
    recs, export_nav = list_page(recs, "exports_page", label="导出记录")
    analytics = export_link = ""
    if can_access_module("dashboard"):
        query = "?" + urlencode({"project": selected_project_id}) if selected_project_id else ""
        export_link = f'<a class="record-btn" href="/dashboard/export{query}">数据分析导出</a>'
        analytics = f'<a class="record-btn" href="/dashboard{query}">数据分析看板</a>'

    project_filter_opts = ''.join(
        f'<option value="{html.escape(item["id"])}"'
        + (' selected' if selected_project_id == item['id'] else '')
        + f'>{html.escape(item["name"])}</option>'
        for item in ([{'id': '', 'name': '全部项目'}] + project_choices)
    )
    project_create_opts = project_filter_opts

    trows = ''.join(
        '<tr>'
        f'<td><strong>{html.escape(t.get("name") or "")}</strong>'
        f'<small>{html.escape(t.get("description") or "")}</small></td>'
        f'<td>{html.escape(project_label(template_projects[t["id"]]))}</td>'
        f'<td>{html.escape((t.get("created_at") or "")[:16].replace("T", " "))}</td>'
        f'<td><a class="report-run" href="/admin/reports/run/{quote(str(t["id"]), safe="")}">一键生成</a></td>'
        '</tr>'
        for t in templates
    ) if templates else (
        '<tr><td colspan="4"><div class="report-empty">'
        '<h2>暂无模板</h2><p>先创建报表模板，再一键生成 CSV。</p></div></td></tr>'
    )
    rrows = ''.join(
        '<tr>'
        f'<td>{html.escape((r.get("exported_at") or "")[:16].replace("T", " "))}</td>'
        f'<td>{html.escape(r.get("template_name") or "")}</td>'
        f'<td>{html.escape(project_label(r["project_id"]))}</td>'
        f'<td>{html.escape(str(r.get("format") or "csv"))}</td>'
        '</tr>'
        for r in recs
    ) if recs else (
        '<tr><td colspan="4"><div class="report-empty">'
        '<h2>暂无导出记录</h2><p>生成模板后会出现在这里。</p></div></td></tr>'
    )

    history = f'''
      <section class="record-card" id="exports_page">
        <div class="report-history"><h2>导出记录</h2>{export_link}</div>
        <div class="record-scroll"><table aria-label="导出记录">
          <thead><tr><th>导出时间</th><th>模板</th><th>项目</th><th>格式</th></tr></thead>
          <tbody>{rrows}</tbody>
        </table></div>
        {export_nav}
      </section>
    '''
    if not recs and templates:
        history = '<section id="exports_page" hidden></section>'
    if history_only:
        return history
    return f'''
    <link rel="stylesheet" href="/static/admin/records.css?v=20261230-3">
    <link rel="stylesheet" href="/static/admin/insights.css?v=20261230-report4">
    <section class="record-page report-page" style="--report-arrow:url('{platform_icon_src("global_chevron_down", "field")}')">
      <div class="record-heading"><h1>报表中心</h1>{analytics}</div>
      <form class="record-filter" method="get">
        <select aria-label="筛选项目" name="project_id">{project_filter_opts}</select>
        <button class="record-btn primary">筛选</button>
        <a class="record-btn" href="/admin/reports">重置</a>
      </form>
      <section id="templates_page">
        <form id="reportTemplateForm" class="record-filter">
          <h2>报表模板</h2>
          <select aria-label="所属项目" id="tplProjectId">{project_create_opts}</select>
          <input type="text" aria-label="模板名称" id="tplName" placeholder="模板名称" required>
          <input type="text" aria-label="说明" id="tplDesc" placeholder="说明">
          <button type="submit" class="record-btn primary">创建模板</button>
          <div id="reportFeedback" role="alert"></div>
        </form>
        <div class="record-card">
          <div class="report-result" hidden>
            <span id="reportResult" role="status"></span>
            <button type="button" class="record-btn" id="retryHistory" hidden>刷新导出记录</button>
          </div>
          <div class="record-scroll"><table aria-label="报表模板">
            <thead><tr><th>名称</th><th>项目</th><th>创建时间</th><th>操作</th></tr></thead>
            <tbody>{trows}</tbody>
          </table></div>
          {template_nav}
        </div>
      </section>
      {history}
    </section>
    <script src="/static/admin/report_templates.js?v=20261230-2"></script>
    '''
