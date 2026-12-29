# -*- coding: utf-8 -*-
"""BaaS runtime health snapshot for Portal monitor panel (Wave A4)."""

from __future__ import annotations

import json
import os
import socket
from datetime import datetime, timezone
from typing import Any, Dict
from urllib.request import urlopen

from models.data import projects_db
from services.baas.service_crud import list_services
from services.server_mode import project_server_mode


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _probe(url: str, timeout: float = 2.0) -> Dict[str, Any]:
    try:
        with urlopen(url, timeout=timeout) as resp:
            body = json.loads(resp.read(16384))
            ok = (resp.status == 200 and isinstance(body, dict) and body.get("ok") is True
                  and (not url.endswith("/ready") or body.get("ready") is True))
            return {"ok": ok, "status": int(resp.status)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def _db_ok() -> Dict[str, Any]:
    try:
        from models.db import get_cursor, init_db

        init_db()
        with get_cursor() as cur:
            cur.execute("SELECT 1 AS x")
            cur.fetchone()
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def project_runtime_status(project_id: str, *, service: dict) -> Dict[str, Any]:
    pid = str(project_id or "").strip()
    proj = projects_db.get(pid) or {}
    mode = project_server_mode(pid)
    service_id = service["service_id"]
    env_key = service["env_key"]
    services = list_services(pid, env_key)
    port = int(os.environ.get("BAAS_PORT") or os.environ.get("PORT") or 5004)
    host = str(os.environ.get("BAAS_HOST") or "127.0.0.1")
    base = f"http://{host}:{port}"
    health = _probe(f"{base}/health")
    ready = _probe(f"{base}/health/ready")
    redis_url = str(os.environ.get("REDIS_URL") or "").strip()
    capacity_tier = ""
    capacity_profile = None
    try:
        from services.baas.capacity_tier_service import get_project_tier

        tier_row = get_project_tier(pid)
        capacity_tier = str(tier_row.get("capacity_tier") or "")
        capacity_profile = tier_row.get("profile")
    except Exception:
        capacity_tier = str(proj.get("capacity_tier") or "")

    return {
        "project_id": pid,
        "server_mode": mode,
        "capacity_tier": capacity_tier,
        "capacity_profile": capacity_profile,
        "at": _now(),
        "hostname": socket.gethostname(),
        "listen": {"host": host, "port": port},
        "health": health,
        "ready": ready,
        "database": _db_ok(),
        "redis": {"configured": bool(redis_url), "url_set": bool(redis_url)},
        "workers_env": str(os.environ.get("BAAS_WORKERS") or "1"),
        "service_id": service_id,
        "service": service,
        "env_key": env_key,
        "gm_href": f"/admin/projects/{pid}/baas-gm/{service_id}?env_key={env_key}",
        "casual_href": f"/admin/projects/{pid}/casual-services/{service_id}?env_key={env_key}",
        "services_count": len(services),
    }
