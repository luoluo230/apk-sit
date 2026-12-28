# -*- coding: utf-8 -*-
"""Parse project selectors without letting one request source override another."""

from flask import abort, request

from services.release.env_registry import require_environment


def request_selection(project_id: str, service_id: str = "", *, include_body: bool = False) -> tuple[str, str]:
    """Return explicit service and canonical environment, or empty strings if omitted."""
    body = request.get_json(silent=True) if include_body else None
    if include_body and request.is_json and body is None and request.get_data():
        raise ValueError("请求体须为有效的 JSON 对象")
    if body is not None and not isinstance(body, dict):
        raise ValueError("请求体须为对象")

    def values(key):
        form = request.form.getlist(key) if include_body else []
        return request.args.getlist(key) + form + ([body[key]] if body and key in body else [])

    if any(value != project_id for value in values("project_id")):
        raise ValueError("项目选择不一致")
    for value in values("service_id") + values("baas_service_id"):
        if not isinstance(value, str) or not value.strip() or (service_id and value != service_id):
            raise ValueError("服务选择不一致")
        service_id = value
    envs = {require_environment(value, project_id=project_id) for value in values("env_key")}
    if len(envs) > 1:
        raise ValueError("环境选择不一致")
    return service_id, next(iter(envs), "")


def page_environment(project_id: str) -> str:
    """Reject unknown, disabled and conflicting environments before rendering or redirecting."""
    from models.data import projects_db

    try:
        _, env = request_selection(project_id)
        default = (projects_db.get(project_id) or {}).get("default_env") or "development"
        return env or require_environment(default, project_id=project_id)
    except ValueError as exc:
        abort(400, description=str(exc))
