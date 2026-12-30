# -*- coding: utf-8 -*-
"""管理中心：面板、用户管理、项目管理、操作日志、通知/审批/报表/系统设置"""

import html
import html as html_module
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from urllib.parse import quote
from flask import Blueprint, request, jsonify, render_template, render_template_string, session, abort, redirect
from services.authz import login_required, admin_required, admin_required_any, get_visible_modules, ADMIN_MODULES, ALL_MODULES_EXCEPT_USER_MANAGEMENT, is_super_admin_or_admin
from models.data import (
    projects_db, products_db, audit_log_db, project_tasks_db, project_versions_db,
    channels_db,  # 渠道配置：版本与下载中心使用
    get_channels_for_project, get_channel_by_id,
    save_users, save_projects, log_audit, save_project_tasks, save_project_versions,
    save_channels,
    get_project_apk_count, get_project_download_count, get_version_download_count, version_has_apk, version_is_recommended, can_view_project, can_edit_project,
    download_stats, changelog_db, save_changelog, extract_package_info, extract_project_name, iter_package_files,
    get_version_platform, get_platform_label,
    load_download_events, get_changelog_for_file,
    get_approved_approval, get_system_config,
    user_task_plans_db, get_task_plan, set_task_plan, save_user_task_plans,
    notifications_db, add_notification, get_notifications_for_user, save_notifications,
    approvals_db, approval_records_db, APPROVAL_TYPES, create_approval,
    get_pending_approvals_for_user, approve_or_reject, save_approvals, save_approval_records,
    system_config_db, get_system_config, set_system_config, save_system_config,
    report_templates_db, export_records_db, save_report_templates, save_export_records,
    load_jenkins_instances, resolve_project_id, normalize_public_url,
)
from config import Config, DATA_DIR
from routes.admin.api_users import register_routes as register_user_api_routes
from routes.admin.api_user_favorites import register_routes as register_user_favorites_api_routes
from routes.admin.api_users_transfer import register_routes as register_user_transfer_routes
from routes.admin.api_projects import register_routes as register_project_api_routes
from routes.admin.api_project_onboarding import register_routes as register_project_onboarding_api_routes
from routes.admin.api_platform_capabilities import register_routes as register_platform_capabilities_api_routes
from routes.admin.api_infra_nodes import register_routes as register_infra_nodes_api_routes
from routes.admin.api_server_release import register_routes as register_server_release_api_routes
from routes.admin.api_build_nodes import register_routes as register_build_nodes_api_routes
from routes.admin.pages_infra_nodes import register_routes as register_infra_nodes_page_routes
from routes.admin.pages_search import register_routes as register_search_page_routes
from routes.admin.pages_project_workspace import register_routes as register_project_workspace_page_routes
from routes.admin.pages_projects_list import register_routes as register_projects_list_page_routes
from routes.admin.api_projects_misc import register_routes as register_project_misc_api_routes
from routes.admin.api_approval import register_routes as register_approval_api_routes
from routes.admin.api_channels import register_routes as register_channel_api_routes
from routes.admin.api_notifications import register_routes as register_notification_api_routes
from routes.admin.api_settings import register_routes as register_settings_api_routes
from routes.admin.api_versions import register_routes as register_version_api_routes
from routes.admin.api_tasks import register_routes as register_task_api_routes
from routes.delivery.project_access import delivery_page_access
from routes.admin.api_reports import register_routes as register_report_api_routes
from routes.admin.api_media import register_routes as register_media_api_routes
from routes.admin.api_site_config import register_routes as register_site_config_api_routes
from routes.admin.api_audit import register_routes as register_audit_api_routes
from routes.baas.admin_api import register_baas_admin_routes
from routes.baas.qualify_api import register_baas_qualify_routes
from routes.baas.gm_api import register_baas_gm_routes
from routes.server_management.api import register_server_management_api_routes
from routes.server_management.pages import register_server_management_page_routes
from routes.baas.public_api import baas_public_bp
from routes.admin.views.dashboard import admin_panel_descriptions, render_admin_panel_dashboard
from services.release.topology_binding_service import list_topology_bindings, resolve_topology_binding

