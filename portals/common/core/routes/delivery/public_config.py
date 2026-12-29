from __future__ import annotations
from flask import jsonify, request
from data.platforms import is_valid_platform_id
from models.data import projects_db
from services.release.release_context import resolve_release_context
from services.release.scope_ids import build_scope_id, project_slug, resolve_channel_id
from services.release.storage import find_scope


def baas_bootstrap():
    """Public bootstrap for casual BaaS clients."""
    from server_frameworks.registry import is_module_enabled

    if not is_module_enabled("casual_baas_server"):
        return jsonify({"ok": False, "error": "BaaS 服务器框架未部署"}), 503
    from services.baas.bootstrap_service import build_baas_bootstrap

    game_id = str(request.args.get("game_id") or "").strip()
    game_key = str(request.args.get("game_key") or "").strip()
    env_key = str(request.args.get("env_key") or request.args.get("env") or "development").strip()
    service_id = str(request.args.get("service_id") or "").strip()
    try:
        payload = build_baas_bootstrap(
            game_id=game_id,
            game_key=game_key,
            env_key=env_key,
            service_id=service_id,
        )
        return jsonify(payload)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


def release_config():
    """Public release context: scope, network profile preview, bootstrap paths."""
    game_id = str(request.args.get("game_id") or "").strip()
    game_key = str(request.args.get("game_key") or "").strip()
    env_key = str(request.args.get("env_key") or request.args.get("environment") or "").strip()
    channel = str(request.args.get("channel") or request.args.get("channel_id") or "").strip()
    platform = str(request.args.get("platform") or "android").strip().lower()
    version_name = str(request.args.get("version_name") or "").strip()

    if not game_id or not game_key or not env_key or not channel:
        return jsonify({"ok": False, "error": "game_id、game_key、env_key、channel 必填"}), 400
    if not is_valid_platform_id(platform):
        return jsonify({"ok": False, "error": "platform 无效"}), 400

    project_id = next((
        pid for pid, project in projects_db.items()
        if str(project.get("game_id") or "") == game_id and str(project.get("game_key") or "") == game_key
    ), "")
    if not project_id:
        return jsonify({"ok": False, "error": "项目凭证无效"}), 401

    resolved_channel_id = resolve_channel_id(project_id, channel)
    ctx = resolve_release_context(
        project_id,
        env_key,
        resolved_channel_id,
        auto_create_scope=False,
    )
    scope_id = str(ctx.get("scope_id") or build_scope_id(project_slug(project_id), env_key, resolved_channel_id, platform))
    scope = find_scope(scope_id) or ctx.get("scope") or {}
    prefer_bootstrap = "/api/public/runtime-bootstrap"

    return jsonify({
        "ok": True,
        "project_id": project_id,
        "scope_id": scope_id,
        "env_key": ctx.get("env_key"),
        "channel_id": ctx.get("channel_id"),
        "platform": platform,
        "version_name": version_name,
        "network_profile": ctx.get("network_profile") or {},
        "profile_source": ctx.get("profile_source") or "",
        "topology_binding_source": ctx.get("topology_binding_source") or "",
        "active_bundle_id": ctx.get("active_bundle_id") or "",
        "bootstrap_paths": ctx.get("bootstrap_paths") or {},
        "server_snapshot": ctx.get("server_snapshot") or {},
        "scope": scope,
        "prefer_runtime_bootstrap": prefer_bootstrap,
    })
