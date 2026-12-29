# -*- coding: utf-8 -*-
"""Casual BaaS admin API routes."""

from __future__ import annotations

from flask import g, jsonify, request, session

from models.data import can_edit_project
from routes.baas.access import baas_service_required, project_access_required
from services.baas.errors import baas_fail_exc
from services.baas.registry import list_catalog
from services.baas.service_crud import (
    ensure_service,
    list_services,
    rotate_api_secret,
    update_service,
)
from services.baas import announce_service, mail_service
from services.baas.service_scope import require_baas_project, resolve_service
from services.release.env_registry import require_environment


def _actor() -> str:
    return str(session.get("user") or "admin")


def register_baas_admin_routes(bp) -> None:
    @bp.route("/api/projects/<project_id>/baas/services", methods=["GET", "POST"])
    @project_access_required
    def baas_services_api(project_id: str):
        try:
            require_baas_project(project_id)
            selected = resolve_service(project_id, g.service_id, g.env_key) if g.service_id else None
            env_key = selected["env_key"] if selected else require_environment(
                g.env_key or "development", project_id=project_id
            )
        except (LookupError, ValueError) as exc:
            return baas_fail_exc(exc, http_status=404 if isinstance(exc, LookupError) else 400)
        if request.method in ("GET", "HEAD"):
            rows = [selected] if selected else list_services(project_id, env_key)
            return jsonify({"ok": True, "data": rows, "catalog": list_catalog()})
        svc, secret = (selected, "") if selected else ensure_service(project_id, env_key, actor=_actor())
        payload = {"service": svc}
        if secret:
            payload["api_secret"] = secret
        return jsonify({"ok": True, "data": payload}), 201

    @bp.route("/api/projects/<project_id>/baas/services/<service_id>", methods=["GET", "PATCH"])
    @baas_service_required
    def baas_service_detail_api(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": g.baas_service, "catalog": list_catalog()})
        try:
            svc = update_service(project_id, service_id, request.get_json(silent=True) or {}, actor=_actor())
            return jsonify({"ok": True, "data": svc})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route("/api/projects/<project_id>/baas/services/<service_id>/rotate-secret", methods=["POST"])
    @baas_service_required
    def baas_rotate_secret_api(project_id: str, service_id: str):
        try:
            secret, svc = rotate_api_secret(project_id, service_id)
            return jsonify({"ok": True, "data": {"service": svc, "api_secret": secret}})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route("/api/projects/<project_id>/baas/services/<service_id>/announcements", methods=["GET", "POST"])
    @baas_service_required
    def baas_admin_announcements(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": announce_service.admin_list(service_id)})
        try:
            row = announce_service.save_announcement(service_id, request.get_json(silent=True) or {}, actor=_actor())
        except ValueError as exc:
            return baas_fail_exc(exc, http_status=400)
        return jsonify({"ok": True, "data": row})

    @bp.route("/api/projects/<project_id>/baas/services/<service_id>/mail", methods=["GET", "POST"])
    @baas_service_required
    def baas_admin_mail(project_id: str, service_id: str):
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": mail_service.admin_list(service_id)})
        try:
            row = mail_service.send_mail(service_id, request.get_json(silent=True) or {}, actor=_actor())
            return jsonify({"ok": True, "data": row})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route("/api/projects/<project_id>/server-mode", methods=["GET", "PATCH"])
    @project_access_required
    def project_server_mode_api(project_id: str):
        from repositories.admin import projects_repo as projects_repo

        proj = projects_repo.get_project(project_id) or {}
        default_id = str(proj.get("baas_service_id") or "")
        if g.service_id or (g.env_key and default_id):
            try:
                resolve_service(project_id, default_id or g.service_id, g.env_key)
                if g.service_id and g.service_id != default_id:
                    raise ValueError("所选服务与项目绑定不一致")
            except (LookupError, ValueError) as exc:
                return baas_fail_exc(exc, http_status=400)
        if request.method in ("GET", "HEAD"):
            return jsonify({
                "ok": True,
                "data": {
                    "server_mode": str(proj.get("server_mode") or "topology"),
                    "baas_service_id": str(proj.get("baas_service_id") or ""),
                },
            })
        payload = request.get_json(silent=True) or {}
        current = str(proj.get("server_mode") or "topology").strip().lower()
        mode = str(payload.get("server_mode") or current).strip().lower()
        if mode not in ("topology", "casual_baas"):
            return baas_fail_exc(Exception("server_mode 无效"))
        # P4-01：创建后锁定，禁止在设置里切换架构
        if current in ("topology", "casual_baas") and mode != current:
            return jsonify({
                "ok": False,
                "error": "服务器类型在创建项目时已选定，不可更改。如需另一架构请新建项目。",
            }), 400
        proj["server_mode"] = mode
        if mode == "casual_baas" and not default_id:
            try:
                env_key = require_environment(g.env_key or "development", project_id=project_id)
            except ValueError as exc:
                return baas_fail_exc(exc, http_status=400)
            svc, secret = ensure_service(project_id, env_key, actor=_actor())
            proj["baas_service_id"] = svc.get("service_id") or ""
            projects_repo.upsert_project(project_id, proj)
            return jsonify({"ok": True, "data": {"server_mode": mode, "baas_service_id": proj["baas_service_id"], "api_secret": secret, "locked": True}})
        projects_repo.upsert_project(project_id, proj)
        return jsonify({"ok": True, "data": {"server_mode": mode, "baas_service_id": proj.get("baas_service_id") or "", "locked": True}})

    @bp.route("/api/projects/<project_id>/baas/runtime-status", methods=["GET"])
    @baas_service_required
    def baas_runtime_status_api(project_id: str):
        from services.baas.runtime_monitor import project_runtime_status
        from services.baas.capacity import postgres_pool_settings, redis_ping

        data = project_runtime_status(project_id, service=g.baas_service)
        try:
            from services.baas.qualify.summary_service import runtime_summary

            summary = runtime_summary(project_id, data["service_id"], data)
            data["qualify"] = summary
            data["capacity"] = summary["infra"]["pool"]
            data["redis_ping"] = summary["infra"]["redis"]
        except Exception:
            data["qualify"] = None
            data["capacity"] = postgres_pool_settings()
            data["redis_ping"] = redis_ping()
        return jsonify({"ok": True, "data": data})

    @bp.route("/api/projects/<project_id>/baas/services/<service_id>/realms", methods=["GET", "POST"])
    @baas_service_required
    def baas_realms_api(project_id: str, service_id: str):
        from services.baas import realm_service

        if request.method in ("GET", "HEAD"):
            if can_edit_project(project_id, _actor()):
                realm_service.ensure_default_realm(service_id, actor=_actor())
            from services.baas import realm_capacity

            items = realm_service.list_realms(service_id, include_closed=True)
            listen = realm_capacity.default_listen()
            return jsonify(
                {
                    "ok": True,
                    "data": {
                        "items": realm_capacity.enrich_realms(items, fallback_listen=listen, probe=True),
                        "online_window_sec": realm_capacity.ONLINE_WINDOW_SEC,
                    },
                }
            )
        payload = request.get_json(silent=True) or {}
        try:
            row = realm_service.open_realm(
                service_id,
                name=str(payload.get("name") or "新区"),
                actor=_actor(),
                status=str(payload.get("status") or "new"),
                entry_host=str(payload.get("entry_host") or ""),
                entry_port=int(payload.get("entry_port") or 0),
                remark=str(payload.get("remark") or ""),
                max_registrations=int(payload.get("max_registrations") or 0),
                max_online=int(payload.get("max_online") or 0),
            )
            from services.baas import realm_capacity

            return jsonify(
                {"ok": True, "data": realm_capacity.enrich_realm(row, fallback_listen=realm_capacity.default_listen())}
            ), 201
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(
        "/api/projects/<project_id>/baas/services/<service_id>/realms/<realm_id>",
        methods=["GET", "PATCH", "DELETE"],
    )
    @baas_service_required
    def baas_realm_item_api(project_id: str, service_id: str, realm_id: str):
        from services.baas import realm_service

        from services.baas import realm_capacity

        if request.method in ("GET", "HEAD"):
            row = realm_service.get_realm(service_id, realm_id)
            if not row:
                return baas_fail_exc(Exception("区服不存在"))
            return jsonify(
                {"ok": True, "data": realm_capacity.enrich_realm(row, fallback_listen=realm_capacity.default_listen())}
            )
        if request.method == "DELETE":
            force = str(request.args.get("force") or "").strip() in ("1", "true", "yes")
            try:
                return jsonify({"ok": True, "data": realm_service.delete_realm(service_id, realm_id, force=force)})
            except ValueError as exc:
                return baas_fail_exc(exc)
        payload = request.get_json(silent=True) or {}
        kwargs = {}
        if "name" in payload:
            kwargs["name"] = payload.get("name")
        if "status" in payload:
            kwargs["status"] = payload.get("status")
        if "entry_host" in payload:
            kwargs["entry_host"] = payload.get("entry_host")
        if "entry_port" in payload:
            kwargs["entry_port"] = payload.get("entry_port")
        if "remark" in payload:
            kwargs["remark"] = payload.get("remark")
        if "max_registrations" in payload:
            kwargs["max_registrations"] = payload.get("max_registrations")
        if "max_online" in payload:
            kwargs["max_online"] = payload.get("max_online")
        try:
            row = realm_service.update_realm(service_id, realm_id, **kwargs)
            return jsonify(
                {"ok": True, "data": realm_capacity.enrich_realm(row, fallback_listen=realm_capacity.default_listen())}
            )
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route(
        "/api/projects/<project_id>/baas/services/<service_id>/realms/merge",
        methods=["POST"],
    )
    @baas_service_required
    def baas_realms_merge_api(project_id: str, service_id: str):
        payload = request.get_json(silent=True) or {}
        from services.baas import realm_service

        try:
            result = realm_service.start_merge(
                service_id,
                str(payload.get("source_realm_id") or ""),
                str(payload.get("target_realm_id") or ""),
                actor=_actor(),
            )
            return jsonify({"ok": True, "data": result})
        except ValueError as exc:
            return baas_fail_exc(exc)

    @bp.route("/api/projects/<project_id>/baas/nodes", methods=["GET", "POST"])
    @baas_service_required
    def baas_nodes_api(project_id: str):
        from services.baas import node_registry

        sid = g.baas_service["service_id"]
        if request.method in ("GET", "HEAD"):
            return jsonify({"ok": True, "data": {"items": node_registry.list_nodes(sid)}})
        payload = request.get_json(silent=True) or {}
        try:
            row = node_registry.heartbeat(
                service_id=sid,
                node_id=str(payload.get("node_id") or ""),
                host=str(payload.get("host") or ""),
                port=int(payload.get("port") or 0),
                meta=payload.get("meta") if isinstance(payload.get("meta"), dict) else {},
            )
        except ValueError as exc:
            return baas_fail_exc(exc, http_status=400)
        return jsonify({"ok": True, "data": row})
