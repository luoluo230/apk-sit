"""Version module — version CRUD."""

from __future__ import annotations

from services.admin.version_constants import (
    VERSION_STAGES,
    VERSION_STATUS_MAP,
    VC_PIPELINE_PROTECTED_KEYS,
)
from services.admin.version_row_helpers import (
    _normalize_channel_storage_value,
    _normalize_version_status,
    _build_status_audit_tags,
    _clean_version_platform_fields,
    _validate_version_payload,
    _enrich_version_scope_fields,
    _resolve_runtime_compat_fields,
    _duplicate_version_code_in_group,
    _format_version_output,
    _version_row_labels,
)
from services.admin.version_propagation import _propagate_pipeline_to_group_scope

import uuid
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from repositories.admin import versions_repo
from data.delivery_scope import is_channel_allowed_for_env, is_platform_allowed_for_env
from data.platforms import is_valid_platform_id
from services.release.env_registry import CANONICAL_ENV_KEYS, require_environment
from services.release.env_registry import normalize_release_env_key, env_key_to_stage, stage_to_env_key
from services.admin.version_group_repo import (
    _ensure_version_group_meta,
    _get_group_meta,
    _normalize_group_platform,
    _version_row_env_key,
    _version_row_platform,
)
from services.admin.version_pipeline_resolver import (
    GROUP_TEMPLATE_SCALAR_KEYS,
    _apply_project_build_defaults_to_pipeline,
    _derive_runtime_paths,
    _extract_group_template_fields,
    _lazy_init_pipeline_template_from_siblings,
    _merge_version_pipeline,
    _save_pipeline_template_to_meta,
)

def _protected_field_error(data: dict) -> dict:
    fields = sorted(VC_PIPELINE_PROTECTED_KEYS.intersection(data))
    if not fields:
        return {}
    return {
        "error": "管线和 Bootstrap 只能在版本组中编辑，请前往「版本组 - 配置管线」。",
        "blocked_fields": fields,
    }


def _validate_version_target(project_id: str, row: dict, data: dict) -> None:
    """The stored VersionCode selects the template. Reject a stale editor before any write."""
    env_key = require_environment(row.get("env_key") or row.get("stage"), project_id=project_id)
    for key in ("stage", "env_key"):
        if key in data:
            if key == "stage" and env_key not in CANONICAL_ENV_KEYS and data[key] == row.get("stage") and "env_key" in data:
                continue
            if require_environment(data[key], project_id=project_id) != env_key:
                raise ValueError("版本环境已变化，请重新选择版本组")
    platform = _version_row_platform(row)
    if not is_valid_platform_id(platform) or _normalize_group_platform(data.get("platform", platform)) != platform:
        raise ValueError("版本平台已变化，请重新选择版本组")
    for key in ("version_name", "version_code"):
        if key in data and str(data[key]).strip() != str(row.get(key) or "").strip():
            raise ValueError("版本标识已变化，请重新选择版本组")
    channel = _normalize_channel_storage_value(project_id, row.get("channel"))
    for key in ("channel", "channel_id"):
        if key in data and _normalize_channel_storage_value(project_id, data[key]) != channel:
            raise ValueError("版本渠道已变化，请重新选择版本组")


