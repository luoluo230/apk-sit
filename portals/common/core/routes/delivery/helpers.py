# -*- coding: utf-8 -*-
"""Delivery route helpers shared by page and API modules."""

from __future__ import annotations

from flask import render_template, request, session

from models.data import projects_db
from services.ops.helpers import _render_ops_page

from routes.delivery.page_assets import DELIVERY_ASSET_VER, delivery_js_bundle, delivery_page_assets

BREADCRUMB_BY_PAGE = {
    "project-home": "总览",
    "environment-overview": "总览",
    "environment-runtime": "总览",
    "environment-config": "项目设置",
    "project-channels": "项目设置",
    "release-hub": "交付发版",
    "versions": "交付发版",
    "release-console": "交付发版",
    "release-orders": "交付发版",
    "builds": "交付发版",
    "download-center": "交付管理",
    "test-devices": "交付管理",
    "topology": "运行管理",
    "topology-bindings": "运行管理",
    "agent-control": "运行管理",
    "actions": "运行管理",
    "diagnostics": "运行管理",
    "approval-center": "治理与审计",
    "change-governance": "治理与审计",
    "audit-log": "治理与审计",
    "project-tasks": "协作",
    "project-docs": "协作",
    "project-settings": "项目设置",
    "casual-services": "BaaS 配置",
    "baas-gm": "GM 运维",
}


def normalize_channel_route_id(project_id: str, channel_id: str) -> str:
    from services.release.scope_ids import resolve_channel_id

    raw = str(channel_id or "").strip()
    return resolve_channel_id(project_id, raw) or raw


def actor() -> str:
    return str(session.get("user") or session.get("username") or "admin")


def filters() -> dict:
    return {
        key: str(request.args.get(key) or "").strip()
        for key in ("env_key", "channel_id", "platform", "version_name", "version_code", "status")
    }


def render_delivery_page(template_name: str, title: str, project_id: str, active_page: str, breadcrumb_module: str = "", **context):
    if project_id not in projects_db:
        return "项目不存在", 404
    explicit_env = str(context.pop("page_env_key", "") or request.args.get("env_key") or "").strip()
    if explicit_env:
        env_key = explicit_env
    else:
        from services.ops.topology_registry import _resolve_ops_env_key

        env_key = _resolve_ops_env_key("")
    content = render_template(
        template_name,
        project_id=project_id,
        project=projects_db.get(project_id) or {},
        env_key=env_key,
        active_page=active_page,
        context_filters=filters(),
        **context,
    )
    css, js = delivery_page_assets(template_name)
    return _render_ops_page(
        content,
        title,
        active_page=active_page,
        project_id=project_id,
        env_key=env_key,
        breadcrumb_module=breadcrumb_module or BREADCRUMB_BY_PAGE.get(active_page, "项目工作区"),
        extra_css=css,
        extra_js=js,
    )
