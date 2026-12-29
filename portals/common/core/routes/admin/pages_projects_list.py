# -*- coding: utf-8 -*-
"""Project list + onboarding wizard page routes (split from admin_routes)."""

from __future__ import annotations

from flask import jsonify, render_template, session
from services.authz import admin_required, has_scope
from services.admin.project_list_service import project_cards, wizard_catalog
from services.ops.helpers import _render_ops_page
from routes.admin.views.projects import projects_page_context

from services.ui_assets import PLATFORM_ASSET_VERSION as PROJECT_LIST_ASSET_VER


def register_routes(bp):
    @bp.route("/api/admin/projects/cards")
    @admin_required("projects")
    def admin_project_cards():
        return jsonify(project_cards(session["user"]))

    @bp.route("/admin/projects/new/wizard")
    @admin_required("projects")
    def admin_project_onboarding_wizard_page():
        content = render_template("project_onboarding_wizard.html", catalog=wizard_catalog(has_scope("build.trigger")))
        js = "".join(
            f'<script src="/static/{name}.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            for name in ["project_onboarding_submit", "project_onboarding"]
        )
        return _render_ops_page(
            content,
            "新建项目",
            active_page="projects",
            breadcrumb_module="项目列表",
            extra_css=f'<link rel="stylesheet" href="/static/project_onboarding.css?v={PROJECT_LIST_ASSET_VER}">',
            extra_js=js,
        )

    @bp.route("/admin/projects")
    @admin_required("projects")
    def admin_projects_page():
        content = render_template("project_list.html", **projects_page_context())
        css = (
            f'<link rel="stylesheet" href="/static/project_list.css?v={PROJECT_LIST_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_list_dialogs.css?v={PROJECT_LIST_ASSET_VER}">'
        )
        js = (
            f'<script src="/static/user_favorites_sync.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_csv.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_capacity.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_channels.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_participants.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_cards.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_view.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_forms.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list_edit.js?v={PROJECT_LIST_ASSET_VER}"></script>'
            f'<script src="/static/project_list.js?v={PROJECT_LIST_ASSET_VER}"></script>'
        )
        return _render_ops_page(
            content,
            "项目列表",
            active_page="projects",
            breadcrumb_module="工作台",
            extra_css=css,
            extra_js=js,
        )
