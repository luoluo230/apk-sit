# -*- coding: utf-8 -*-
"""Release policy, defaults, and pipeline/delivery readiness for release orders."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from repositories.admin import projects_repo
from services.admin.version_service import _get_group_meta
from services.release.env_registry import get_project_env_defs, normalize_release_env_key
from services.release.scope_resolver import resolve_scope, resolve_topology_binding_for_scope

FORM_DEPTH_MINIMAL = "minimal"
FORM_DEPTH_STANDARD = "standard"
FORM_DEPTH_FULL = "full"

RUNTIME_REQUIRED_BLOCK = "block"
RUNTIME_REQUIRED_WARN = "warn"
RUNTIME_REQUIRED_AUTO = "auto"
RUNTIME_REQUIRED_SKIP = "skip"

ENV_DEFAULT_FORM_DEPTH = {
    "development": FORM_DEPTH_MINIMAL,
    "testing": FORM_DEPTH_MINIMAL,
    "staging": FORM_DEPTH_STANDARD,
    "production": FORM_DEPTH_FULL,
}

ENV_DEFAULT_RUNTIME_REQUIRED = {
    "development": RUNTIME_REQUIRED_AUTO,
    "testing": RUNTIME_REQUIRED_WARN,
    "staging": RUNTIME_REQUIRED_BLOCK,
    "production": RUNTIME_REQUIRED_BLOCK,
}

ENV_DEFAULT_AUTO_ENSURE_RUNTIME = {
    "development": True,
    "testing": False,
    "staging": False,
    "production": False,
}

ENV_DEFAULT_AUTO_ROLLBACK_ON_VERIFY_FAIL = {
    "development": False,
    "testing": False,
    "staging": True,
    "production": False,
}

DEFAULT_RELEASE_DEFAULTS: Dict[str, str] = {
    "validation_plan": (
        "1. 客户端冷启动与登录\n"
        "2. 热更资源/配置/代码包拉取与版本校验\n"
        "3. 核心玩法与玩家数据读写"
    ),
    "rollback_plan": (
        "1. 触发条件满足时暂停灰度扩量\n"
        "2. 恢复上一已发布 Bundle 快照\n"
        "3. 复验登录、热更与核心链路"
    ),
    "release_description": "本次发布变更说明（功能、影响范围、回滚预案已对齐）。",
    "release_window": "",
}

DEFAULT_RELEASE_POLICY: Dict[str, Any] = {
    "form_depth": FORM_DEPTH_MINIMAL,
    "require_approval": False,
    "two_tier_approval": False,
    "approval_tiers": [],
    "allow_gray_release": True,
    "runtime_required": RUNTIME_REQUIRED_BLOCK,
    "auto_ensure_runtime": False,
    "auto_rollback_on_verify_fail": False,
}


def _env_row(project_id: str, env_key: str) -> dict:
    key = normalize_release_env_key(env_key, project_id=project_id)
    for row in get_project_env_defs(project_id):
        if str(row.get("env_key") or "").strip().lower() == key:
            return dict(row)
    return {}


def get_project_release_defaults(project_id: str) -> Dict[str, str]:
    proj = projects_repo.get_project(project_id) or {}
    raw = proj.get("release_defaults")
    if not isinstance(raw, dict):
        raw = {}
    out = dict(DEFAULT_RELEASE_DEFAULTS)
    for key in DEFAULT_RELEASE_DEFAULTS:
        val = str(raw.get(key) or "").strip()
        if val:
            out[key] = val
    return out


def normalize_release_policy(raw: Optional[dict], env_key: str, project_id: str = "") -> Dict[str, Any]:
    ek = normalize_release_env_key(env_key, project_id=project_id) if env_key else "development"
    policy = dict(DEFAULT_RELEASE_POLICY)
    policy["form_depth"] = ENV_DEFAULT_FORM_DEPTH.get(ek, FORM_DEPTH_STANDARD)
    policy["runtime_required"] = ENV_DEFAULT_RUNTIME_REQUIRED.get(ek, RUNTIME_REQUIRED_BLOCK)
    policy["auto_ensure_runtime"] = bool(ENV_DEFAULT_AUTO_ENSURE_RUNTIME.get(ek, False))
    policy["auto_rollback_on_verify_fail"] = bool(ENV_DEFAULT_AUTO_ROLLBACK_ON_VERIFY_FAIL.get(ek, False))
    policy["auto_pause_gray_on_verify_fail"] = True
    if ek in ("production", "prod"):
        policy["require_approval"] = True
        policy["two_tier_approval"] = True
        policy["approval_tiers"] = ["qa", "release_manager"]
    if ek == "staging":
        policy["two_tier_approval"] = False
        policy["approval_tiers"] = ["release_manager"]
    if isinstance(raw, dict):
        depth = str(raw.get("form_depth") or "").strip().lower()
        if depth in (FORM_DEPTH_MINIMAL, FORM_DEPTH_STANDARD, FORM_DEPTH_FULL):
            policy["form_depth"] = depth
        runtime_mode = str(raw.get("runtime_required") or "").strip().lower()
        if runtime_mode in (RUNTIME_REQUIRED_BLOCK, RUNTIME_REQUIRED_WARN, RUNTIME_REQUIRED_AUTO, RUNTIME_REQUIRED_SKIP):
            policy["runtime_required"] = runtime_mode
        if "auto_ensure_runtime" in raw:
            policy["auto_ensure_runtime"] = bool(raw.get("auto_ensure_runtime"))
        elif ek in ENV_DEFAULT_AUTO_ENSURE_RUNTIME:
            policy["auto_ensure_runtime"] = bool(ENV_DEFAULT_AUTO_ENSURE_RUNTIME.get(ek))
        if "require_approval" in raw:
            policy["require_approval"] = bool(raw.get("require_approval"))
        if "two_tier_approval" in raw:
            policy["two_tier_approval"] = bool(raw.get("two_tier_approval"))
        tiers = raw.get("approval_tiers")
        if isinstance(tiers, list) and tiers:
            policy["approval_tiers"] = [str(t).strip() for t in tiers if str(t).strip()]
        if policy.get("two_tier_approval") and not policy.get("approval_tiers"):
            policy["approval_tiers"] = ["qa", "release_manager"]
        if "allow_gray_release" in raw:
            policy["allow_gray_release"] = bool(raw.get("allow_gray_release"))
        if "auto_rollback_on_verify_fail" in raw:
            policy["auto_rollback_on_verify_fail"] = bool(raw.get("auto_rollback_on_verify_fail"))
        if "auto_pause_gray_on_verify_fail" in raw:
            policy["auto_pause_gray_on_verify_fail"] = bool(raw.get("auto_pause_gray_on_verify_fail"))
        if "maintenance_mode" in raw:
            policy["maintenance_mode"] = bool(raw.get("maintenance_mode"))
        if str(raw.get("maintenance_message") or "").strip():
            policy["maintenance_message"] = str(raw.get("maintenance_message") or "").strip()
        if str(raw.get("force_update_url") or "").strip():
            policy["force_update_url"] = str(raw.get("force_update_url") or "").strip()
        if "force_client_update" in raw:
            policy["force_client_update"] = bool(raw.get("force_client_update"))
        for src, dst in (
            ("default_validation_plan", "validation_plan"),
            ("default_rollback_plan", "rollback_plan"),
            ("default_release_description", "release_description"),
        ):
            if str(raw.get(src) or "").strip():
                policy[dst] = str(raw.get(src) or "").strip()
    return policy


def get_env_release_policy(project_id: str, env_key: str) -> Dict[str, Any]:
    row = _env_row(project_id, env_key)
    raw_policy = row.get("release_policy") if isinstance(row.get("release_policy"), dict) else {}
    policy = normalize_release_policy(raw_policy, env_key, project_id=project_id)
    defaults = get_project_release_defaults(project_id)
    if not str(policy.get("validation_plan") or "").strip():
        policy["validation_plan"] = defaults.get("validation_plan") or ""
    if not str(policy.get("rollback_plan") or "").strip():
        policy["rollback_plan"] = defaults.get("rollback_plan") or ""
    if not str(policy.get("release_description") or "").strip():
        policy["release_description"] = defaults.get("release_description") or ""
    policy["env_key"] = normalize_release_env_key(env_key, project_id=project_id)
    return policy


def should_auto_ensure_runtime(project_id: str, env_key: str, policy: Optional[Dict[str, Any]] = None) -> bool:
    """True when development-style policy allows precheck to auto-start runtime."""
    row = policy if isinstance(policy, dict) else get_env_release_policy(project_id, env_key)
    if not bool(row.get("auto_ensure_runtime")):
        return False
    mode = str(row.get("runtime_required") or RUNTIME_REQUIRED_BLOCK).strip().lower()
    return mode in (RUNTIME_REQUIRED_WARN, RUNTIME_REQUIRED_AUTO)


def should_auto_rollback_on_verify_fail(project_id: str, env_key: str, policy: Optional[Dict[str, Any]] = None) -> bool:
    """True when verify failure should trigger automatic rollback (staging default on, production off)."""
    row = policy if isinstance(policy, dict) else get_env_release_policy(project_id, env_key)
    return bool(row.get("auto_rollback_on_verify_fail"))


def should_auto_pause_gray_on_verify_fail(project_id: str, env_key: str, policy: Optional[Dict[str, Any]] = None) -> bool:
    row = policy if isinstance(policy, dict) else get_env_release_policy(project_id, env_key)
    return bool(row.get("auto_pause_gray_on_verify_fail", True))


PROMOTION_APPROVAL_ENVS = frozenset({"staging", "production"})


def requires_promotion_approval(project_id: str, target_env: str) -> bool:
    """High-environment artifact promotion requires QA sign-off before precheck/publish."""
    ek = normalize_release_env_key(target_env, project_id=project_id)
    return ek in PROMOTION_APPROVAL_ENVS


def get_promotion_approval_tiers(project_id: str, target_env: str) -> List[str]:
    ek = normalize_release_env_key(target_env, project_id=project_id)
    policy = get_env_release_policy(project_id, ek)
    tiers: List[str] = []
    for tier in list(policy.get("approval_tiers") or []):
        val = str(tier or "").strip()
        if val and val not in tiers:
            tiers.append(val)
    if "qa" not in tiers:
        tiers.insert(0, "qa")
    if ek in ("production", "prod") and "release_manager" not in tiers:
        tiers.append("release_manager")
    return tiers


def resolve_jenkins_job(
    version: Optional[dict],
    group_meta: Optional[dict],
    channel_id: str = "",
    project_id: str = "",
) -> str:
    """Resolve effective Jenkins job for a build target.

    Resolution order (high → low):
      1. Version group `jenkins_job_overrides[channel]` — per-channel override at group level
      2. Project-level `channel_bindings[].jenkins_job` — project-wide channel binding
      3. Version group `jenkins_job_id` — group default
      4. Legacy VC `jenkins_job_id` — fallback for unmigrated data
    """
    version = version or {}
    group_meta = group_meta or {}
    cid = str(channel_id or version.get("channel_id") or version.get("channel") or "").strip()
    if project_id and cid:
        try:
            from services.release.scope_ids import resolve_channel_id

            cid = resolve_channel_id(project_id, cid) or cid
        except Exception:
            pass

    def _usable_job(raw: Any) -> str:
        job = str(raw or "").strip()
        # 纯数字是构建号，不是 Job 名（历史脏数据常见）
        if not job or job.isdigit():
            return ""
        return job

    def _override_candidates(channel: str) -> list:
        keys = [channel]
        try:
            from data.channels import get_channel_by_id

            row = get_channel_by_id(channel) or {}
            for alt in (
                row.get("id"),
                row.get("channel_id"),
                row.get("channel_key"),
                row.get("apk_subdir"),
                row.get("build_param"),
                row.get("name"),
            ):
                text = str(alt or "").strip()
                if text and text not in keys:
                    keys.append(text)
        except Exception:
            pass
        return keys

    overrides = group_meta.get("jenkins_job_overrides")
    if isinstance(overrides, dict) and cid:
        for key in _override_candidates(cid):
            override = _usable_job(overrides.get(key))
            if override:
                return override
    if project_id and cid:
        for key in _override_candidates(cid):
            binding_job = _usable_job(_project_channel_binding_job(project_id, key))
            if binding_job:
                return binding_job
    group_job = _usable_job(group_meta.get("jenkins_job_id"))
    if group_job:
        return group_job
    return _usable_job(version.get("jenkins_job_id") or version.get("jenkins_job"))


def _project_channel_binding_job(project_id: str, channel_id: str) -> str:
    """Look up jenkins_job from project-level channel_bindings list."""
    if not project_id or not channel_id:
        return ""
    try:
        proj = projects_repo.get_project(project_id) or {}
    except Exception:
        return ""
    bindings = proj.get("channel_bindings")
    if not isinstance(bindings, list):
        return ""
    cid = channel_id.strip()
    for row in bindings:
        if not isinstance(row, dict):
            continue
        if str(row.get("channel_id") or "").strip() != cid:
            continue
        return str(row.get("jenkins_job") or "").strip()
    return ""


def _pipeline_has_content(pipeline: dict) -> bool:
    if not isinstance(pipeline, dict) or not pipeline:
        return False
    for step in ("config_export", "resource_build", "hot_release", "apk_build"):
        block = pipeline.get(step)
        if not isinstance(block, dict):
            continue
        if block.get("enabled"):
            return True
        if any(str(block.get(k) or "").strip() for k in block if k != "enabled"):
            return True
    return bool(str(pipeline.get("git_branch") or "").strip())


def _pipeline_step_labels() -> List[tuple]:
    return [
        ("config_export", "配置导出"),
        ("resource_build", "资源打包"),
        ("hot_release", "热更发布"),
        ("apk_build", "安装包"),
    ]


def _missing_pipeline_steps(pipeline: dict) -> List[str]:
    if not isinstance(pipeline, dict):
        return [label for _, label in _pipeline_step_labels()]
    missing: List[str] = []
    for key, label in _pipeline_step_labels():
        block = pipeline.get(key)
        if isinstance(block, dict) and block.get("enabled"):
            continue
        missing.append(label)
    return missing


def _pipeline_summary(pipeline: dict) -> str:
    if not isinstance(pipeline, dict):
        return ""
    parts: List[str] = []
    for key, label in _pipeline_step_labels():
        block = pipeline.get(key) or {}
        if isinstance(block, dict) and block.get("enabled"):
            parts.append(label)
    return " · ".join(parts)


def assess_pipeline_readiness(
    version: Optional[dict],
    group_meta: Optional[dict] = None,
    channel_id: str = "",
    project_id: str = "",
) -> Dict[str, Any]:
    version = version or {}
    group_meta = group_meta or {}
    template = group_meta.get("pipeline_template") if isinstance(group_meta.get("pipeline_template"), dict) else {}
    legacy_pipeline = version.get("pipeline") if isinstance(version.get("pipeline"), dict) else {}

    if project_id and version:
        from services.admin.version_service import resolve_effective_jenkins, resolve_effective_pipeline

        effective_pipeline = resolve_effective_pipeline(project_id, version)
        jenkins = resolve_effective_jenkins(project_id, version)
        jenkins_instance = str(jenkins.get("jenkins_instance_id") or "").strip()
        jenkins_job = str(jenkins.get("jenkins_job_id") or "").strip()
    else:
        effective_pipeline = template if _pipeline_has_content(template) else legacy_pipeline
        jenkins_instance = str(
            group_meta.get("jenkins_instance_id") or version.get("jenkins_instance_id") or ""
        ).strip()
        jenkins_job = resolve_jenkins_job(version, group_meta, channel_id, project_id=project_id)

    has_pipeline = _pipeline_has_content(effective_pipeline)
    missing_steps = _missing_pipeline_steps(effective_pipeline) if has_pipeline else []
    plat = str(
        version.get("platform")
        or group_meta.get("platform")
        or ""
    ).strip().lower()
    build_node_ok = True
    build_node_hint = ""
    if plat:
        try:
            from services.infra.infra_node_registry import recommended_build_node_for_platform

            rec = recommended_build_node_for_platform(plat) or {}
            build_node_ok = bool(rec.get("available"))
            build_node_hint = str(rec.get("hint") or "")
        except Exception:
            build_node_ok = False
            build_node_hint = "无法检测构建节点在线状态"
    checks = {
        "jenkins_instance": bool(jenkins_instance),
        "jenkins_job": bool(jenkins_job),
        "pipeline": has_pipeline,
        "build_node": build_node_ok if plat else True,
    }
    ready = all(bool(checks.get(k)) for k in ("jenkins_instance", "jenkins_job", "pipeline"))
    can_trigger_build = bool(ready and checks.get("build_node") and not missing_steps)

    if _pipeline_has_content(template):
        source = "version_group"
    elif _pipeline_has_content(legacy_pipeline):
        source = "legacy_vc"
    elif has_pipeline:
        source = "lazy_init"
    else:
        source = "none"

    if not checks["jenkins_instance"] and not checks["jenkins_job"] and not has_pipeline:
        status = "unconfigured"
    elif can_trigger_build:
        status = "ready"
    else:
        status = "partial"

    missing: List[str] = []
    if not checks["jenkins_instance"]:
        missing.append("Jenkins 实例")
    if not checks["jenkins_job"]:
        missing.append("Jenkins Job")
    if not has_pipeline:
        missing.append("管线四步配置")
    elif missing_steps:
        missing.extend(missing_steps)
    if plat and not checks["build_node"]:
        missing.append(build_node_hint or "构建节点离线")

    return {
        "ready": ready,
        "can_trigger_build": can_trigger_build,
        "status": status,
        "checks": checks,
        "jenkins_instance_id": jenkins_instance,
        "jenkins_job_id": jenkins_job,
        "pipeline_summary": _pipeline_summary(effective_pipeline),
        "missing": missing,
        "missing_pipeline_steps": missing_steps,
        "source": source,
        "blocker_hint": (
            ""
            if can_trigger_build
            else ("待完善：" + "、".join(missing) if missing else "请检查版本组管线模板")
        ),
    }


def assess_delivery_readiness(
    project_id: str,
    version: dict,
    env_key: str,
    channel_id: str,
    platform: str,
) -> Dict[str, Any]:
    vn = str(version.get("version_name") or "").strip()
    group_meta = _get_group_meta(project_id, vn, env_key, platform)
    pipeline_state = assess_pipeline_readiness(version, group_meta, channel_id, project_id=project_id)
    scope = resolve_scope(project_id, env_key, channel_id, platform=platform, auto_create=False)
    binding = resolve_topology_binding_for_scope(scope or {}, vn) if scope else {}
    topology_id = str(binding.get("topology_id") or "").strip()
    artifact_ready = bool(
        str(version.get("apk_path") or "").strip()
        or str(version.get("resource_path") or "").strip()
        or str(version.get("config_path") or "").strip()
        or version.get("apk_status") == "found"
    )
    checks = dict(pipeline_state.get("checks") or {})
    checks["topology"] = bool(topology_id)
    checks["artifacts"] = artifact_ready
    score_items = ["jenkins_instance", "jenkins_job", "pipeline", "topology", "artifacts"]
    passed = sum(1 for key in score_items if checks.get(key))
    return {
        "ready": pipeline_state.get("ready") and checks["topology"],
        "pipeline_ready": pipeline_state.get("ready"),
        "checks": checks,
        "percent": int(round(passed / len(score_items) * 100)),
        "topology_id": topology_id,
        "binding_source": str(binding.get("binding_source_label") or binding.get("binding_source") or ""),
        "pipeline": pipeline_state,
    }


def get_required_plan_fields(project_id: str, env_key: str) -> List[str]:
    policy = get_env_release_policy(project_id, env_key)
    depth = policy.get("form_depth") or FORM_DEPTH_STANDARD
    base = ["reason", "owner"]
    if depth == FORM_DEPTH_STANDARD:
        return base + ["release_window", "release_description"]
    if depth == FORM_DEPTH_FULL:
        return base + [
            "release_window",
            "release_description",
            "validation_plan",
            "rollback_plan",
        ]
    return base


def apply_release_defaults_to_payload(
    project_id: str,
    env_key: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    out = dict(payload or {})
    policy = get_env_release_policy(project_id, env_key)
    defaults = get_project_release_defaults(project_id)
    for key in ("validation_plan", "rollback_plan", "release_description", "release_window"):
        if not str(out.get(key) or "").strip():
            src = str(policy.get(key) or defaults.get(key) or "").strip()
            if src:
                out[key] = src
    return out


def build_config_href(
    project_id: str,
    version: dict,
    entry_from: str = "version-group",
) -> str:
    from urllib.parse import urlencode

    vid = str(version.get("id") or "").strip()
    params = {
        "from": entry_from,
        "version_name": str(version.get("version_name") or "").strip(),
        "env_key": normalize_release_env_key(
            version.get("env_key") or version.get("stage") or "development",
            project_id=project_id,
        ),
        "platform": str(version.get("platform") or "android").strip().lower(),
        "channel_id": str(version.get("channel") or version.get("channel_id") or "").strip(),
        "version_code": str(version.get("version_code") or "").strip(),
    }
    if vid:
        return f"/admin/projects/{project_id}/versions/{vid}/build-config?{urlencode({k: v for k, v in params.items() if v})}"
    return f"/admin/projects/{project_id}/version-groups/build-config?{urlencode({k: v for k, v in params.items() if v})}"


def release_order_form_context(
    project_id: str,
    version_id: str = "",
    env_key: str = "",
    channel_id: str = "",
    platform: str = "",
) -> Dict[str, Any]:
    from repositories.admin import versions_repo

    from services.release.version_id_utils import resolve_version_row

    version: dict = {}
    versions = versions_repo.list_versions(project_id) if versions_repo.has_project(project_id) else []
    if version_id:
        version = resolve_version_row(project_id, version_id=version_id, rows=versions)
    if not version and env_key and channel_id and platform:
        for row in versions:
            row_ek = normalize_release_env_key(row.get("env_key") or row.get("stage") or "", project_id=project_id)
            if row_ek != normalize_release_env_key(env_key, project_id=project_id):
                continue
            if str(row.get("channel") or row.get("channel_id") or "").strip() != str(channel_id).strip():
                continue
            if str(row.get("platform") or "").strip().lower() != str(platform).strip().lower():
                continue
            version = dict(row)
            break
    ek = normalize_release_env_key(
        env_key or version.get("env_key") or version.get("stage") or "development",
        project_id=project_id,
    )
    cid = str(channel_id or version.get("channel") or version.get("channel_id") or "").strip()
    plat = str(platform or version.get("platform") or "android").strip().lower()
    policy = get_env_release_policy(project_id, ek)
    delivery = assess_delivery_readiness(project_id, version, ek, cid, plat) if version else {
        "ready": False,
        "pipeline_ready": False,
        "checks": {},
        "percent": 0,
    }
    defaults = apply_release_defaults_to_payload(project_id, ek, {})
    build_href = build_config_href(project_id, version) if version else ""
    return {
        "release_policy": policy,
        "required_fields": get_required_plan_fields(project_id, ek),
        "release_defaults": defaults,
        "delivery_readiness": delivery,
        "build_config_href": build_href,
        "form_depth": policy.get("form_depth"),
    }
