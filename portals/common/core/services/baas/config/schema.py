# -*- coding: utf-8 -*-
"""Allowed fields / enums for BaaS feature_configs (depth A)."""

from __future__ import annotations

from typing import Any, Dict, List, Set

SORT_VALUES = frozenset({"asc", "desc"})
UPDATE_POLICY_VALUES = frozenset({"latest", "best", "sum"})
PERIOD_VALUES = frozenset({"none", "daily", "weekly", "season"})
SCOPE_VALUES = frozenset({"service", "cross_server"})
METRIC_PRESETS = frozenset({"score", "gold", "level", "power", "custom"})

# feature_key -> top-level allowed keys (extra keys stripped on validate)
FEATURE_TOP_KEYS: Dict[str, Set[str]] = {
    "login": {"guest_login_enabled", "password_login_enabled", "token_ttl_hours"},
    "announce": {"audience"},
    "mail": {"max_inbox", "expire_days"},
    "cloudsave": {"max_keys_per_player", "max_value_bytes"},
    "remote_config": {"entries"},
    "telemetry": {"max_batch", "goals", "funnel_stage_id"},
    "leaderboard": {"boards"},
    "economy": {"currencies", "products", "actions", "ad_rewards"},
    "achievement": {"definitions"},
    "gift": {"packs", "codes"},
    "guild": {"max_members", "create_cost", "active_season"},
    "battlepass": {"season_id", "levels", "premium_enabled", "level_rewards"},
    "periodic_task": {"daily_tasks", "weekly_tasks"},
    "compliance": {
        "enabled",
        "daily_limit_minutes",
        "curfew_start",
        "curfew_end",
        "require_real_name",
    },
    "pve": {"stamina_max", "stamina_recover_seconds", "heroes", "anti_cheat", "stages"},
    "arena": {
        "season_id",
        "season_name",
        "daily_attempts",
        "rating_board_id",
        "win_rating_delta",
        "lose_rating_delta",
        "opponent_count",
        "win_rewards",
        "lose_rewards",
    },
    "hero": {
        "max_level",
        "star_max",
        "base_heroes",
        "hero_defs",
        "level_cost_gold",
        "duplicate_shards",
        "equipment_slots",
    },
        "inventory": {"max_slots", "stack_default", "item_defs"},
        "gacha": {"pools"},
        "idle": {"max_hours", "gold_per_hour", "exp_per_hour", "requires_stage_cleared"},
        "tower": {"towers"},
        "iap": {
            "products",
            "dev_verify_always_ok",
            "apple_shared_secret",
            "apple_bundle_id",
            "apple_sandbox",
            "wechat_app_id",
            "wechat_mch_id",
            "wechat_api_key",
        },
        "pvp": {"mode", "room_ttl_seconds", "max_players"},
}

# Keep passthrough keys aligned with registry defaults (battle features).

BOARD_KEYS = frozenset(
    {"id", "name", "metric", "sort", "update_policy", "period", "season_id", "limit", "scope"}
)


def default_board() -> Dict[str, Any]:
    return {
        "id": "default",
        "name": "默认榜",
        "metric": "score",
        "sort": "desc",
        "update_policy": "best",
        "period": "none",
        "season_id": "",
        "limit": 100,
        "scope": "service",
    }


def list_field_specs() -> Dict[str, List[str]]:
    """UI hints: which config keys are list editors."""
    return {
        "leaderboard": ["boards"],
        "economy": ["currencies", "products"],
        "achievement": ["definitions"],
        "gift": ["packs", "codes"],
        "battlepass": ["level_rewards"],
        "periodic_task": ["daily_tasks", "weekly_tasks"],
        "pve": ["heroes", "stages"],
        "gacha": ["pools"],
        "tower": ["towers"],
        "iap": ["products"],
        "remote_config": ["entries"],
        "hero": ["base_heroes", "hero_defs"],
        "inventory": ["item_defs"],
    }
