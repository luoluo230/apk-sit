# -*- coding: utf-8 -*-
"""Admin workbench: inbox tabs + shortcuts + recent projects."""

from urllib.parse import quote, urlencode
from datetime import date

from flask import render_template, session
from services.release.env_registry import list_project_env_keys
from services.ui_assets import PLATFORM_ASSET_VERSION

from data.packages import get_platform_label
from data.projects import can_view_project, projects_db
from repositories.admin.tasks_repo import all_tasks
from data.approvals import get_pending_approvals_for_user
from data.notifications import get_notifications_for_user
from data.versions import (
    get_version_platform,
    project_versions_db,
    version_has_apk,
)
from services.admin import user_favorites_service
from services.ops.topology_registry import _resolve_ops_env_key

_PREVIEW = 5
_MAX_ROWS = 20


def admin_panel_descriptions():
    return {
        'user_management': '管理后台账号、角色、权限范围和登录安全策略。',
        'projects': '维护项目、分工、任务、版本与阶段信息。',
        'community': '按项目管理新闻、福利、官方帖子与玩家治理。',
        'build': '处理构建任务、分发链路和发布前准备。',
        'commercial_release': '商业级热更一站式工作台：计划、构建、上传、激活与回滚。',
        'dashboard': '查看数据看板、下载趋势和项目关键指标。',
        'versions': '维护版本记录、推荐包和平台分发入口。',
        'docs': '统一沉淀项目文档、规范和交付材料。',
        'jenkins': '管理 Jenkins 实例、任务和可用性状态。',
        'audit_log': '追踪关键操作、审批变更和系统审计记录。',
        'notifications': '查看站内通知、提醒和处理结果。',
        'approval': '统一提交、审核和回溯发布类审批记录。',
        'reports': '生成报表模板、导出记录与分析结果。',
        'system_settings': '配置系统开关、Webhook 和安全参数。',
    }


_APPROVAL_TYPE_ZH = {
    'news_publish': '新闻发布',
    'forum_post_publish': '官方帖子发布',
    'welfare_publish': '福利发布',
    'release_publish': '发版审批',
    'ops_action': '运维动作',
    'change_request': '变更申请',
}


def _approval_type_label(value):
    key = str(value or '').strip()
    if not key:
        return '审批'
    return _APPROVAL_TYPE_ZH.get(key, key.replace('_', ' '))


def _todo_row(title, meta, href, tag="", tag_tone="muted"):
    return dict(title=title, meta=meta, href=href, tag=tag, tone=tag_tone)


def _project_url(pid, page, env):
    keys = list_project_env_keys(pid)
    target = env if env in keys or not keys else keys[0]
    return f"/admin/projects/{quote(pid, safe='')}/{page}?" + urlencode({"env_key": target})


def _grouped_approval_rows(pending):
    """按类型聚合，避免审批票据墙。"""
    buckets = {}
    order = []
    for item in pending or []:
        label = _approval_type_label(item.get('type'))
        if label not in buckets:
            buckets[label] = []
            order.append(label)
        buckets[label].append(item)
    rows = []
    for label in order[:_MAX_ROWS]:
        items = buckets[label]
        latest = items[0]
        when = str(latest.get('created_at') or '')[:16].replace('T', ' ')
        meta = f'{len(items)} 条待审' + (f' · 最近 {when}' if when else '')
        rows.append(
            _todo_row(label, meta, '/admin/approval', tag=str(len(items)), tag_tone='warning')
        )
    return rows


def _grouped_risk_rows(missing, env_key):
    """按项目聚合缺包风险。"""
    buckets = {}
    order = []
    for item in missing or []:
        pid = str(item.get('project_id') or '')
        if not pid:
            continue
        if pid not in buckets:
            buckets[pid] = []
            order.append(pid)
        buckets[pid].append(item)
    rows = []
    for pid in order[:_MAX_ROWS]:
        items = buckets[pid]
        name = items[0].get('project_name') or pid
        platforms = sorted({str(x.get('platform_label') or '') for x in items if x.get('platform_label')})
        plat_txt = '、'.join(platforms[:3]) if platforms else ''
        meta = f'{len(items)} 个版本缺包' + (f' · {plat_txt}' if plat_txt else '')
        href = _project_url(pid, "versions", items[0].get("env_key") or env_key)
        rows.append(_todo_row(name, meta, href, tag='缺包', tag_tone='danger'))
    return rows


