# -*- coding: utf-8 -*-
"""BaaS capacity tiers (CCU) — single source for create UI, qualify gates, runbooks."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

TIERS: Tuple[str, ...] = ("S", "M", "L")
_TIER_RANK = {"S": 1, "M": 2, "L": 3}

_PROFILES: Dict[str, Dict[str, Any]] = {
    "S": {
        "tier": "S",
        "label_zh": "S 试玩/内测",
        "ccu_target": 1_000,
        "peak_rps": 50,
        "avg_rps": 15,
        "min_api_replicas": 1,
        "redis_required": False,
        "recommend": {
            "api": "单节点 Portal-BaaS，4～8 vCPU / 8～16GB；Waitress threads≥8",
            "postgres": "单实例 4～8 vCPU / 16～32GB（可用本机 Docker PG）",
            "redis": "可选；建议开发也配 REDIS_URL 以便限流一致",
            "compose_hint": "docker-compose.baas.yml",
            "env": {
                "BAAS_WORKERS": "1",
                "BAAS_PG_MAXCONN": "16",
                "REDIS_URL": "",
            },
        },
        "gates": {
            "contract": {"required": True},
            "load": {
                "virtual_users": 50,
                "duration_sec": 30,
                "min_success_rps": 40,
                "success_ratio_min": 0.95,
                "p99_ms_max": 500,
            },
            "load_smoke": {
                "virtual_users": 8,
                "duration_sec": 5,
                "min_success_rps": 5,
                "success_ratio_min": 0.90,
                "p99_ms_max": 3000,
            },
        },
    },
    "M": {
        "tier": "M",
        "label_zh": "M 正式小中型",
        "ccu_target": 10_000,
        "peak_rps": 500,
        "avg_rps": 80,
        "min_api_replicas": 2,
        "redis_required": True,
        "recommend": {
            "api": "≥2 API 副本，每节点 8 vCPU / 16GB；前置 Nginx/LB",
            "postgres": "主库 8～16 vCPU / 32～64GB + 连接池（BAAS_PG_POOL）",
            "redis": "必填 REDIS_URL；≥2GB 主从即可起步",
            "compose_hint": "docker-compose.baas.scale.yml",
            "env": {
                "BAAS_WORKERS": "4",
                "BAAS_PG_MAXCONN": "32",
                "REDIS_URL": "redis://127.0.0.1:6379/0",
            },
        },
        "gates": {
            "contract": {"required": True},
            "load": {
                "virtual_users": 200,
                "duration_sec": 60,
                "min_success_rps": 400,
                "success_ratio_min": 0.95,
                "p99_ms_max": 800,
            },
            "load_smoke": {
                "virtual_users": 12,
                "duration_sec": 6,
                "min_success_rps": 8,
                "success_ratio_min": 0.90,
                "p99_ms_max": 3000,
            },
        },
    },
    "L": {
        "tier": "L",
        "label_zh": "L 大型（≤10 万 CCU）",
        "ccu_target": 100_000,
        "peak_rps": 5_000,
        "avg_rps": 800,
        "min_api_replicas": 8,
        "redis_required": True,
        "recommend": {
            "api": "8～16 × (8～16 vCPU / 16～32GB)，前置 Nginx/LB，多可用区",
            "postgres": "主 16～32 vCPU / 64～128GB + 只读 1～2；PgBouncer 控连接",
            "redis": "≥8GB 主从或集群；限流/会话走 Redis",
            "compose_hint": "生产编排（非本机 compose）；见 baas_scale_profiles.md#l",
            "env": {
                "BAAS_WORKERS": "8",
                "BAAS_PG_MAXCONN": "64",
                "REDIS_URL": "redis://redis-cluster:6379/0",
            },
        },
        "gates": {
            "contract": {"required": True},
            "load": {
                "virtual_users": 1000,
                "duration_sec": 120,
                "min_success_rps": 4000,
                "success_ratio_min": 0.95,
                "p99_ms_max": 1000,
            },
            "load_smoke": {
                "virtual_users": 80,
                "duration_sec": 15,
                "min_success_rps": 40,
                "success_ratio_min": 0.95,
                "p99_ms_max": 1200,
            },
        },
    },
}

# Business mix for load qualify (must not be /health-only).
LOAD_PATH_WEIGHTS: List[Tuple[str, float]] = [
    ("bootstrap", 0.20),
    ("time", 0.20),
    ("remote_config", 0.15),
    ("mail", 0.15),
    ("telemetry", 0.20),
    ("guest", 0.10),
]


def normalize_tier(raw: Any) -> str:
    tier = str(raw or "").strip().upper()
    return tier if tier in _PROFILES else ""


def require_tier(raw: Any) -> str:
    tier = normalize_tier(raw)
    if not tier:
        raise ValueError("请选择规模档位 S / M / L")
    return tier


def list_tiers() -> List[Dict[str, Any]]:
    return [dict(get_profile(t)) for t in TIERS]


def get_profile(tier: str) -> Dict[str, Any]:
    key = require_tier(tier)
    import copy

    return copy.deepcopy(_PROFILES[key])


def recommend_env(tier: str) -> Dict[str, Any]:
    profile = get_profile(tier)
    rec = dict(profile.get("recommend") or {})
    return {
        "tier": profile["tier"],
        "ccu_target": profile["ccu_target"],
        "env": dict((rec.get("env") or {})),
        "compose_hint": rec.get("compose_hint") or "",
        "redis_required": bool(profile.get("redis_required")),
        "min_api_replicas": int(profile.get("min_api_replicas") or 1),
        "api": rec.get("api") or "",
        "postgres": rec.get("postgres") or "",
        "redis": rec.get("redis") or "",
    }


def tier_rank(tier: str) -> int:
    return int(_TIER_RANK.get(normalize_tier(tier) or "", 0))


def can_upgrade(current: str, target: str) -> bool:
    return tier_rank(target) > tier_rank(current) > 0


def get_load_targets(tier: str, *, smoke: bool = False, fixture: bool = False) -> Dict[str, Any]:
    profile = get_profile(tier)
    gates = profile.get("gates") or {}
    if fixture:
        # Pytest-only short targets (still multi-path business mix).
        return {
            "virtual_users": 4,
            "duration_sec": 2,
            "min_success_rps": 1,
            "success_ratio_min": 0.8,
            "p99_ms_max": 5000,
            "mode": "fixture",
        }
    key = "load_smoke" if smoke else "load"
    row = dict(gates.get(key) or gates.get("load") or {})
    row["mode"] = "smoke" if smoke else "full"
    return row


def public_summary(tier: str) -> Dict[str, Any]:
    p = get_profile(tier)
    return {
        "tier": p["tier"],
        "label_zh": p["label_zh"],
        "ccu_target": p["ccu_target"],
        "peak_rps": p["peak_rps"],
        "min_api_replicas": p["min_api_replicas"],
        "redis_required": p["redis_required"],
        "recommend": p["recommend"],
    }


def project_capacity_tier(project: Optional[Dict[str, Any]]) -> str:
    if not isinstance(project, dict):
        return ""
    return normalize_tier(project.get("capacity_tier"))
