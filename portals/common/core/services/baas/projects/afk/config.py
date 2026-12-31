from typing import Any, Dict


def feature_configs() -> Dict[str, Dict[str, Any]]:
    configs = {
        "login": {
            "guest_login_enabled": True,
            "password_login_enabled": True,
            "token_ttl_hours": 168,
        },
        "announce": {"audience": "all"},
        "mail": {"max_inbox": 100, "expire_days": 30},
        "cloudsave": {"max_keys_per_player": 32, "max_value_bytes": 65536},
        "remote_config": {},
        "telemetry": {
            "max_batch": 50,
            "funnel_stage_id": "1-1",
            "goals": [
                {"metric_key": "d1_retention", "target": 0.35, "warn_ratio": 0.85},
                {"metric_key": "pay_rate", "target": 0.03, "warn_ratio": 0.7},
                {"metric_key": "heat_pve", "target": 0.5, "warn_ratio": 0.8},
                {"metric_key": "heat_idle", "target": 0.4, "warn_ratio": 0.8},
                {"metric_key": "heat_gacha", "target": 0.25, "warn_ratio": 0.75},
            ],
        },
        "leaderboard": {
            "boards": [
                {
                    "id": "default",
                    "name": "默认榜",
                    "metric": "score",
                    "sort": "desc",
                    "update_policy": "best",
                    "period": "none",
                    "season_id": "",
                    "limit": 100,
                    "scope": "service",
                },
                {
                    "id": "guild_war:gw_s1",
                    "name": "公会战跨服榜",
                    "metric": "score",
                    "sort": "desc",
                    "update_policy": "best",
                    "period": "season",
                    "season_id": "gw_s1",
                    "limit": 100,
                    "scope": "cross_server",
                },
            ],
        },
        "economy": {
            "currencies": [
                {"id": "gold", "name": "金币", "initial": 1000},
                {"id": "diamond", "name": "钻石", "initial": 200},
            ],
            "products": [],
        },
        "achievement": {"definitions": []},
        "gift": {"packs": [], "codes": []},
        "guild": {
            "max_members": 50,
            "create_cost": 0,
            "active_season": {"season_id": "gw_s1", "name": "公会战 S1", "max_guilds": 64},
        },
        "battlepass": {"season_id": "s1", "levels": 30, "premium_enabled": False},
        "periodic_task": {"daily_tasks": [], "weekly_tasks": []},
        "compliance": {
            "enabled": False,
            "daily_limit_minutes": 120,
            "curfew_start": "22:00",
            "curfew_end": "08:00",
            "require_real_name": False,
        },
        "pve": {
            "stamina_max": 120,
            "stamina_recover_seconds": 360,
            "heroes": [
                {"id": 1, "name": "战士", "base_power": 120, "role": "tank"},
                {"id": 2, "name": "法师", "base_power": 150, "role": "dps"},
                {"id": 3, "name": "射手", "base_power": 140, "role": "dps"},
                {"id": 11, "name": "圣骑士", "base_power": 180, "role": "tank"},
                {"id": 12, "name": "牧师", "base_power": 130, "role": "support"},
                {"id": 21, "name": "刺客", "base_power": 160, "role": "dps"},
                {"id": 22, "name": "游侠", "base_power": 155, "role": "dps"},
            ],
            "anti_cheat": {
                "require_checksum": True,
                "require_replay_hash": True,
                "min_duration_ms": 3000,
                "max_duration_ms": 600000,
                "max_power_delta_ratio": 0.35,
            },
            "stages": [
                {"id": "1-1", "chapter": 1, "stage": 1, "name": "第一章-1", "power_required": 100, "stamina_cost": 6, "rewards": {"gold": 100}},
                {"id": "1-2", "chapter": 1, "stage": 2, "name": "第一章-2", "power_required": 250, "stamina_cost": 6, "rewards": {"gold": 120}},
                {"id": "2-1", "chapter": 2, "stage": 1, "name": "第二章-1", "power_required": 400, "stamina_cost": 8, "rewards": {"gold": 200}},
            ],
        },
        "arena": {
            "season_id": "arena_s1",
            "season_name": "第一赛季",
            "daily_attempts": 5,
            "rating_board_id": "arena",
            "win_rating_delta": 15,
            "lose_rating_delta": -10,
            "opponent_count": 3,
            "win_rewards": {"gold": 80},
            "lose_rewards": {"gold": 20},
        },
        "pvp": {"mode": "state_sync", "room_ttl_seconds": 600, "max_players": 2},
        "hero": {
            "max_level": 100,
            "level_cost_gold": 100,
            "duplicate_shards": 10,
            "equipment_slots": ["weapon", "armor"],
            "hero_defs": [
                {"id": 1, "name": "战士", "base_power": 120, "role": "tank"},
                {"id": 2, "name": "法师", "base_power": 150, "role": "dps"},
                {"id": 3, "name": "射手", "base_power": 140, "role": "dps"},
                {"id": 11, "name": "圣骑士", "base_power": 180, "role": "tank", "rare": True},
                {"id": 12, "name": "牧师", "base_power": 130, "role": "support", "rare": True},
            ],
        },
        "gacha": {"pools": []},
        "idle": {
            "max_hours": 12,
            "gold_per_hour": 500,
            "requires_stage_cleared": "1-1",
        },
        "tower": {
            "towers": [{
                "id": "main",
                "name": "试炼之塔",
                "floors": [
                    {"floor": 1, "name": "第1层", "power_required": 80, "rewards": {"gold": 50}},
                    {"floor": 2, "name": "第2层", "power_required": 150, "rewards": {"gold": 80}},
                    {"floor": 3, "name": "第3层", "power_required": 220, "rewards": {"gold": 120, "diamond": 5}},
                ],
            }],
        },
        "iap": {
            "dev_verify_always_ok": True,
            "apple_bundle_id": "",
            "apple_shared_secret": "",
            "apple_sandbox": True,
            "wechat_app_id": "",
            "wechat_mch_id": "",
            "wechat_api_key": "",
            "products": [
                {"id": "com.game.diamond60", "name": "60钻石", "diamond": 60, "price_display": "¥6"},
                {"id": "com.game.diamond300", "name": "300钻石", "diamond": 300, "price_display": "¥30"},
            ],
        },
        "inventory": {
            "item_defs": [
                {"id": "sword_001", "name": "铁剑", "type": "equipment", "slot": "weapon", "stack_limit": 1},
                {"id": "armor_001", "name": "皮甲", "type": "equipment", "slot": "armor", "stack_limit": 1},
                {"id": "potion_hp", "name": "生命药水", "type": "consumable", "stack_limit": 99},
            ],
        },
    }
    configs["project"] = {"pack": "afk"}
    _merge_afk_shared_configs(configs)
    return configs


def _merge_afk_shared_configs(configs: Dict[str, Dict[str, Any]]) -> None:
    try:
        from services.baas.afk.afk_config_loader import afk_feature_configs

        for key, val in afk_feature_configs().items():
            if key not in configs:
                configs[key] = val
                continue
            # 勿整表覆盖：AFK 导出的 iap/inventory 可能不含默认测试商品
            base = dict(configs[key] or {})
            incoming = dict(val or {})
            if key in ("iap", "inventory", "economy"):
                for list_key in ("products", "item_defs", "currencies"):
                    if list_key in base or list_key in incoming:
                        by_id = {}
                        for row in list(base.get(list_key) or []) + list(incoming.get(list_key) or []):
                            rid = str((row or {}).get("id") or "")
                            if rid:
                                by_id[rid] = dict(row)
                        incoming[list_key] = list(by_id.values()) or list(incoming.get(list_key) or base.get(list_key) or [])
                # 保留默认开发验单开关，避免 AFK 导出把测试路径关掉
                keep_dev = bool(base.get("dev_verify_always_ok"))
                base.update(incoming)
                if keep_dev:
                    base["dev_verify_always_ok"] = True
                configs[key] = base
            else:
                configs[key] = val
    except Exception:
        pass