from routes.admin.project_constants import PROJECT_PHASES, PROJECT_ROLES

bp = Blueprint('admin_routes', __name__, url_prefix='')

from routes.admin.views.site_config import render_site_config_page
from routes.admin.views.site_visual_editor import (
    render_site_config_visual_editor,
    visual_editor_normalize_modules,
)
from routes.admin.views.audit_log import render_audit_log_page
from routes.admin.views.notifications import render_notifications_page
from routes.admin.views.approval import render_approval_page
from routes.admin.views.reports import render_reports_page
from routes.admin.views.rbac import render_rbac_page
from routes.admin.views.settings import DEFAULT_SYSTEM_KEYS, password_min_length, render_settings_page
from routes.admin.views.my_tasks import render_my_tasks_page
from routes.admin.views.project_tasks import (
    render_project_tasks_page,
    render_project_tasks_stats_page,
    role_to_first_assignee,
)
from routes.admin.views.common import clean_display_text as _clean_display_text, visible_project_choices as _visible_project_choices
# 模块 id -> (链接, 图标 class, 图标颜色 class)
MODULE_LINKS = {
    'user_management': ('/admin/users', 'fa-users', 'text-blue-500'),
    'projects': ('/admin/projects', 'fa-folder', 'text-green-500'),
    'community': ('/admin/community', 'fa-comments', 'text-pink-500'),
    'build': ('/admin/build', 'fa-cogs', 'text-orange-500'),
    'commercial_release': ('/admin/projects', 'fa-rocket', 'text-violet-500'),
    'dashboard': ('/admin/dashboard', 'fa-chart-pie', 'text-purple-500'),
    'versions': ('/admin/projects', 'fa-code-branch', 'text-teal-500'),
    'docs': ('/docs', 'fa-file-alt', 'text-cyan-500'),
    'jenkins': ('/admin/jenkins', 'fa-server', 'text-indigo-500'),
    'audit_log': ('/admin/audit-log', 'fa-history', 'text-gray-500'),
    'notifications': ('/admin/notifications', 'fa-bell', 'text-amber-500'),
    'approval': ('/admin/approval', 'fa-check-double', 'text-emerald-500'),
    'reports': ('/admin/reports', 'fa-file-alt', 'text-cyan-500'),
    'system_settings': ('/admin/settings', 'fa-cog', 'text-slate-500'),
}


def _get_csrf_token():
    try:
        from flask_wtf.csrf import generate_csrf

        return generate_csrf()
    except ImportError:
        return ''







def _studio_active_page():
    from services.ops.platform_nav import STUDIO_ROUTES

    path = request.path or ""
    if path in STUDIO_ROUTES:
        return STUDIO_ROUTES[path]
    if path.startswith("/admin/notifications"):
        return "message-center"
    if path.startswith("/admin/users"):
        return "users"
    if path.startswith("/admin/jenkins"):
        return "jenkins"
    if path.startswith("/admin/site-config"):
        return "site-config"
    if path == "/admin/projects":
        return "projects"
    if "/tasks" in path:
        return "project-tasks"
    if path == "/admin":
        return "home"
    return ""


def _admin_layout(content, title, back_href='/admin', extra_css: str = ""):
    from services.ops.helpers import _render_ops_page

    css = (
        '<link rel="stylesheet" href="/static/project_ui/studio-pages.css?v=20261110-sys2">'
        + (extra_css or "")
    )
    return _render_ops_page(
        f'<div class="studio-page">{content}</div>',
        title,
        active_page=_studio_active_page(),
        breadcrumb_module="管理",
        extra_css=css,
    )


