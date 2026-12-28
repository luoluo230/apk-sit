# -*- coding: utf-8 -*-
"""Resolve project consoles and operations against the stored BaaS service scope."""

from models.data import projects_db
from services.baas.service_crud import ensure_service, get_service, list_services
from services.release.env_registry import require_environment
from services.server_mode import is_casual_baas_project


def require_baas_project(project_id: str) -> None:
    if project_id not in projects_db or not is_casual_baas_project(project_id):
        raise LookupError("项目不存在或非 BaaS")


def resolve_service(project_id: str, service_id: str, env_key: str, *, bootstrap_actor: str = "") -> dict:
    """An explicit ID can infer its environment, but never override an explicit selection."""
    require_baas_project(project_id)
    if not service_id:
        project = projects_db.get(project_id) or {}
        env_key = require_environment(env_key or project.get("default_env") or "development", project_id=project_id)
        services = list_services(project_id, env_key)
        default_id = project.get("baas_service_id")
        if len(services) == 1:
            service_id = services[0]["service_id"]
        elif services:
            if not any(s["service_id"] == default_id for s in services):
                raise ValueError("当前环境有多个服务，请指定服务 ID")
            service_id = default_id
        elif bootstrap_actor and not default_id and not list_services(project_id):
            # Preserve first-open initialization only for editors of an unprovisioned project.
            service, _ = ensure_service(project_id, env_key, actor=bootstrap_actor)
            return service
        else:
            raise LookupError("此环境尚未开通休闲服务")
    service = get_service(service_id)
    if not service or service["project_id"] != project_id:
        raise LookupError("休闲服务不存在")
    actual = require_environment(service["env_key"], project_id=project_id)
    if env_key and actual != require_environment(env_key, project_id=project_id):
        raise ValueError("所选环境与服务所属环境不一致")
    return {**service, "env_key": actual}
