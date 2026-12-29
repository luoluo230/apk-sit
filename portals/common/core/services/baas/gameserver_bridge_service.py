# -*- coding: utf-8 -*-
"""HTTP bridge from Portal BaaS GM to local GameServer Ops API."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional


def is_bound_service(service_id: str) -> bool:
    """The single external Ops endpoint has no service selector on write requests."""
    return bool(service_id) and os.environ.get("GAME_OPS_SERVICE_ID", "").strip() == service_id


def _ops_base() -> str:
    host = os.environ.get("GAME_OPS_HOST", "127.0.0.1")
    port = int(os.environ.get("GAME_OPS_PORT", "5504"))
    return f"http://{host}:{port}"


def _ops_headers(actor: str, reason: str = "baas-gm") -> Dict[str, str]:
    return {
        "Content-Type": "application/json",
        "X-Ops-Key": os.environ.get("GAME_OPS_WRITE_KEY", ""),
        "X-Ops-Actor": urllib.parse.quote(actor or "gm", safe=""),
        "X-Ops-Role": "SuperAdmin",
        "X-Ops-Reason": reason or "baas-gm",
    }


def _ops_request(path: str, *, method: str = "GET", body: Optional[dict] = None, actor: str = "gm") -> Dict[str, Any]:
    url = _ops_base().rstrip("/") + path
    data = None
    headers = _ops_headers(actor)
    if method != "GET" and not headers["X-Ops-Key"].strip():
        return {"success": False, "message": "缺少运维写入凭据"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode("utf-8")
            response = json.loads(raw)
            if isinstance(response, dict):
                return response
            return {"success": False, "message": "网关返回格式错误"}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw)
        except json.JSONDecodeError:
            detail = {"success": False, "message": raw, "status": exc.code}
        if not isinstance(detail, dict):
            detail = {}
        detail["success"] = False
        detail["status"] = exc.code
        return detail
    except (OSError, ValueError):
        return {"success": False, "message": "网关无有效响应，请核对操作记录", "reachable": False}


def ops_health(actor: str = "gm") -> Dict[str, Any]:
    target = gateway_id()
    if not target:
        return {"success": False, "message": "未指定唯一的运维网关"}
    result = _ops_request("/ops/ready?gatewayId=" + target, actor=actor)
    gateway = result.get("gateway")
    if (not isinstance(gateway, dict) or gateway.get("id") != target
            or not isinstance(gateway.get("running"), bool)):
        return {"success": False, "message": "无法核实网关状态，请检查连接与版本"}
    return {"success": True, "target": target, "running": gateway["running"],
            "ready": result.get("success") is True}


def kick_session(session_or_token: str, *, actor: str = "gm") -> Dict[str, Any]:
    token = str(session_or_token or "").strip()
    if not token:
        raise ValueError("session_or_token 必填")
    qs = urllib.parse.quote(token, safe="")
    return _ops_request(f"/ops/kick-session?sessionId={qs}", method="POST", actor=actor)


def execute_action(
    action_type: str,
    *,
    target: str = "*",
    domain: str = "gateway",
    payload: Optional[dict] = None,
    actor: str = "gm",
    dry_run: bool = False,
) -> Dict[str, Any]:
    body = {
        "ActionType": action_type,
        "Target": target or "*",
        "Domain": domain,
        "Payload": payload or {},
        "DryRun": bool(dry_run),
    }
    response = _ops_request("/ops/action", method="POST", body=body, actor=actor)
    result = response.get("data")
    if response.get("success") is not True or not isinstance(result, dict):
        return {"success": False, "message": "运维请求未确认，请核对网关连接和凭据"}
    code = result.get("ResultCode", result.get("resultCode"))
    if code != ("OPS_DRY_RUN_OK" if dry_run else "OPS_OK"):
        error = "指定网关未运行或不属于此实例" if code == "OPS_INVALID_TARGET" else "运维操作未全部成功，请核对操作记录"
        return {"success": False, "message": error}
    return {"success": True, "result": result.get("Data", result.get("data"))}


def gateway_id() -> str:
    target = os.environ.get("GAME_OPS_GATEWAY_ID", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", target) or target.lower() == "all":
        return ""
    return target


def trigger_maintenance(message: str, *, actor: str = "gm") -> Dict[str, Any]:
    target = gateway_id()
    if not target:
        return {"success": False, "message": "未指定唯一的运维网关"}
    response = execute_action("maintenance_broadcast", target=target, payload={"message": message}, actor=actor)
    if not response["success"]:
        return response
    result = response.get("result")
    if isinstance(result, dict):
        sent = result.get("Sent", result.get("sent"))
        failed = result.get("Failed", result.get("failed"))
        if (result.get("Target", result.get("target")) == target and type(sent) is int and sent >= 0
                and type(failed) is int and failed == 0):
            return {"success": True, "target": target, "sent": sent}
    return {"success": False, "message": "未收到匹配的广播回执，请核对网关版本"}


def stop_gateway(message: str = "", *, actor: str = "gm") -> Dict[str, Any]:
    target = gateway_id()
    if not target:
        return {"success": False, "message": "未指定唯一的运维网关"}
    response = execute_action("gateway_stop", target=target, payload={"message": message}, actor=actor)
    if not response["success"]:
        return response
    result = response.get("result")
    if (not isinstance(result, dict) or result.get("Target", result.get("target")) != target
            or result.get("state") != "Offline"):
        return {"success": False, "message": "未收到匹配的停服回执，请核对网关版本"}
    return {"success": True, "target": target, "state": "Offline"}


def stop_all_servers(*, actor: str = "gm") -> Dict[str, Any]:
    return execute_action("stop_all", target="*", actor=actor)
