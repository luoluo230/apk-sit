# -*- coding: utf-8 -*-
"""BaaS feature catalog and dependency metadata."""

from __future__ import annotations

from typing import Any, Dict, List

FEATURE_CATALOG: List[Dict[str, Any]] = [
    {"key": "login", "label": "登录配置", "phase": 1, "group": "core", "default_enabled": True},
    {"key": "announce", "label": "公告", "phase": 1, "group": "core", "default_enabled": True},
    {"key": "mail", "label": "邮件", "phase": 1, "group": "core", "default_enabled": True},
    {"key": "cloudsave", "label": "云存档", "phase": 1, "group": "core", "default_enabled": True},
    {"key": "remote_config", "label": "远程配置", "phase": 1, "group": "core", "default_enabled": True},
    {"key": "telemetry", "label": "打点统计", "phase": 1, "group": "core", "default_enabled": True},
    {"key": "leaderboard", "label": "排行榜", "phase": 2, "group": "retention", "default_enabled": False},
    {"key": "economy", "label": "经济系统", "phase": 2, "group": "retention", "default_enabled": False},
    {"key": "achievement", "label": "成就", "phase": 2, "group": "retention", "default_enabled": False},
    {"key": "gift", "label": "礼包", "phase": 2, "group": "retention", "default_enabled": False},
    {"key": "guild", "label": "公会", "phase": 3, "group": "social", "default_enabled": False},
    {"key": "battlepass", "label": "战令", "phase": 3, "group": "social", "default_enabled": False},
    {"key": "periodic_task", "label": "周期任务", "phase": 3, "group": "social", "default_enabled": False},
    {"key": "compliance", "label": "防沉迷", "phase": 4, "group": "compliance", "default_enabled": False},
    {"key": "pve", "label": "PVE 推图战斗", "phase": 1, "group": "battle", "default_enabled": False},
    {"key": "arena", "label": "异步竞技场", "phase": 2, "group": "battle", "default_enabled": False},
    {"key": "hero", "label": "英雄养成", "phase": 1, "group": "battle", "default_enabled": False},
    {"key": "inventory", "label": "背包道具", "phase": 2, "group": "battle", "default_enabled": True},
    {"key": "gacha", "label": "抽卡召唤", "phase": 1, "group": "battle", "default_enabled": False},
    {"key": "idle", "label": "挂机离线收益", "phase": 1, "group": "retention", "default_enabled": False},
    {"key": "tower", "label": "爬塔副本", "phase": 2, "group": "battle", "default_enabled": False},
    {"key": "iap", "label": "应用内购", "phase": 2, "group": "monetization", "default_enabled": False},
    {"key": "pvp", "label": "PVP 实时房间(可选)", "phase": 4, "group": "pvp", "default_enabled": False},
]

FEATURE_KEYS = {row["key"] for row in FEATURE_CATALOG}


def default_feature_flags() -> Dict[str, bool]:
    return {row["key"]: bool(row.get("default_enabled")) for row in FEATURE_CATALOG}


def default_feature_configs() -> Dict[str, Dict[str, Any]]:
    # No gameplay pack or project-issued assets in a new service.
    configs = {key: {} for key in FEATURE_KEYS}
    configs.update({
        "project": {"pack": ""},
        "login": {"guest_login_enabled": True, "password_login_enabled": True, "token_ttl_hours": 168},
        "announce": {"audience": "all"},
        "mail": {"max_inbox": 100, "expire_days": 30},
        "cloudsave": {"max_keys_per_player": 32, "max_value_bytes": 65536},
        "telemetry": {"max_batch": 50, "goals": []},
        "leaderboard": {"boards": []},
        "economy": {"currencies": [], "products": []},
        "achievement": {"definitions": []},
        "gift": {"packs": [], "codes": []},
        "periodic_task": {"daily_tasks": [], "weekly_tasks": []},
        "inventory": {"item_defs": []},
        "gacha": {"pools": []},
        "iap": {"products": [], "dev_verify_always_ok": False},
    })
    return configs


def public_endpoints_for_features(flags: Dict[str, bool]) -> Dict[str, str]:
    base = "/api/baas/v1/{service_id}"
    mapping = {
        "login": f"{base}/auth",
        "announce": f"{base}/announcements",
        "mail": f"{base}/mail",
        "cloudsave": f"{base}/cloudsave",
        "remote_config": f"{base}/remote-config",
        "telemetry": f"{base}/telemetry",
        "leaderboard": f"{base}/leaderboards",
        "economy": f"{base}/shop",
        "achievement": f"{base}/achievements",
        "gift": f"{base}/gifts",
        "guild": f"{base}/guilds",
        "battlepass": f"{base}/battlepass",
        "periodic_task": f"{base}/tasks",
        "compliance": f"{base}/compliance",
        "pve": f"{base}/pve",
        "arena": f"{base}/arena",
        "hero": f"{base}/heroes",
        "inventory": f"{base}/inventory",
        "gacha": f"{base}/gacha",
        "idle": f"{base}/idle",
        "tower": f"{base}/tower",
        "iap": f"{base}/iap",
        "pvp": f"{base}/pvp",
    }
    return {k: v for k, v in mapping.items() if flags.get(k)}


def list_catalog() -> List[Dict[str, Any]]:
    return list(FEATURE_CATALOG)
