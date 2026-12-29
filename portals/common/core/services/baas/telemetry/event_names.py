# -*- coding: utf-8 -*-
"""Frozen event dictionary (P4-04 + P4-06 ads/feature_step)."""

from __future__ import annotations

from typing import Dict, FrozenSet

# name -> allowed sources
EVENT_CATALOG: Dict[str, FrozenSet[str]] = {
    "login_success": frozenset({"server"}),
    "session_start": frozenset({"server"}),
    "qualify_ping": frozenset({"client"}),
    "load_ping": frozenset({"client"}),
    "app_open": frozenset({"client"}),
    "tutorial_step": frozenset({"client"}),
    "tutorial_complete": frozenset({"client", "server"}),
    "stage_enter": frozenset({"server"}),
    "stage_clear": frozenset({"server"}),
    "stage_fail": frozenset({"server"}),
    "idle_claim": frozenset({"server"}),
    "gacha_pull": frozenset({"server"}),
    "arena_battle": frozenset({"server"}),
    "tower_clear": frozenset({"server"}),
    "task_claim": frozenset({"server"}),
    "battlepass_claim": frozenset({"server"}),
    "shop_purchase": frozenset({"server"}),
    "iap_delivered": frozenset({"server"}),
    "iap_fail": frozenset({"server"}),
    "gift_redeem": frozenset({"server"}),
    "ui_open": frozenset({"client"}),
    "load_fail": frozenset({"client"}),
    # P4-06：功能内步骤（props.feature_key + props.step）
    "feature_step": frozenset({"client", "server"}),
    # P4-06：广告（props.ad_type / feature_key / revenue）
    "ad_show": frozenset({"client", "server"}),
    "ad_impression": frozenset({"client", "server"}),  # 归一为 show
    "ad_complete": frozenset({"client", "server"}),
    "ad_skip": frozenset({"client", "server"}),
    "ad_click": frozenset({"client", "server"}),
    "ad_revenue": frozenset({"client", "server"}),
}

SERVER_EVENTS = frozenset(n for n, src in EVENT_CATALOG.items() if "server" in src)
CLIENT_EVENTS = frozenset(n for n, src in EVENT_CATALOG.items() if "client" in src)

# KPI / heat metric keys used by cockpit + goals
METRIC_KEYS = frozenset(
    {
        "dau",
        "new_users",
        "d1_retention",
        "payers",
        "pay_rate",
        "arpu",
        "heat_pve",
        "heat_idle",
        "heat_gacha",
        "heat_arena",
        "heat_tower",
        "heat_task",
        "heat_battlepass",
        "funnel_drop_max",
        "ad_show",
        "ad_complete",
        "ad_skip",
        "ad_click",
        "ad_users",
        "ad_avg_per_user",
        "ad_complete_rate",
        "ad_skip_rate",
        "ad_revenue_index",
    }
)

DEFAULT_GOALS = [
    {"metric_key": "d1_retention", "target": 0.35, "warn_ratio": 0.85},
    {"metric_key": "pay_rate", "target": 0.03, "warn_ratio": 0.7},
    {"metric_key": "heat_pve", "target": 0.5, "warn_ratio": 0.8},
    {"metric_key": "heat_idle", "target": 0.4, "warn_ratio": 0.8},
    {"metric_key": "heat_gacha", "target": 0.25, "warn_ratio": 0.75},
]


def is_known_event(name: str) -> bool:
    return str(name or "").strip() in EVENT_CATALOG


def is_client_event(name: str) -> bool:
    return str(name or "").strip() in CLIENT_EVENTS


def source_allowed(name: str, source: str) -> bool:
    allowed = EVENT_CATALOG.get(str(name or "").strip())
    if not allowed:
        return False
    return str(source or "").strip().lower() in allowed
