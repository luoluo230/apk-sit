# -*- coding: utf-8 -*-
"""Whole-service maintenance gate (orthogonal to realm open/close)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict
from uuid import uuid4

from models.db import get_cursor, init_db
from services.baas.errors import BaasError
from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.service_crud import list_services
from services.release.env_registry import get_project_env_defs, require_environment

AUDIT_ACTION = "baas_gm_service_maintenance"


def _default_maintenance() -> Dict[str, Any]:
    return {
        "enabled": False,
        "message": "服务器正在维护，暂时无法保存进度，请稍后再试。",
        "allow_gm": True,
        "until_unix_ms": 0,
    }


def _settings(row) -> dict:
    ops = _json_load(row["ops_settings_json"] or "{}", None)
    if not isinstance(ops, dict) or not isinstance(ops.get("maintenance", {}), dict):
        raise ValueError("无法读取维护设置，请核实服务配置")
    return ops


def get_maintenance(service_id: str) -> Dict[str, Any]:
    init_db()
    with get_cursor() as cur:
        row = cur.execute("SELECT ops_settings_json FROM baas_services WHERE service_id=?", (service_id,)).fetchone()
    return _state(_settings(row)) if row else _default_maintenance()


def _state(ops: dict) -> dict:
    raw = ops.get("maintenance", {})
    out = _default_maintenance()
    out["enabled"] = bool(raw.get("enabled"))
    if raw.get("message") is not None:
        out["message"] = str(raw.get("message") or out["message"])
    if "allow_gm" in raw:
        out["allow_gm"] = bool(raw.get("allow_gm"))
    try:
        out["until_unix_ms"] = int(raw.get("until_unix_ms") or 0)
    except (TypeError, ValueError):
        out["until_unix_ms"] = 0
    return out


def _apply(current: dict, body: dict) -> dict:
    for key in ("enabled", "allow_gm"):
        if key in body:
            if not isinstance(body[key], bool):
                raise ValueError("维护选项必须为布尔值")
            current[key] = body[key]
    if "message" in body:
        message = body["message"]
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 120:
            raise ValueError("玩家端维护提示须为 1 至 120 个字符")
        current["message"] = message.strip()
    if "until_unix_ms" in body:
        until = body["until_unix_ms"]
        if type(until) is not int or not 0 <= until <= 8640000000000000:
            raise ValueError("预计结束时间须为非负整数毫秒")
        current["until_unix_ms"] = until
    return current


def _scope(row, project_id: str, env: str) -> None:
    if not row or row["project_id"] != project_id:
        raise LookupError("休闲服务不存在")
    if require_environment(row["env_key"], project_id=project_id) != env:
        raise ValueError("服务环境已变化，请刷新后重新核对")


def maintenance_view(project_id: str, service_id: str, env: str) -> dict:
    labels = {d["env_key"]: d["label"] for d in get_project_env_defs(project_id) if d["enabled"]}
    choices = []
    for item in list_services(project_id):
        try:
            key = require_environment(item["env_key"], project_id=project_id)
        except ValueError:
            continue  # 已禁用的环境不提供切换入口。
        choices.append({"service_id": item["service_id"], "env_key": key, "label": labels[key]})
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT project_id, env_key, ops_settings_json FROM baas_services WHERE service_id=?", (service_id,)
        ).fetchone()
    _scope(row, project_id, env)
    ops = _settings(row)
    return {**_state(ops), "revision": ops.get("maintenance_revision", ""), "choices": choices,
            "project_id": project_id, "service_id": service_id, "env_key": env, "label": labels[env]}


def maintenance_history(project_id: str, service_id: str, env: str) -> list[dict]:
    prefix = service_id + "/"
    with get_cursor() as cur:
        rows = cur.execute(
            "SELECT timestamp, user, details FROM audit_log WHERE action=? AND substr(details,1,?)=? "
            "ORDER BY timestamp DESC LIMIT 80", (AUDIT_ACTION, len(prefix), prefix),
        ).fetchall()
    records = []
    for row in rows:
        data = _json_load(row["details"][len(prefix):], {})
        if data.get("project_id") == project_id and data.get("env_key") == env:
            records.append({**data, "user": row["user"], "timestamp": row["timestamp"]})
    return records


def change_maintenance(project_id: str, service_id: str, env: str, body: dict, *, actor: str) -> dict:
    if not body.get("env_key") or body.get("confirmed") is not True or "enabled" not in body:
        raise ValueError("请核对环境、服务 ID 和所有玩家的影响范围")
    reason = body.get("reason")
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 240:
        raise ValueError("操作原因必填，最多 240 个字符")
    audit = {"project_id": project_id, "env_key": env, "reason": reason.strip()}
    return set_maintenance(service_id, body, actor=actor, audit=audit)


def set_maintenance(service_id: str, patch: dict, *, actor: str = "", audit: dict | None = None) -> dict:
    """Keep the gate and GM audit in one transaction; never overwrite a newer ops document."""
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT project_id, env_key, ops_settings_json FROM baas_services WHERE service_id=?", (service_id,)
        ).fetchone()
        if not row:
            raise LookupError("休闲服务不存在")
        ops = _settings(row)
        if audit is not None:
            _scope(row, audit["project_id"], audit["env_key"])
            if patch.get("revision") != ops.get("maintenance_revision", ""):
                raise RuntimeError("维护状态已变化，请刷新后重新核对")
        previous = _state(ops)
        current = _apply(previous.copy(), patch)
        revision = uuid4().hex
        ops.update(maintenance=current, maintenance_revision=revision)
        cur.execute(
            "UPDATE baas_services SET ops_settings_json=?, updated_at=? WHERE service_id=? AND project_id=? "
            "AND env_key=? AND COALESCE(ops_settings_json,'')=?",
            (_json_dump(ops), _now_iso(), service_id, row["project_id"], row["env_key"], row["ops_settings_json"] or ""),
        )
        if cur.rowcount != 1:
            raise RuntimeError("服务配置已变化，请刷新后重新核对")
        if audit is not None:
            record = {**audit, "revision": revision, "enabled": current["enabled"], "was_enabled": previous["enabled"]}
            cur.execute(
                "INSERT INTO audit_log (tenant_id, timestamp, user, action, details, ip) VALUES (?,?,?,?,?,?)",
                ("default", datetime.now().isoformat(), actor, AUDIT_ACTION, service_id + "/" + _json_dump(record), ""),
            )
            return {**current, "revision": revision}
    return current


def public_block_payload(service_id: str) -> Dict[str, Any]:
    row = get_maintenance(service_id)
    return {
        "enabled": bool(row.get("enabled")),
        "message": str(row.get("message") or ""),
        "until_unix_ms": int(row.get("until_unix_ms") or 0),
    }


def assert_public_writes_allowed(service_id: str) -> None:
    row = get_maintenance(service_id)
    if not row.get("enabled"):
        return
    raise BaasError(
        "BAAS_MAINTENANCE",
        message=str(row.get("message") or "服务器维护中"),
        http_status=503,
        details=public_block_payload(service_id),
    )
