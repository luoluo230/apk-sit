# -*- coding: utf-8 -*-
"""Release order submodule."""

from __future__ import annotations

from services.release.order_projection import _order_from_row

from typing import Any, Dict, List, Optional

from models.data import get_channels_for_project, project_versions_db, projects_db
from data.delivery_scope import get_channels_for_env, get_platform_defs_for_env
from data.platforms import get_platform_defs_for_project, is_platform_enabled_for_project
from repositories import release_orders as orders
from services.release.env_registry import list_project_env_keys, normalize_release_env_key, project_env_label
from services.release.scope_ids import resolve_channel_id
from services.release.scope_resolver import resolve_scope, resolve_topology_binding_for_scope
from services.release.order_constants import EDITABLE_PLAN_FIELDS, TERMINAL_STATUSES
from services.release.order_helpers import _artifact_rows, _find_version, _now_iso, _order_id
from services.release.version_id_utils import version_id_matches


def _order_build_sync():
    import services.release.order_build_sync as mod
    return mod


def list_release_orders(
    project_id: str,
    filters: Optional[Dict[str, str]] = None,
    *,
    sync_builds: bool = True,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    if sync_builds:
        _order_build_sync().sync_building_release_orders(project_id)
    rows = orders.list_rows(project_id, filters, limit)
    return [_order_from_row(row) for row in rows]


def list_release_order_heads() -> List[Dict[str, str]]:
    return orders.list_release_order_heads()


def get_release_order(project_id: str, order_id: str, *, include_details: bool = True) -> Dict[str, Any]:
    row = orders.get_row(project_id, order_id)
    if row and row["status"] == "building":
        _order_build_sync().sync_release_order_build_status(project_id, order_id)
        row = orders.get_row(project_id, order_id)
    return _order_from_row(row, include_details=include_details) if row else {}


def find_draft_release_order(project_id: str, version_id: str) -> Optional[Dict[str, Any]]:
    vid = str(version_id or "").strip()
    if not vid:
        return None
    for row in list_release_orders(project_id):
        if not version_id_matches(str(row.get("version_id") or ""), vid, project_id):
            continue
        if str(row.get("status") or "") in {"draft", "artifacts_ready", "precheck_failed"}:
            return row
    return None


def ensure_draft_release_order(
    project_id: str,
    version_id: str,
    actor: str,
    reason: str = "",
) -> Dict[str, Any]:
    """Return an existing editable draft for `version_id`, or auto-create one.

    Build entry points (workspace, release-order page) use this so users always
    arrive at a draft order whose build params come from the version group.
    """
    existing = find_draft_release_order(project_id, version_id)
    if existing:
        return existing
    vrow = _find_version(project_id, version_id)
    if not vrow:
        raise ValueError("VersionCode 不存在")
    env_key = normalize_release_env_key(
        vrow.get("env_key") or vrow.get("stage") or "development",
        project_id=project_id,
    )
    channel_id = resolve_channel_id(project_id, str(vrow.get("channel") or vrow.get("channel_id") or "")) or str(
        vrow.get("channel") or vrow.get("channel_id") or ""
    )
    payload = {
        "env_key": env_key,
        "channel_id": channel_id,
        "platform": str(vrow.get("platform") or "android").strip().lower(),
        "version_id": str(vrow.get("id") or ""),
        "version_code": str(vrow.get("version_code") or ""),
        "reason": reason or f"快速构建 - {vrow.get('version_name') or ''} {vrow.get('version_code') or ''}",
        "owner": actor,
    }
    return create_release_order(project_id, payload, actor)


def create_release_order(project_id: str, payload: Dict[str, Any], actor: str, *, batch_id: str = "") -> Dict[str, Any]:
    if not isinstance(payload, dict) or "batch_id" in payload:
        raise ValueError("请通过发版批次入口管理子单")
    if project_id not in projects_db:
        raise ValueError("项目不存在")
    env_key = normalize_release_env_key(payload.get("env_key"), project_id=project_id)
    channel_id = str(payload.get("channel_id") or "").strip()
    platform = str(payload.get("platform") or "").strip().lower()
    version_id = str(payload.get("version_id") or "").strip()
    version_code = str(payload.get("version_code") or "").strip()
    if not channel_id or not is_platform_enabled_for_project(project_id, platform):
        raise ValueError("环境、渠道和平台必须精确选择")
    version = _find_version(project_id, version_id, version_code)
    if not version:
        raise ValueError("VersionCode 不存在")
    if str(version.get("platform") or "android").lower() != platform:
        raise ValueError("平台与 VersionCode 不一致")
    version_env_key = normalize_release_env_key(
        version.get("env_key") or version.get("stage") or version.get("env"),
        project_id=project_id,
    )
    version_channel_raw = str(version.get("channel_id") or version.get("channel") or "").strip()
    version_channel_id = resolve_channel_id(project_id, version_channel_raw) or version_channel_raw
    order_channel_id = resolve_channel_id(project_id, channel_id) or channel_id
    if version_env_key != env_key or version_channel_id != order_channel_id:
        raise ValueError("VersionCode 与发布单的环境或渠道不一致")
    from services.release.release_policy_service import apply_release_defaults_to_payload

    payload = apply_release_defaults_to_payload(project_id, env_key, dict(payload or {}))
    baseline = str(
        payload.get("rollback_baseline_bundle_id")
        or payload.get("rollback_baseline")
        or ""
    ).strip()
    order_id = _order_id()
    now = _now_iso()
    artifacts = _artifact_rows(version)
    has_artifacts = all(url or path for _, url, path in artifacts[:3])
    status = "artifacts_ready" if has_artifacts else "draft"
    scope = resolve_scope(project_id, env_key, channel_id, platform=platform, auto_create=True)
    ek_norm = normalize_release_env_key(env_key)
    if ek_norm != "development" and not baseline:
        baseline = str((scope or {}).get("active_bundle_id") or "").strip()
        # production 必须有可回滚基线；testing/staging 首次发布允许空（尚无活跃 Bundle）
        if ek_norm == "production" and not baseline:
            raise ValueError(
                "production 创建发布单必须指定 rollback_baseline_bundle_id（回滚基线 Bundle）；"
                "当前交付线尚无活跃 Bundle，请先从低环境晋级或显式传入基线"
            )
    binding = resolve_topology_binding_for_scope(scope, str(version.get("version_name") or ""))
    record_payload = {
        "reason": str(payload.get("reason") or ""),
        "version_snapshot": version,
        "topology_binding_snapshot": binding,
        # build_job_id = Jenkins 构建号；勿把 Job 名(jenkins_job_id)写进来
        "build_job_id": "",
        "jenkins_job": str(version.get("jenkins_job_id") or version.get("jenkins_job") or ""),
        "rollback_baseline_bundle_id": baseline,
    }
    for key in EDITABLE_PLAN_FIELDS:
        if key in payload:
            record_payload[key] = payload.get(key)
    from services.release.completed_task_catalog import stamp_selected_build

    stamp_selected_build(record_payload)
    orders.insert(
        order_id=order_id, project_id=project_id, env_key=env_key, channel_id=channel_id,
        platform=platform, version=version, scope=scope, binding=binding, status=status,
        reason=str(payload.get("reason") or ""), record_payload=record_payload, actor=actor,
        now=now, batch_id=batch_id, artifacts=artifacts,
    )
    # Batch writes are followed by a single read of the whole batch. Detailed
    # projections would probe remote artifacts while holding the transaction.
    return get_release_order(project_id, order_id, include_details=not batch_id)


def _transition(project_id: str, order_id: str, actor: str, to_status: str, event_type: str, payload=None, **fields) -> Dict[str, Any]:
    from services.release.order_state_machine import assert_transition

    current = get_release_order(project_id, order_id, include_details=False)
    if not current:
        raise ValueError("发布单不存在")
    assert_transition(str(current.get("status") or "draft"), to_status)
    orders.transition(project_id, order_id, current, to_status, event_type, actor, payload, fields)
    return get_release_order(project_id, order_id)


def update_release_order(
    project_id: str, order_id: str, payload: Dict[str, Any], actor: str, *, include_details: bool = True,
) -> Dict[str, Any]:
    order = get_release_order(project_id, order_id, include_details=False)
    if not order:
        raise ValueError("发布单不存在")
    if order["status"] not in {"draft", "artifacts_ready", "precheck_failed"}:
        raise ValueError("发布单进入预检或执行阶段后不可编辑")
    from services.release.release_policy_service import apply_release_defaults_to_payload

    env_key = str(order.get("env_key") or "").strip()
    payload = apply_release_defaults_to_payload(project_id, env_key, dict(payload or {}))
    reason = str(payload.get("reason") if "reason" in payload else order.get("reason") or "").strip()
    record_payload = dict(order.get("payload") or {})
    for key in EDITABLE_PLAN_FIELDS:
        if key in payload:
            record_payload[key] = payload.get(key)
    from services.release.completed_task_catalog import stamp_selected_build

    stamp_selected_build(record_payload)
    now = _now_iso()
    orders.edit_plan(project_id, order_id, order, reason, record_payload, now, actor, sorted(payload))
    return get_release_order(project_id, order_id, include_details=include_details)

def find_release_order_for_version(project_id: str, version_id: str) -> Optional[Dict[str, Any]]:
    """Latest non-terminal release order for a VersionCode (for hub/matrix actions)."""
    vid = str(version_id or "").strip()
    if not vid:
        return None
    terminal = TERMINAL_STATUSES | {"cancelled"}
    candidates = [
        row
        for row in list_release_orders(project_id)
        if version_id_matches(str(row.get("version_id") or ""), vid, project_id)
        and str(row.get("status") or "") not in terminal
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda row: str(row.get("updated_at") or row.get("created_at") or ""))

def cancel_release_order(project_id: str, order_id: str, actor: str, *, reason="") -> Dict[str, Any]:
    order = get_release_order(project_id, order_id, include_details=False)
    if order.get("status") in TERMINAL_STATUSES or order.get("status") == "published":
        raise ValueError("当前发布单不可取消")
    return _transition(project_id, order_id, actor, "cancelled", "cancelled", {"reason": reason})


def context_options(project_id: str, env_key: str = "") -> Dict[str, Any]:
    versions = []
    seen_versions = set()
    for source in project_versions_db.get(project_id) or []:
        if not isinstance(source, dict):
            continue
        row = dict(source)
        row["env_key"] = normalize_release_env_key(row.get("env_key") or row.get("stage") or row.get("env"))
        row["channel_id"] = str(row.get("channel_id") or row.get("channel") or "").strip()
        row["platform"] = str(row.get("platform") or "android").strip().lower()
        identity = (
            row["env_key"],
            row["channel_id"],
            row["platform"],
            str(row.get("version_name") or ""),
            str(row.get("version_code") or ""),
        )
        if identity in seen_versions:
            continue
        seen_versions.add(identity)
        versions.append(row)
    ek = normalize_release_env_key(env_key, project_id=project_id) if env_key else ""
    if ek:
        channels = [
            {"channel_id": str(row.get("id") or ""), "channel_name": str(row.get("name") or row.get("id") or "")}
            for row in get_channels_for_env(project_id, ek)
        ]
        platforms = get_platform_defs_for_env(project_id, ek)
    else:
        channels = [
            {"channel_id": str(row.get("id") or ""), "channel_name": str(row.get("name") or row.get("id") or "")}
            for row in get_channels_for_project(project_id)
        ]
        platforms = get_platform_defs_for_project(project_id)
    return {
        "project_id": project_id,
        "env_key": ek,
        "environments": [
            {"env_key": key, "label": project_env_label(project_id, key)}
        for key in list_project_env_keys(project_id)
        ],
        "channels": channels,
        "platforms": platforms,
        "versions": versions,
    }