# 页面主入口：admin 面板首页（项目优先导航）。数据来源：projects_db / 审批与通知聚合。
@bp.route('/admin')
@admin_required()
def admin_panel():
    visible = get_visible_modules()
    desc = admin_panel_descriptions()
    return render_admin_panel_dashboard(visible, desc, _current_username(), _admin_layout)

@bp.route('/admin/site-config')
@admin_required()
def admin_site_config_page():
    return _admin_layout(render_site_config_page(), '官网与外部模块配置')


@bp.route('/admin/site-config/editor/<portal_kind>')
@admin_required()
def admin_site_config_visual_editor(portal_kind):
    if portal_kind not in ('player', 'dev'):
        return _admin_layout(
            '<div class="rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-rose-700">未知官网类型</div>',
            '可视化官网编辑器',
        )
    return render_site_config_visual_editor(portal_kind, _get_csrf_token)


@bp.route('/admin/my-tasks')
@admin_required('projects')
def my_tasks_page():
    content = render_my_tasks_page(request, _current_username(), role_to_first_assignee)
    return _admin_layout(content, '我的任务', back_href='/admin')


@bp.route('/admin/projects/<project_id>/tasks')
@delivery_page_access
def project_tasks_page(project_id):
    # Keep ops-shell layout even if this blueprint wins route registration over delivery.pages.
    from routes.delivery.helpers import BREADCRUMB_BY_PAGE, _render_ops_page

    content, title, err = render_project_tasks_page(project_id, _current_username())
    if err:
        return title, err
    return _render_ops_page(
        content,
        title,
        active_page="project-tasks",
        project_id=project_id,
        env_key=str(request.args.get("env_key") or ""),
        breadcrumb_module=BREADCRUMB_BY_PAGE.get("project-tasks", "协作"),
        extra_css='<link rel="stylesheet" href="/static/project_ui/studio-pages.css?v=20261029-w3">',
    )


@bp.route('/admin/projects/<project_id>/tasks/stats')
@delivery_page_access
def project_tasks_stats_page(project_id):
    content, title, err = render_project_tasks_stats_page(project_id, _current_username())
    if err:
        return title, err
    proj = projects_db.get(project_id) or {}
    return _admin_layout(content, title, back_href='/admin/projects/%s/tasks' % project_id)


@bp.route('/admin/audit-log')
@admin_required('audit_log')
def admin_audit_log_page():
    from repositories.admin.audit_repo import list_entries
    from services.admin.audit_service import date_range
    dates = date_range(request.args)
    page = render_audit_log_page(request, list_entries(), dates)
    return _admin_layout(page, '操作日志'), 400 if dates[2] else 200


@bp.route('/admin/notifications')
@admin_required('notifications')
def admin_notifications_page():
    type_filter = request.args.get('type', '').strip()
    return _admin_layout(render_notifications_page(_current_username(), type_filter, request.args.get('page', 1, type=int)), '通知中心')


@bp.route('/admin/approval')
@admin_required('approval')
def admin_approval_page():
    from repositories.admin.approvals_repo import find_approval
    from repositories.admin.projects_repo import get_project

    selected_project_id = request.args.get("project_id", "").strip()
    if selected_project_id:
        if not get_project(selected_project_id):
            abort(404)
        if not can_view_project(selected_project_id, _current_username()):
            abort(403)
    aid = request.args.get("approval_id", "").strip()
    detail = find_approval(aid) if aid else None
    if aid and not detail:
        abort(404)
    if detail:
        if not (is_super_admin_or_admin() or detail.get("applicant") == _current_username()
                or _current_username() in (detail.get("approvers") or [])):
            abort(403)
        if selected_project_id and detail.get("project_id") != selected_project_id:
            abort(404)
    content = render_approval_page(_current_username(), selected_project_id, _get_csrf_token, detail, request.args)
    return _admin_layout(content, '审批管理')