def _build_new_version_row(
    project_id: str,
    username: str,
    data: Dict[str, Any],
    versions: list,
) -> Tuple[Optional[dict], Optional[str], int]:
    vid = str(uuid.uuid4())[:8]
    env_key = normalize_release_env_key(data.get("env_key") or "development", project_id=project_id)
    stage = env_key_to_stage(env_key)
    platform = (data.get("platform") or "").strip().lower()
    if not is_valid_platform_id(platform):
        return None, "平台无效或不支持", 400
    try:
        from services.build.platform_capability import assert_buildable_delivery_platform

        assert_buildable_delivery_platform(platform)
    except ValueError as exc:
        return None, str(exc), 400
    if stage not in [s[0] for s in VERSION_STAGES]:
        stage = "dev"

    channel_id = _normalize_channel_storage_value(project_id, data.get("channel_id")) or "default"
    if not is_channel_allowed_for_env(project_id, env_key, channel_id):
        return None, "所选渠道不在该环境的交付范围内", 400
    if not is_platform_allowed_for_env(project_id, env_key, platform):
        return None, "所选平台不在该环境的交付范围内", 400

    v = {
        "id": vid,
        "channel": channel_id,
        "stage": stage,
        "env_key": env_key,
        "platform": platform,
        "version_status": _normalize_version_status(data.get("version_status") or "active"),
        "version_name": (data.get("version_name") or "").strip(),
        "version_code": (data.get("version_code") or "").strip(),
        "apk_path": (data.get("apk_path") or "").strip(),
        "resource_path": (data.get("resource_path") or "").strip(),
        "config_path": (data.get("config_path") or "").strip(),
        "notes": (data.get("notes") or "").strip(),
        "version_mode": (data.get("version_mode") or "general").strip(),
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }
    meta = _get_group_meta(project_id, v.get("version_name") or "", env_key, platform)
    if not meta:
        meta = {
            "version_name": v.get("version_name") or "",
            "env_key": env_key,
            "platform": platform,
        }
    template = _lazy_init_pipeline_template_from_siblings(project_id, meta, versions)
    if template:
        v["pipeline"] = _merge_version_pipeline(None, _apply_project_build_defaults_to_pipeline(project_id, template))
    else:
        v["pipeline"] = _apply_project_build_defaults_to_pipeline(project_id, {})
    for key in GROUP_TEMPLATE_SCALAR_KEYS:
        meta_val = meta.get(key)
        if meta_val is not None and str(meta_val).strip() != "":
            v[key] = meta_val
    from services.release.release_policy_service import resolve_jenkins_job

    job = resolve_jenkins_job(v, meta, channel_id, project_id=project_id)
    if job:
        v["jenkins_job_id"] = job
    v.update(_clean_version_platform_fields(data, platform))
    v.update(_resolve_runtime_compat_fields(v))
    v.update(_derive_runtime_paths(v, project_id=project_id))
    v = _enrich_version_scope_fields(project_id, v)
    if not v.get("apk_path") and v.get("version_code"):
        try:
            from services.apk_artifact_service import default_version_apk_rel_path

            v["apk_path"] = default_version_apk_rel_path(project_id, v)
        except Exception:
            pass
    validation_error = _validate_version_payload(platform, v)
    if validation_error:
        return None, validation_error, 400

    dup = _duplicate_version_code_in_group(
        versions,
        v.get("version_name"),
        v.get("version_code"),
        project_id,
        channel_id,
        platform,
        env_key,
    )
    if dup:
        return None, (
            "版本 %s 下已存在相同的 Version Code「%s」，请使用其他编号"
            % (v.get("version_name") or "-", v.get("version_code") or "")
        ), 409
    return v, None, 200


