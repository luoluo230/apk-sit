# -*- coding: utf-8 -*-
"""Combine infra + contract + load into deployment_qualified."""

from __future__ import annotations

from typing import Any, Dict, Optional

from services.baas import capacity
from services.baas.capacity_tier_service import get_project_tier
from services.baas.qualify import report_store
from services.baas.scale_profiles import get_profile


def runtime_summary(project_id: str, service_id: str, runtime: Dict[str, Any]) -> Dict[str, Any]:
    """Use the same two live probes for monitor cards and qualification refresh."""
    return build_summary(project_id=project_id, service_id=service_id, infra_extra={
        "health_ok": (runtime.get("health") or {}).get("ok") is True,
        "ready_ok": (runtime.get("ready") or {}).get("ok") is True,
    })


def build_summary(
    *,
    project_id: str,
    service_id: str,
    infra_extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    tier_row = get_project_tier(project_id)
    tier = tier_row.get("capacity_tier") or "S"
    profile = get_profile(tier)
    contract = report_store.load_report(service_id, "contract") or {}
    load = report_store.load_report(service_id, "load") or {}

    redis = capacity.redis_ping()
    pool = capacity.postgres_pool_settings()
    infra = {
        "ok": True,
        "database_url_set": bool(pool.get("database_url_set")),
        "redis": redis,
        "pool": pool,
        "redis_required": bool(profile.get("redis_required")),
        "min_api_replicas": int(profile.get("min_api_replicas") or 1),
    }
    if profile.get("redis_required") and not redis.get("ok"):
        infra["ok"] = False
        infra["hint_zh"] = "当前档要求 Redis，但 REDIS_URL 不可用"
    if infra_extra:
        infra.update(infra_extra)
        if not infra.get("health_ok", True) or not infra.get("ready_ok", True):
            infra["ok"] = False
            infra["hint_zh"] = "健康或就绪探测未通过"
    contract_ok = contract.get("ok") is True
    load_ok = load.get("ok") is True
    infra_ok = bool(infra.get("ok"))
    tested = bool(contract) and bool(load)
    qualified = tested and contract_ok and load_ok and infra_ok

    badge = "未测"
    if tier == "L" and not load_ok:
        badge = "L 待大集群"
    if tested and qualified:
        badge = "合格"
    elif tested and not qualified:
        badge = "不合格"

    return {
        "deployment_qualified": qualified,
        "badge_zh": badge,
        "capacity_tier": tier,
        "profile": tier_row.get("profile"),
        "infra": infra,
        "contract": {
            "tested": bool(contract),
            "ok": contract_ok,
            "saved_at": contract.get("saved_at") or "",
            "failed_steps": contract.get("failed_steps") or [],
            "hint_zh": contract.get("hint_zh") or "",
        },
        "load": {
            "tested": bool(load),
            "ok": load_ok,
            "saved_at": load.get("saved_at") or "",
            "status": load.get("status") or "",
            "success_rps": load.get("success_rps"),
            "mode": (load.get("targets") or {}).get("mode"),
            "hint_zh": load.get("hint_zh") or "",
        },
        "rule_zh": "合格 = 联调 PASS ∧ 压测 PASS ∧ 基建探针 PASS",
    }