def _collect_work_items(username, visible_project_ids):
    pending_approvals = get_pending_approvals_for_user(username) or []
    user_notifications = get_notifications_for_user(username, limit=None) or []
    unread_notifications = [n for n in user_notifications if not n.get('read_at')]
    my_tasks = []
    project_tasks_db = all_tasks()
    missing_package_versions = []
    for project_id in visible_project_ids:
        project_name = (projects_db.get(project_id) or {}).get('name') or project_id
        versions = project_versions_db.get(project_id) or []
        for version in versions:
            if get_version_platform(version) == 'android' and not version_has_apk(project_id, version):
                missing_package_versions.append({
                    'project_id': project_id,
                    'env_key': version.get('env_key'),
                    'project_name': project_name,
                    'version_name': version.get('version_name') or version.get('version_code') or '未命名版本',
                    'platform_label': get_platform_label(get_version_platform(version)),
                })
        for task in (project_tasks_db.get(project_id) or []):
            if task.get('current_assignee') != username:
                continue
            if task.get('status') in ('done', 'abandoned'):
                continue
            end_time = (task.get('end_time') or '')[:10]
            overdue = False
            if end_time:
                try:
                    overdue = date.fromisoformat(end_time) < date.today()
                except ValueError:
                    overdue = False
            my_tasks.append(dict(task, project_id=project_id, project_name=project_name, overdue=overdue))
    my_tasks.sort(key=lambda t: (0 if t.get('overdue') else 1, t.get('end_time') or '9999'))
    return pending_approvals, my_tasks, unread_notifications, missing_package_versions


def _recent_projects(username, visible_project_ids, env_key):
    fav = user_favorites_service.get_user_favorites(username) or {}
    favorite_ids = [pid for pid in (fav.get('project_favorites') or []) if pid in visible_project_ids]
    last_id = str(session.get('ops_last_project') or '').strip()
    ordered = []
    for pid in favorite_ids + ([last_id] if last_id else []) + list(visible_project_ids):
        if pid in visible_project_ids and pid not in ordered:
            ordered.append(pid)
        if len(ordered) >= 4:
            break
    cards = []
    for pid in ordered:
        proj = projects_db.get(pid) or {}
        name = proj.get('name') or pid
        cards.append(dict(name=name, pid=pid, href=_project_url(pid, "overview", env_key)))
    return cards


def render_admin_panel_dashboard(visible, desc, username, admin_layout):
    del desc
    env_key = _resolve_ops_env_key('')
    modules = {row[0] for row in visible}
    visible_project_ids = [pid for pid in projects_db if can_view_project(pid, username)] if "projects" in modules else []
    pending, my_tasks, unread, missing = _collect_work_items(username, visible_project_ids)
    last_project = str(session.get('ops_last_project') or '').strip()
    if last_project not in visible_project_ids:
        last_project = visible_project_ids[0] if visible_project_ids else ''
    release_href = _project_url(last_project, "release-hub", env_key) if last_project else "/admin/projects"
    tabs = [
        {
            'id': 'approvals',
            'label': '待审批',
            'total': len(pending),
            'href': '/admin/approval',
            'more': '打开审批',
            'rows': _grouped_approval_rows(pending),
        },
        {
            'id': 'tasks',
            'label': '我的任务',
            'total': len(my_tasks),
            'href': '/admin/my-tasks',
            'more': '打开任务',
            'rows': [
                _todo_row(
                    item.get('title') or '未命名任务',
                    f'{item.get("project_name") or item.get("project_id") or ""} · {(item.get("end_time") or "")}',
                    f'/admin/projects/{quote(str(item.get("project_id") or ""), safe="")}/tasks?task_id={quote(str(item.get("id") or ""), safe="")}',
                    tag='逾期' if item.get('overdue') else '进行中',
                    tag_tone='danger' if item.get('overdue') else 'official',
                )
                for item in my_tasks[:_MAX_ROWS]
            ],
        },
        {
            'id': 'notices',
            'label': '未读通知',
            'total': len(unread),
            'href': '/admin/notifications',
            'more': '打开消息',
            'rows': [
                _todo_row(
                    str(item.get('title') or '未命名通知'),
                    str(item.get('created_at') or '')[:16].replace('T', ' '),
                    '/admin/notifications',
                    tag='未读',
                    tag_tone='official',
                )
                for item in unread[:_MAX_ROWS]
            ],
        },
        {
            'id': 'risks',
            'label': '发版风险',
            'total': len(missing),
            'href': '/admin/projects',
            'more': '打开项目',
            'rows': _grouped_risk_rows(missing, env_key),
        },
    ]
    access = {"approvals": "approval", "tasks": "projects", "notices": "notifications", "risks": "projects"}
    tabs = [tab for tab in tabs if access[tab["id"]] in modules]
    default = next((tab for tab in tabs if tab["total"]), tabs[0] if tabs else {})
    shortcuts = [
        ("projects", "项目列表", "project_list", "/admin/projects"),
        ("projects", "我的任务", "task", "/admin/my-tasks"),
        ("approval", "审批中心", "approval_center", "/admin/approval"),
        ("notifications", "消息中心", "message_center", "/admin/notifications"),
        ("jenkins", "打包机", "agent_server", "/admin/jenkins"),
        ("projects", "发版" if last_project else "先选择项目", "release", release_href),
    ]
    content = render_template(
        "studio_workbench.html", tabs=tabs, default=default.get("id"), preview=_PREVIEW,
        recent=_recent_projects(username, visible_project_ids, env_key), projects="projects" in modules,
        shortcuts=[x[1:] for x in shortcuts if x[0] in modules], asset=PLATFORM_ASSET_VERSION,
    )
    css = f'<link rel="stylesheet" href="/static/project_ui/workbench.css?v={PLATFORM_ASSET_VERSION}">'
    return admin_layout(content, "工作台", extra_css=css)