def create_version(project_id: str, username: str, data: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    if not versions_repo.has_project(project_id) or not versions_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    error = _protected_field_error(data)
    if error:
        return error, 400
    try:
        require_environment(data.get("env_key", "development"), project_id=project_id)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    if data.get("apply_all_channels"):
        from services.admin.version_crud_channels import create_version_all_channels

        return create_version_all_channels(project_id, username, data)

    versions = versions_repo.list_versions(project_id)
    v, error, status = _build_new_version_row(project_id, username, data, versions)
    if error:
        return {"error": error}, status

    versions.append(v)
    versions_repo.save_versions(project_id, versions)
    env_key = normalize_release_env_key(data.get("env_key") or "development", project_id=project_id)
    platform = _version_row_platform(v)
    _ensure_version_group_meta(
        project_id,
        v.get("version_name"),
        username,
        v.get("version_mode"),
        v.get("notes"),
        env_key=env_key,
        platform=platform,
    )

    ch_text = (data.get("changelog") or "").strip()
    ch_rec = bool(data.get("changelog_recommended"))
    vid = str(v.get("id") or "").strip()
    if ch_text or ch_rec:
        versions_repo.save_changelog_item("version:" + project_id + ":" + vid, {"text": ch_text, "recommended": ch_rec})

    versions_repo.audit("create_project_version", "%s %s" % (project_id, vid))
    return {"version": _format_version_output(project_id, v, platform, ch_text, ch_rec)}, 200


def update_version(project_id: str, username: str, data: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    if not versions_repo.has_project(project_id) or not versions_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    vid = (data.get("id") or "").strip()
    if not vid:
        return {"error": "缺少版本 ID"}, 400
    if "::" in vid and vid.split("::", 1)[0] != project_id:
        return {"error": "版本不存在"}, 404

    from services.release.version_id_utils import bare_version_id, version_id_matches

    versions = versions_repo.list_versions(project_id)
    idx = next(
        (i for i, x in enumerate(versions) if version_id_matches(str(x.get("id") or ""), vid, project_id)),
        -1,
    )
    if idx < 0:
        return {"error": "版本不存在"}, 404

    current_row = versions[idx]
    edit_scope = str(data.get("edit_scope", "version_group")).strip().lower()
    if edit_scope not in ("version_group", "version_code"):
        return {"error": "编辑范围无效，请重新选择版本组或 VersionCode"}, 400
    if edit_scope == "version_code":
        error = _protected_field_error(data)
        if error:
            return error, 400
    try:
        _validate_version_target(project_id, current_row, data)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    platform = _version_row_platform(current_row)
    update_payload = {
        "channel": current_row.get("channel"),
        "env_key": _version_row_env_key(current_row, project_id),
        "stage": current_row.get("stage") or env_key_to_stage(current_row.get("env_key")),
        "platform": platform,
        "version_status": _normalize_version_status(data.get("version_status") or current_row.get("version_status") or "active"),
        "version_name": current_row.get("version_name"),
        "version_code": current_row.get("version_code"),
        "version_mode": (data.get("version_mode") or current_row.get("version_mode") or "general").strip(),
        "apk_path": (data.get("apk_path") or current_row.get("apk_path") or "").strip(),
        "resource_path": (data.get("resource_path") or current_row.get("resource_path") or "").strip(),
        "config_path": (data.get("config_path") or current_row.get("config_path") or "").strip(),
        "jenkins_job_id": (data.get("jenkins_job_id") or current_row.get("jenkins_job_id") or "").strip(),
        "jenkins_instance_id": (data.get("jenkins_instance_id") or current_row.get("jenkins_instance_id") or "").strip(),
        "notes": (data.get("notes") or current_row.get("notes") or "").strip(),
        "updated_at": datetime.now().isoformat(),
    }
    update_payload.update(_resolve_runtime_compat_fields(data, current_row))
    pipeline = data.get("pipeline")
    if isinstance(pipeline, dict):
        update_payload["pipeline"] = _merge_version_pipeline(current_row.get("pipeline"), pipeline)
    update_payload.update(_clean_version_platform_fields(data, platform, current_row))
    update_payload.update(_derive_runtime_paths(update_payload, project_id=project_id))
    update_payload = _enrich_version_scope_fields(project_id, update_payload)
    if not (update_payload.get("apk_path") or "").strip() and (update_payload.get("version_code") or "").strip():
        try:
            from services.apk_artifact_service import default_version_apk_rel_path

            update_payload["apk_path"] = default_version_apk_rel_path(project_id, update_payload)
        except Exception:
            pass
    validation_error = _validate_version_payload(platform, update_payload)
    if validation_error:
        return {"error": validation_error}, 400

    dup = _duplicate_version_code_in_group(
        versions,
        update_payload.get("version_name"),
        update_payload.get("version_code"),
        project_id,
        update_payload.get("channel"),
        platform,
        normalize_release_env_key(
            update_payload.get("env_key") or stage_to_env_key(update_payload.get("stage") or ""),
            project_id=project_id,
        ),
        exclude_id=current_row["id"],
    )
    if dup:
        return {
            "error": "版本 %s 下已存在相同的 Version Code「%s」，无法保存"
            % (update_payload.get("version_name") or "-", update_payload.get("version_code") or ""),
        }, 400

    old_status = _normalize_version_status(current_row.get("version_status") or "active")
    versions[idx].update(update_payload)
    for legacy_field in ("deprecated", "status", "commercial_release", "jenkins_params"):
        versions[idx].pop(legacy_field, None)
    if edit_scope == "version_group":
        vn = str(update_payload.get("version_name") or current_row.get("version_name") or "").strip()
        row_ek = normalize_release_env_key(
            update_payload.get("env_key") or stage_to_env_key(update_payload.get("stage") or ""),
            project_id=project_id,
        )
        row_pk = _normalize_group_platform(update_payload.get("platform") or current_row.get("platform") or "")
        template_fields = _extract_group_template_fields(update_payload)
        pipeline_for_group = update_payload.get("pipeline") if isinstance(update_payload.get("pipeline"), dict) else None
        if pipeline_for_group is None:
            existing_meta = _get_group_meta(project_id, vn, row_ek, row_pk)
            pipeline_for_group = existing_meta.get("pipeline_template") if isinstance(existing_meta, dict) else {}
            if not isinstance(pipeline_for_group, dict):
                pipeline_for_group = {}
        if pipeline_for_group or template_fields:
            _save_pipeline_template_to_meta(
                project_id,
                vn,
                row_ek,
                row_pk,
                username,
                pipeline_for_group,
                template_fields,
            )
            _propagate_pipeline_to_group_scope(
                versions,
                project_id,
                vn,
                row_ek,
                row_pk,
                pipeline_for_group,
                template_fields,
                update_payload["updated_at"],
            )
    versions_repo.save_versions(project_id, versions)

    vkey = "version:" + project_id + ":" + bare_version_id(current_row["id"])
    previous = versions_repo.get_changelog_item(vkey)
    ch_text = (data.get("changelog", previous.get("text")) or "").strip()
    ch_rec = bool(data.get("changelog_recommended", previous.get("recommended")))
    if "changelog" in data or "changelog_recommended" in data:
        versions_repo.save_changelog_item(vkey, {"text": ch_text, "recommended": ch_rec} if (ch_text or ch_rec) else None)

    versions_repo.audit("update_project_version", "%s %s scope=%s" % (project_id, vid, edit_scope))
    new_status = _normalize_version_status(versions[idx].get("version_status") or "active")
    for tag in _build_status_audit_tags(old_status, new_status):
        versions_repo.audit("update_project_version_status", "%s %s %s" % (project_id, vid, tag))
    row = versions[idx]
    labels = _version_row_labels(row.get("channel"), row.get("stage"))
    v_out = {
        **row,
        **labels,
        "channel": labels.get("channel_key") or row.get("channel"),
        "channel_id": row.get("channel"),
        "platform_label": versions_repo.platform_label(platform),
        "version_status": _normalize_version_status(row.get("version_status") or "active"),
        "version_status_label": VERSION_STATUS_MAP.get(_normalize_version_status(row.get("version_status") or "active"), "有效"),
        "apk_status": "found" if versions_repo.has_apk(project_id, row) else "not_found",
        "download_count": versions_repo.version_download_count(project_id, row),
        "recommended": versions_repo.is_recommended(project_id, row),
        "changelog_text": ch_text,
        "changelog_recommended": ch_rec,
    }
    return {"version": v_out}, 200


def delete_version(project_id: str, version_id: str, username: str) -> Tuple[Dict[str, Any], int]:
    if not versions_repo.has_project(project_id) or not versions_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    if "::" in version_id and version_id.split("::", 1)[0] != project_id:
        return {"error": "版本不存在"}, 404
    if versions_repo.approval_required_for_delete():
        if not versions_repo.has_approved_delete(project_id, version_id):
            return {"error": "删除版本需先提交审批并通过。请至 审批管理 发起「删除版本」申请，目标 ID 填写：%s:%s" % (project_id, version_id)}, 403

    from services.release.version_id_utils import version_id_matches

    versions = versions_repo.list_versions(project_id)
    kept = [
        x
        for x in versions
        if not version_id_matches(str(x.get("id") or ""), str(version_id or ""), project_id)
    ]
    if len(kept) == len(versions):
        return {"error": "版本不存在"}, 404
    versions_repo.save_versions(project_id, kept)
    versions_repo.audit("delete_project_version", "%s %s" % (project_id, version_id))
    return {"success": True}, 200

