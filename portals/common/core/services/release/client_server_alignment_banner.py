# -*- coding: utf-8 -*-
"""P6-01 Wave3: read-only client vs server alignment snapshot for UI banner."""

from __future__ import annotations

from typing import Any, Dict


def build_alignment_snapshot(project_id: str, env_key: str = "development") -> Dict[str, Any]:
    """Return three-state alignment without implying full-stack go-live."""
    pid = str(project_id or "").strip()
    ek = str(env_key or "development").strip() or "development"
    client = _client_release_state(pid, ek)
    server = _server_runtime_state(pid, ek)
    state = "unknown"
    if client.get("published") and server.get("aligned"):
        state = "aligned"
    elif client.get("published") and not server.get("aligned"):
        state = "client_published_server_unknown"
    elif not client.get("published"):
        state = "client_not_published"

    short = {
        "aligned": "端服已对齐",
        "client_published_server_unknown": "客户端已发布 · 服务端未对齐",
        "client_not_published": "客户端未发布",
        "unknown": "对齐状态未知",
    }
    detail = {
        "aligned": "客户端已发布，且检测到服务端运行面可用（不等于自动部署完成）。",
        "client_published_server_unknown": "客户端已发布；服务端部署状态未知或未对齐。发布不等于整包上线。",
        "client_not_published": "当前环境尚无已发布客户端 Bundle。",
        "unknown": "无法判断端服对齐状态。",
    }
    return {
        "ok": True,
        "project_id": pid,
        "env_key": ek,
        "state": state,
        "message": short.get(state, short["unknown"]),
        "detail": detail.get(state, detail["unknown"]),
        "client": client,
        "server": server,
        "forbid_global_success": state != "aligned",
    }


def _client_release_state(project_id: str, env_key: str) -> Dict[str, Any]:
    """Prefer runtime active Bundle (same truth as Hub「线上现状」)."""
    try:
        from services.release.flow_storyline_service import build_runtime_snapshot

        snap = build_runtime_snapshot(project_id, env_key) or {}
        lines = snap.get("lines") if isinstance(snap.get("lines"), list) else []
        live = [row for row in lines if isinstance(row, dict) and str(row.get("bundle_id") or "").strip()]
        if live:
            first = live[0]
            return {
                "published": True,
                "bundle_id": str(first.get("bundle_id") or ""),
                "live_line_count": len(live),
            }
    except Exception:
        pass
    try:
        from services.release.release_order_service import list_release_orders

        for row in list_release_orders(project_id, {"env_key": env_key}, sync_builds=False, limit=20):
            st = str(row.get("status") or "")
            if st in ("published", "verified"):
                return {
                    "published": True,
                    "bundle_id": str(row.get("active_bundle_id") or row.get("bundle_id") or ""),
                }
    except Exception:
        pass
    return {"published": False, "bundle_id": ""}


def _server_runtime_state(project_id: str, env_key: str) -> Dict[str, Any]:
    """Best-effort: topology/BaaS presence is not proof of deploy alignment."""
    try:
        from services.server_mode import project_server_mode

        mode = project_server_mode(project_id)
        # Without a hard link from ReleaseOrder → server deploy, never claim aligned=True.
        return {"mode": mode, "aligned": False, "note": "server deploy not auto-linked to release order"}
    except Exception:
        return {"mode": "", "aligned": False, "note": "unavailable"}
