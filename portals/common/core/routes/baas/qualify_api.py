# -*- coding: utf-8 -*-
"""BaaS deployment qualify admin APIs."""

from __future__ import annotations

import os

from flask import jsonify, request, session

from models.data import can_edit_project, can_view_project, projects_db
from services.authz import admin_required
from services.baas.errors import baas_fail_exc
from services.baas.helpers import is_casual_baas_project
from services.baas.service_crud import get_service, get_service_auth_row


def _actor() -> str:
    return str(session.get("user") or "admin")


def _default_base_url() -> str:
    return str(
        request.host_url or os.environ.get("BAAS_BASE_URL") or "http://127.0.0.1:5003"
    ).rstrip("/")


def register_baas_qualify_routes(bp) -> None:
    prefix = "/api/projects/<project_id>/baas/services/<service_id>/qualify"

    @bp.route("/api/baas/scale-profiles", methods=["GET"])
    @admin_required("projects")
    def baas_scale_profiles_list():
        from services.baas.scale_profiles import list_tiers

        return jsonify({"ok": True, "data": {"tiers": list_tiers()}})

    @bp.route("/api/projects/<project_id>/capacity-tier", methods=["GET", "PATCH"])
    @admin_required("projects")
    def project_capacity_tier_api(project_id: str):
        from services.baas import capacity_tier_service

        if project_id not in projects_db:
            return baas_fail_exc(Exception("项目不存在"))
        if not can_view_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        if request.method == "GET":
            return jsonify({"ok": True, "data": capacity_tier_service.get_project_tier(project_id)})
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        try:
            data = capacity_tier_service.upgrade_tier(
                project_id, str(body.get("capacity_tier") or ""), actor=_actor()
            )
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/contract", methods=["POST"])
    @admin_required("projects")
    def baas_qualify_contract(project_id: str, service_id: str):
        from services.baas.qualify import report_store
        from services.baas.qualify.contract_runner import FlaskClientAdapter, run_contract

        if project_id not in projects_db or not is_casual_baas_project(project_id):
            return baas_fail_exc(Exception("项目不存在或非 BaaS"))
        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        body = request.get_json(silent=True) or {}
        base_url = str(body.get("base_url") or _default_base_url()).rstrip("/")
        api_key = str(body.get("api_key") or "").strip()
        if not api_key:
            # Prefer explicit key; without it, contract against same process via test client pattern fails for remote.
            return baas_fail_exc(Exception("api_key 必填（服务密钥）"))
        proj = projects_db.get(project_id) or {}
        use_local = bool(body.get("use_local_app"))
        http = None
        if use_local:
            from app_new import app

            http = FlaskClientAdapter(app.test_client())
            base_url = "http://local.test"
        report = run_contract(
            base_url=base_url,
            service_id=service_id,
            api_key=api_key,
            game_id=str(proj.get("game_id") or ""),
            game_key=str(proj.get("game_key") or ""),
            env_key=str(svc.get("env_key") or "development"),
            http=http,
            expect_maintenance=bool(body.get("expect_maintenance")),
        )
        report_store.save_report(service_id, "contract", report)
        return jsonify({"ok": True, "data": report})

    @bp.route(f"{prefix}/load", methods=["POST"])
    @admin_required("projects")
    def baas_qualify_load(project_id: str, service_id: str):
        from services.baas.capacity_tier_service import get_project_tier
        from services.baas.qualify import report_store
        from services.baas.qualify.load_runner import run_load
        from services.baas.scale_profiles import normalize_tier

        if project_id not in projects_db or not is_casual_baas_project(project_id):
            return baas_fail_exc(Exception("项目不存在或非 BaaS"))
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        body = request.get_json(silent=True) or {}
        api_key = str(body.get("api_key") or "").strip()
        if not api_key:
            return baas_fail_exc(Exception("api_key 必填（服务密钥）"))
        tier = normalize_tier(body.get("tier")) or get_project_tier(project_id).get("capacity_tier") or "S"
        smoke = bool(body.get("smoke"))
        if tier == "L" and not body.get("confirm_l_full"):
            # Default L runs to smoke unless explicitly confirmed full (needs big cluster).
            smoke = True if not body.get("full") else smoke
        base_url = str(body.get("base_url") or _default_base_url()).rstrip("/")
        proj = projects_db.get(project_id) or {}
        flask_client = None
        if body.get("use_local_app"):
            from app_new import app

            flask_client = app.test_client()
            base_url = "http://local.test"
        duration_override = body.get("duration_override")
        report = run_load(
            base_url=base_url,
            service_id=service_id,
            api_key=api_key,
            tier=tier,
            game_id=str(proj.get("game_id") or ""),
            game_key=str(proj.get("game_key") or ""),
            env_key=str(svc.get("env_key") or "development"),
            smoke=smoke,
            fixture=bool(body.get("fixture")),
            duration_override=int(duration_override) if duration_override not in (None, "") else None,
            flask_client=flask_client,
        )
        report_store.save_report(service_id, "load", report)
        return jsonify({"ok": True, "data": report})

    @bp.route(f"{prefix}/status", methods=["GET"])
    @admin_required("projects")
    def baas_qualify_status(project_id: str, service_id: str):
        from services.baas.qualify.summary_service import build_summary
        from services.baas.runtime_monitor import project_runtime_status

        if project_id not in projects_db or not is_casual_baas_project(project_id):
            return baas_fail_exc(Exception("项目不存在或非 BaaS"))
        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        runtime = {}
        try:
            runtime = project_runtime_status(project_id) or {}
        except Exception:
            runtime = {}
        infra_extra = {
            "health_ok": bool((runtime.get("health") or {}).get("ok")),
            "ready_ok": bool((runtime.get("ready") or {}).get("ok")),
        }
        if infra_extra["health_ok"] is False and runtime:
            infra_extra["ok"] = False
        data = build_summary(project_id=project_id, service_id=service_id, infra_extra=infra_extra)
        data["runtime"] = {
            "service_id": runtime.get("service_id"),
            "listen": runtime.get("listen"),
        }
        _ = get_service_auth_row  # keep import used for future secret hints
        return jsonify({"ok": True, "data": data})
