# -*- coding: utf-8 -*-
"""BaaS GM 运维基建：维护闸 / 远程配置 / 打点汇总。"""

from __future__ import annotations

from flask import jsonify, request, session

from models.data import can_edit_project
from services.authz import admin_required
from services.baas.errors import baas_fail_exc
from services.baas.service_crud import get_service


def _actor() -> str:
    return str(session.get("user") or "admin")


def register_baas_gm_ops_infra_routes(bp, prefix: str) -> None:
    @bp.route(f"{prefix}/maintenance", methods=["GET", "POST"])
    @admin_required("projects")
    def baas_gm_maintenance(project_id: str, service_id: str):
        from services.baas import maintenance_service

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        if request.method == "GET":
            return jsonify({"ok": True, "data": maintenance_service.get_maintenance(service_id)})
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        try:
            data = maintenance_service.set_maintenance(service_id, body, actor=_actor())
            from models.db import log_audit_db

            log_audit_db(
                "default",
                _actor(),
                "baas_gm_service_maintenance",
                f"{service_id} enabled={data.get('enabled')}",
                "",
            )
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/remote-config", methods=["GET", "PUT"])
    @admin_required("projects")
    def baas_gm_remote_config(project_id: str, service_id: str):
        from services.baas import remote_config_service

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        if request.method == "GET":
            return jsonify({"ok": True, "data": remote_config_service.get_remote_config(service_id)})
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        payload = body.get("payload") if isinstance(body.get("payload"), dict) else body
        try:
            data = remote_config_service.put_remote_config(service_id, payload, actor=_actor())
            from models.db import log_audit_db

            log_audit_db(
                "default",
                _actor(),
                "baas_gm_remote_config",
                f"{service_id} v{data.get('version')}",
                "",
            )
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/telemetry/summary", methods=["GET"])
    @admin_required("projects")
    def baas_gm_telemetry_summary(project_id: str, service_id: str):
        from services.baas import telemetry_service

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        hours = request.args.get("hours") or 24
        try:
            data = telemetry_service.summarize(service_id, hours=int(hours))
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/telemetry/cockpit", methods=["GET"])
    @admin_required("projects")
    def baas_gm_telemetry_cockpit(project_id: str, service_id: str):
        from services.baas.telemetry.analytics import build_overview

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        try:
            data = build_overview(
                service_id,
                day_from=str(request.args.get("from") or ""),
                day_to=str(request.args.get("to") or ""),
            )
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/telemetry/series", methods=["GET"])
    @admin_required("projects")
    def baas_gm_telemetry_series(project_id: str, service_id: str):
        from services.baas.telemetry.analytics import build_series

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        keys_raw = str(request.args.get("keys") or "")
        keys = [k.strip() for k in keys_raw.split(",") if k.strip()]
        try:
            data = build_series(
                service_id,
                keys=keys,
                day_from=str(request.args.get("from") or ""),
                day_to=str(request.args.get("to") or ""),
            )
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/telemetry/modules/<module>", methods=["GET"])
    @admin_required("projects")
    def baas_gm_telemetry_module(project_id: str, service_id: str, module: str):
        from services.baas.telemetry.analytics import build_module

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        try:
            data = build_module(
                service_id,
                module,
                day_from=str(request.args.get("from") or ""),
                day_to=str(request.args.get("to") or ""),
                compare=str(request.args.get("compare") or ""),
                feature=str(request.args.get("feature") or ""),
            )
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/telemetry/rollup", methods=["POST"])
    @admin_required("projects")
    def baas_gm_telemetry_rollup(project_id: str, service_id: str):
        from services.baas.telemetry.rollup import rebuild_day

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        day = str(body.get("day") or "").strip()
        if not day:
            from datetime import datetime, timezone

            day = datetime.now(timezone.utc).date().isoformat()
        try:
            return jsonify({"ok": True, "data": rebuild_day(service_id, day)})
        except Exception as exc:
            return baas_fail_exc(exc)

    @bp.route(f"{prefix}/telemetry/goals", methods=["GET", "PUT"])
    @admin_required("projects")
    def baas_gm_telemetry_goals(project_id: str, service_id: str):
        from services.baas.service_crud import get_feature_config
        from services.baas.telemetry.metrics import save_telemetry_goals

        svc = get_service(service_id)
        if not svc or svc.get("project_id") != project_id:
            return baas_fail_exc(Exception("休闲服务不存在"))
        if request.method == "GET":
            return jsonify({"ok": True, "data": get_feature_config(service_id, "telemetry")})
        if not can_edit_project(project_id, _actor()):
            return baas_fail_exc(Exception("无权限"))
        body = request.get_json(silent=True) or {}
        try:
            data = save_telemetry_goals(service_id, body, actor=_actor())
            return jsonify({"ok": True, "data": data})
        except Exception as exc:
            return baas_fail_exc(exc)
