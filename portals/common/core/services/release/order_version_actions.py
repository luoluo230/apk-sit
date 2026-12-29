from __future__ import annotations
from typing import Any, Dict, List
from services.release.env_registry import normalize_release_env_key
from services.release.scope_ids import resolve_channel_id
from services.release.order_helpers import _find_version


def resolve_delivery_actions(project_id: str, version_id: str) -> Dict[str, Any]:
    """BFF: primary/secondary actions for a VersionCode (versions hub + env matrix)."""
    from urllib.parse import urlencode
    from services.build.platform_capability import can_build, resolve_platform_capability
    from services.release.release_policy_service import (
        FORM_DEPTH_FULL,
        FORM_DEPTH_MINIMAL,
        assess_delivery_readiness,
        build_config_href,
        get_env_release_policy,
    )

    version = _find_version(project_id, version_id)
    if not version:
        raise ValueError("VersionCode 不存在")
    env_key = normalize_release_env_key(
        version.get("env_key") or version.get("stage") or "development",
        project_id=project_id,
    )
    ch_raw = str(version.get("channel_id") or version.get("channel") or "").strip()
    channel_id = resolve_channel_id(project_id, ch_raw) or ch_raw
    platform = str(version.get("platform") or "android").strip().lower()
    version_name = str(version.get("version_name") or "")
    version_code = str(version.get("version_code") or "")

    policy = get_env_release_policy(project_id, env_key)
    form_depth = str(policy.get("form_depth") or "")
    readiness = assess_delivery_readiness(project_id, version, env_key, channel_id, platform)
    pipeline_ready = bool(readiness.get("pipeline_ready"))
    artifact_ready = str(version.get("apk_status") or "") == "found"

    from services.release import order_crud

    order = order_crud.find_release_order_for_version(project_id, version_id) or order_crud.find_draft_release_order(project_id, version_id)
    order_status = str(order.get("status") or "") if order else ""
    order_id = str(order.get("release_order_id") or "") if order else ""

    scope_params = {
        "env_key": env_key,
        "channel_id": channel_id,
        "platform": platform,
        "version_id": version_id,
        "version_name": version_name,
        "version_code": version_code,
    }
    if order_id:
        scope_params["release_order_id"] = order_id
    scope_qs = urlencode({k: v for k, v in scope_params.items() if v})

    pipeline_config_href = build_config_href(project_id, version)
    build_history_href = (
        f"/admin/projects/{project_id}/build-history?"
        f"{urlencode({'env_key': env_key, 'channel_id': channel_id, 'platform': platform, 'version_id': version_id, 'scoped': '1'})}"
    )
    detail_href = f"/admin/projects/{project_id}/release-orders/{order_id}?{scope_qs}" if order_id else ""
    edit_href = (
        f"/admin/projects/{project_id}/release-orders/{order_id}/edit?{scope_qs}"
        if order_id
        else f"/admin/projects/{project_id}/release-orders/start?{urlencode({**scope_params, 'intent': 'release'})}"
    )
    versions_href = f"/admin/projects/{project_id}/versions?{urlencode({'env_key': env_key, 'channel_id': channel_id, 'platform': platform})}"

    release_continue_statuses = {
        "artifacts_ready",
        "precheck_failed",
        "ready",
        "awaiting_approval",
        "approved",
        "published",
        "prechecking",
        "publishing",
        "verifying",
        "verify_failed",
        "publish_failed",
    }

    def _action(action: str, label: str, **extra: Any) -> Dict[str, Any]:
        row = {"action": action, "label": label}
        row.update({k: v for k, v in extra.items() if v is not None and v != ""})
        return row

    primary: Dict[str, Any]
    secondary: List[Dict[str, Any]] = []
    status_hint = ""

    if order_status == "building":
        primary = _action("view_build", "查看构建", href=detail_href or build_history_href)
        status_hint = "构建进行中 · 查看日志"
        secondary = [
            _action("build_history", "构建日志", href=build_history_href),
            _action("rebuild", "重新构建", api_action="rebuild", release_order_id=order_id, version_id=version_id),
        ]
    elif artifact_ready or order_status in release_continue_statuses:
        primary = _action(
            "continue_release",
            "继续发版",
            href=detail_href or f"/admin/projects/{project_id}/release-orders/start?{urlencode({**scope_params, 'intent': 'release'})}",
        )
        status_hint = "产物就绪 · 可继续发版"
        secondary = [
            _action("rebuild", "重新构建", api_action="rebuild", release_order_id=order_id, version_id=version_id),
            _action("build_history", "构建日志", href=build_history_href),
        ]
    elif not pipeline_ready:
        primary = _action("configure_pipeline", "配置管线", href=pipeline_config_href)
        status_hint = "管线未配置 · 先配置管线"
        secondary = [_action("versions", "版本与管线", href=versions_href)]
    elif form_depth == FORM_DEPTH_FULL:
        primary = _action("edit_plan", "填写计划", href=edit_href)
        status_hint = "生产环境 · 请先填写发布计划"
        secondary = [_action("build_history", "构建与产物", href=build_history_href)]
    elif form_depth == FORM_DEPTH_MINIMAL or pipeline_ready:
        if can_build(platform):
            primary = _action("trigger_build", "触发构建", api_action="quick_build", version_id=version_id)
            status_hint = "管线就绪 · 可触发构建"
        else:
            cap = resolve_platform_capability(platform)
            primary = _action(
                "configure_pipeline",
                "暂不支持构建",
                disabled=True,
                reason=f"平台 {cap.get('name') or platform} 未接入构建网格",
            )
            status_hint = primary.get("reason") or "平台未接入构建网格"
        secondary = [
            _action("build_history", "构建与产物", href=build_history_href),
            _action("versions", "版本与管线", href=versions_href),
        ]
    else:
        primary = _action("edit_plan", "填写计划", href=edit_href)
        status_hint = "请先填写发布计划"
        secondary = [_action("build_history", "构建与产物", href=build_history_href)]

    return {
        "version_id": version_id,
        "release_order_id": order_id,
        "release_order_status": order_status,
        "pipeline_ready": pipeline_ready,
        "artifact_ready": artifact_ready,
        "form_depth": form_depth,
        "status_hint": status_hint,
        "primary": primary,
        "secondary": secondary,
        "build_entry": {
            "label": "版本与管线",
            "href": f"/admin/projects/{project_id}/versions?{urlencode({'env_key': env_key, 'channel_id': channel_id, 'platform': platform})}",
            "enabled": True,
        },
        "release_entry": {
            "label": "发版",
            "href": f"/admin/projects/{project_id}/release?{urlencode({'env_key': env_key})}",
            "enabled": bool(artifact_ready or order_status in release_continue_statuses or order_id),
        },
        "scope": scope_params,
        "links": {
            "detail": detail_href,
            "edit": edit_href,
            "build_history": build_history_href,
            "build_config": pipeline_config_href,
            "versions": versions_href,
        },
    }