@bp.route('/admin/reports')
@admin_required('reports')
def admin_reports_page():
    selected_project_id = request.args.get('project_id', '').strip()
    if request.args.get("section") == "exports":
        fragment = render_reports_page(_current_username(), selected_project_id, history_only=True)
        return fragment, 200, {"Cache-Control": "private, no-store"}
    return _admin_layout(render_reports_page(_current_username(), selected_project_id), '报表中心')


@bp.route('/admin/settings')
@admin_required('system_settings')
def admin_settings_page():
    return _admin_layout(render_settings_page(), '系统设置')

from routes.admin.views.users import render_users_page



@bp.route('/admin/members')
@admin_required('user_management')
def admin_members_legacy_redirect():
    return redirect('/admin/users')


@bp.route('/admin/users')
@admin_required('user_management')
def admin_users_page():
    page = render_users_page(_password_min_length())
    return _admin_layout(page, '用户管理')


@bp.route('/admin/rbac')
@admin_required('user_management')
def admin_rbac_page():
    return render_rbac_page(session.get('user') or 'admin', _get_csrf_token())


@bp.route('/admin/api-docs')
@admin_required()
def admin_api_docs_page():
    return _admin_layout(render_api_docs_page(), 'API 文档')



from routes.admin.views.api_docs import render_api_docs_page


def _current_username():
    return session.get("user") or ""


def _password_min_length():
    return password_min_length()



def _register_split_api_routes():
    register_media_api_routes(bp)
    register_site_config_api_routes(bp, visual_editor_normalize_modules)
    register_user_api_routes(bp, _password_min_length)
    register_user_favorites_api_routes(bp, _current_username)
    register_user_transfer_routes(bp, _password_min_length)
    register_project_misc_api_routes(
        bp,
        current_username_getter=_current_username,
        can_edit_lookup=lambda project_id: can_edit_project(project_id, _current_username()),
    )
    register_project_api_routes(
        bp,
        current_username_getter=_current_username,
        tenant_id_getter=lambda: session.get('tenant_id') or 'default',
    )
    register_project_onboarding_api_routes(
        bp,
        current_username_getter=_current_username,
        tenant_id_getter=lambda: session.get('tenant_id') or 'default',
        projects_db=projects_db,
        can_edit_lookup=lambda project_id: can_edit_project(project_id, _current_username()),
    )
    register_platform_capabilities_api_routes(bp)
    register_infra_nodes_api_routes(bp)
    register_server_release_api_routes(bp)
    register_build_nodes_api_routes(bp)
    register_infra_nodes_page_routes(bp)
    register_search_page_routes(bp, admin_layout=_admin_layout, current_username=_current_username)
    register_project_workspace_page_routes(bp, current_username=_current_username)
    register_projects_list_page_routes(bp)
    register_channel_api_routes(bp)
    register_notification_api_routes(bp, _current_username)
    register_audit_api_routes(bp)
    register_settings_api_routes(bp, DEFAULT_SYSTEM_KEYS, _current_username)
    register_version_api_routes(bp, _current_username)
    register_task_api_routes(bp, _current_username)
    register_approval_api_routes(bp, _current_username)
    register_report_api_routes(bp, _current_username)
    from server_frameworks.registry import is_baas_enabled, is_topology_enabled

    if is_baas_enabled():
        register_baas_admin_routes(bp)
        register_baas_qualify_routes(bp)
        register_baas_gm_routes(bp)
    if is_topology_enabled() or is_baas_enabled():
        register_server_management_api_routes(bp)
        register_server_management_page_routes(bp)

    @bp.route("/api/server-frameworks/modules", methods=["GET"])
    @admin_required("projects")
    def server_framework_modules_api():
        from server_frameworks.registry import enabled_modules, list_modules

        return jsonify({
            "ok": True,
            "data": {
                "enabled_flags": sorted(enabled_modules()),
                "modules": list_modules(),
            },
        })


_register_split_api_routes()
