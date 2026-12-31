# -*- coding: utf-8 -*-
"""Validate and normalize feature_configs before Admin save / runtime merge."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

from services.baas.config.schema import (
    BOARD_KEYS,
    FEATURE_TOP_KEYS,
    PERIOD_VALUES,
    SCOPE_VALUES,
    SORT_VALUES,
    UPDATE_POLICY_VALUES,
    default_board,
)
from services.baas.registry import FEATURE_KEYS, default_feature_configs


class ConfigValidationError(ValueError):
    """中文可读的配置校验错误。"""


def _as_dict(value: Any, label: str) -> Dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigValidationError(f"{label}必须是对象")
    return dict(value)


def _as_list(value: Any, label: str) -> List[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ConfigValidationError(f"{label}必须是数组")
    return list(value)


def _bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    return bool(value)


def _int(value: Any, default: int, *, min_v: Optional[int] = None, max_v: Optional[int] = None, label: str = "") -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    if min_v is not None and n < min_v:
        raise ConfigValidationError(f"{label or '数值'}不能小于 {min_v}")
    if max_v is not None and n > max_v:
        raise ConfigValidationError(f"{label or '数值'}不能大于 {max_v}")
    return n


def _str(value: Any, default: str = "") -> str:
    return str(value if value is not None else default).strip()


def _normalize_board(raw: Any, *, index: int) -> Dict[str, Any]:
    row = _as_dict(raw, f"boards[{index}]")
    out = default_board()
    bid = _str(row.get("id"))
    if not bid:
        raise ConfigValidationError(f"排行榜 boards[{index}] 缺少 id")
    out["id"] = bid
    out["name"] = _str(row.get("name"), bid) or bid
    metric = _str(row.get("metric"), "score") or "score"
    out["metric"] = metric
    sort = _str(row.get("sort"), "desc").lower() or "desc"
    if sort not in SORT_VALUES:
        raise ConfigValidationError(f"排行榜 {bid} 的 sort 仅支持 asc/desc")
    out["sort"] = sort
    policy = _str(row.get("update_policy"), "best").lower() or "best"
    if policy not in UPDATE_POLICY_VALUES:
        raise ConfigValidationError(f"排行榜 {bid} 的 update_policy 仅支持 latest/best/sum")
    out["update_policy"] = policy
    period = _str(row.get("period"), "none").lower() or "none"
    if period not in PERIOD_VALUES:
        raise ConfigValidationError(f"排行榜 {bid} 的 period 仅支持 none/daily/weekly/season")
    out["period"] = period
    out["season_id"] = _str(row.get("season_id"))
    if period == "season" and not out["season_id"]:
        raise ConfigValidationError(f"排行榜 {bid} 为 season 周期时必须填写 season_id")
    out["limit"] = _int(row.get("limit"), 100, min_v=1, max_v=500, label=f"排行榜 {bid} limit")
    scope = _str(row.get("scope"), "service").lower() or "service"
    if scope not in SCOPE_VALUES:
        raise ConfigValidationError(f"排行榜 {bid} 的 scope 仅支持 service/cross_server")
    out["scope"] = scope
    # drop unknown keys by only returning known
    return {k: out[k] for k in BOARD_KEYS if k in out}


def _normalize_leaderboard(cfg: Dict[str, Any]) -> Dict[str, Any]:
    boards_raw = _as_list(cfg.get("boards"), "leaderboard.boards")
    boards: List[Dict[str, Any]] = []
    seen = set()
    for i, item in enumerate(boards_raw):
        board = _normalize_board(item, index=i)
        if board["id"] in seen:
            raise ConfigValidationError(f"排行榜 id 重复：{board['id']}")
        seen.add(board["id"])
        boards.append(board)
    return {"boards": boards}


def _normalize_economy(cfg: Dict[str, Any]) -> Dict[str, Any]:
    currencies = []
    for i, row in enumerate(_as_list(cfg.get("currencies"), "economy.currencies")):
        item = _as_dict(row, f"currencies[{i}]")
        cid = _str(item.get("id"))
        if not cid:
            raise ConfigValidationError(f"货币 currencies[{i}] 缺少 id")
        currencies.append(
            {
                "id": cid,
                "name": _str(item.get("name"), cid) or cid,
                "initial": _int(item.get("initial"), 0, min_v=0, label=f"货币 {cid} initial"),
            }
        )
    products = []
    for i, row in enumerate(_as_list(cfg.get("products"), "economy.products")):
        item = _as_dict(row, f"products[{i}]")
        pid = _str(item.get("id"))
        if not pid:
            raise ConfigValidationError(f"商品 products[{i}] 缺少 id")
        products.append(
            {
                "id": pid,
                "name": _str(item.get("name"), pid) or pid,
                "price": _int(item.get("price"), 0, min_v=0, label=f"商品 {pid} price"),
                "currency_id": _str(item.get("currency_id")),
                "rewards": _as_dict(item.get("rewards", {}), "product.rewards"),
                "limit_per_player": _int(item.get("limit_per_player"), 0, min_v=0, label=f"商品 {pid} limit"),
            }
        )
    from services.baas.resource_service import validate_actions
    actions = _as_dict(cfg.get("actions", {}), "economy.actions")
    try:
        validate_actions(actions, {item["id"] for item in currencies})
    except ValueError as exc:
        raise ConfigValidationError(str(exc)) from exc
    result = {"currencies": currencies, "products": products}
    if actions:
        result["actions"] = actions
    if "ad_rewards" in cfg:
        result["ad_rewards"] = _as_dict(cfg["ad_rewards"], "economy.ad_rewards")
    return result


def _normalize_achievement(cfg: Dict[str, Any]) -> Dict[str, Any]:
    defs = []
    for i, row in enumerate(_as_list(cfg.get("definitions"), "achievement.definitions")):
        item = _as_dict(row, f"definitions[{i}]")
        aid = _str(item.get("id"))
        if not aid:
            raise ConfigValidationError(f"成就 definitions[{i}] 缺少 id")
        rewards = item.get("rewards") if isinstance(item.get("rewards"), dict) else {}
        defs.append(
            {
                "id": aid,
                "name": _str(item.get("name"), aid) or aid,
                "target": _int(item.get("target"), 1, min_v=1, label=f"成就 {aid} target"),
                "rewards": dict(rewards),
            }
        )
    return {"definitions": defs}


def _normalize_gift(cfg: Dict[str, Any]) -> Dict[str, Any]:
    packs = []
    for i, row in enumerate(_as_list(cfg.get("packs"), "gift.packs")):
        item = _as_dict(row, f"packs[{i}]")
        pid = _str(item.get("id"))
        if not pid:
            raise ConfigValidationError(f"礼包 packs[{i}] 缺少 id")
        rewards = item.get("rewards") if isinstance(item.get("rewards"), dict) else {}
        packs.append({"id": pid, "name": _str(item.get("name"), pid) or pid, "rewards": dict(rewards)})
    codes = []
    for i, row in enumerate(_as_list(cfg.get("codes"), "gift.codes")):
        item = _as_dict(row, f"codes[{i}]")
        code = _str(item.get("code") or item.get("id"))
        if not code:
            raise ConfigValidationError(f"礼包码 codes[{i}] 缺少 code")
        codes.append(
            {
                "code": code,
                "pack_id": _str(item.get("pack_id")),
                "max_redemptions": _int(item.get("max_redemptions"), 1, min_v=1, label=f"礼包码 {code}"),
                "rewards": dict(item.get("rewards") or {}) if isinstance(item.get("rewards"), dict) else {},
            }
        )
    return {"packs": packs, "codes": codes}


def _normalize_guild(cfg: Dict[str, Any]) -> Dict[str, Any]:
    season = cfg.get("active_season") if isinstance(cfg.get("active_season"), dict) else {}
    return {
        "max_members": _int(cfg.get("max_members"), 50, min_v=1, max_v=500, label="公会人数上限"),
        "create_currency": _str(cfg.get("create_currency")),
        "create_cost": _int(cfg.get("create_cost"), 0, min_v=0, label="创建公会费用"),
        "active_season": {} if not season else {
            "season_id": _str(season.get("season_id"), "gw_s1") or "gw_s1",
            "name": _str(season.get("name"), "公会战"),
            "max_guilds": _int(season.get("max_guilds"), 64, min_v=1, label="赛季公会上限"),
        },
    }


def _normalize_battlepass(cfg: Dict[str, Any]) -> Dict[str, Any]:
    rewards = []
    for i, row in enumerate(_as_list(cfg.get("level_rewards"), "battlepass.level_rewards")):
        item = _as_dict(row, f"level_rewards[{i}]")
        free = item.get("free_rewards") if isinstance(item.get("free_rewards"), dict) else item.get("free")
        prem = item.get("premium_rewards") if isinstance(item.get("premium_rewards"), dict) else item.get("premium")
        rewards.append(
            {
                "level": _int(item.get("level"), i + 1, min_v=1, label="战令等级"),
                "free": dict(free or {}) if isinstance(free, dict) else {},
                "premium": dict(prem or {}) if isinstance(prem, dict) else {},
                "free_rewards": dict(free or {}) if isinstance(free, dict) else {},
                "premium_rewards": dict(prem or {}) if isinstance(prem, dict) else {},
            }
        )
    return {
        "season_id": _str(cfg.get("season_id"), "s1") or "s1",
        "levels": _int(cfg.get("levels"), 30, min_v=1, max_v=200, label="战令层数"),
        "premium_enabled": _bool(cfg.get("premium_enabled"), False),
        "level_rewards": rewards,
    }


def _normalize_tasks(cfg: Dict[str, Any]) -> Dict[str, Any]:
    def _tasks(key: str) -> List[Dict[str, Any]]:
        out = []
        for i, row in enumerate(_as_list(cfg.get(key), f"periodic_task.{key}")):
            item = _as_dict(row, f"{key}[{i}]")
            tid = _str(item.get("id"))
            if not tid:
                raise ConfigValidationError(f"任务 {key}[{i}] 缺少 id")
            rewards = item.get("rewards") if isinstance(item.get("rewards"), dict) else {}
            out.append(
                {
                    "id": tid,
                    "name": _str(item.get("name"), tid) or tid,
                    "target": _int(item.get("target"), 1, min_v=1, label=f"任务 {tid}"),
                    "rewards": dict(rewards),
                }
            )
        return out

    return {"daily_tasks": _tasks("daily_tasks"), "weekly_tasks": _tasks("weekly_tasks")}


def _normalize_compliance(cfg: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "enabled": _bool(cfg.get("enabled"), False),
        "daily_limit_minutes": _int(cfg.get("daily_limit_minutes"), 120, min_v=0, label="每日时长"),
        "curfew_start": _str(cfg.get("curfew_start"), "22:00") or "22:00",
        "curfew_end": _str(cfg.get("curfew_end"), "08:00") or "08:00",
        "require_real_name": _bool(cfg.get("require_real_name"), False),
    }


def _normalize_remote_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    entries = []
    for i, row in enumerate(_as_list(cfg.get("entries"), "remote_config.entries")):
        item = _as_dict(row, f"entries[{i}]")
        key = _str(item.get("key"))
        if not key:
            raise ConfigValidationError(f"远程配置 entries[{i}] 缺少 key")
        entries.append(
            {
                "key": key,
                "value": item.get("value"),
                "value_type": _str(item.get("value_type"), "string") or "string",
            }
        )
    # Also accept flat legacy dict without entries
    if not entries and cfg:
        for k, v in cfg.items():
            if k == "entries":
                continue
            entries.append({"key": str(k), "value": v, "value_type": "auto"})
    return {"entries": entries}


def _normalize_telemetry(cfg: Dict[str, Any]) -> Dict[str, Any]:
    from services.baas.telemetry.event_names import DEFAULT_GOALS, METRIC_KEYS

    goals_out = []
    for i, row in enumerate(_as_list(cfg.get("goals"), "telemetry.goals")):
        item = _as_dict(row, f"goals[{i}]")
        key = _str(item.get("metric_key"))
        if not key:
            raise ConfigValidationError(f"telemetry.goals[{i}] 缺少 metric_key")
        if key not in METRIC_KEYS:
            raise ConfigValidationError(f"未知指标：{key}")
        target = float(item.get("target") if item.get("target") is not None else 0)
        warn = float(item.get("warn_ratio") if item.get("warn_ratio") is not None else 0.8)
        if warn <= 0 or warn > 1:
            raise ConfigValidationError(f"指标 {key} 的 warn_ratio 须在 (0,1]")
        goals_out.append({"metric_key": key, "target": target, "warn_ratio": warn})
    if not goals_out:
        goals_out = [dict(g) for g in DEFAULT_GOALS]
    return {
        "max_batch": _int(cfg.get("max_batch"), 50, min_v=1, max_v=500, label="telemetry.max_batch"),
        "funnel_stage_id": _str(cfg.get("funnel_stage_id"), "1-1") or "1-1",
        "goals": goals_out,
    }


def _normalize_login(cfg: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "guest_login_enabled": _bool(cfg.get("guest_login_enabled"), True),
        "password_login_enabled": _bool(cfg.get("password_login_enabled"), True),
        "token_ttl_hours": _int(cfg.get("token_ttl_hours"), 168, min_v=1, max_v=8760, label="Token TTL"),
    }


def _normalize_mail(cfg: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "max_inbox": _int(cfg.get("max_inbox"), 100, min_v=1, max_v=1000, label="收件箱上限"),
        "expire_days": _int(cfg.get("expire_days"), 30, min_v=1, max_v=3650, label="过期天数"),
    }


def _normalize_cloudsave(cfg: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "max_keys_per_player": _int(cfg.get("max_keys_per_player"), 32, min_v=1, max_v=512, label="Key 上限"),
        "max_value_bytes": _int(cfg.get("max_value_bytes"), 65536, min_v=64, max_v=1048576, label="单值字节"),
    }


def _normalize_announce(cfg: Dict[str, Any]) -> Dict[str, Any]:
    return {"audience": _str(cfg.get("audience"), "all") or "all"}


def _passthrough_known(feature_key: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Keep known top-level keys; shallow-normalize lists of dicts with id when present."""
    allowed = FEATURE_TOP_KEYS.get(feature_key)
    base = default_feature_configs().get(feature_key) or {}
    merged = deepcopy(base)
    merged.update(cfg or {})
    if not allowed:
        return merged
    out: Dict[str, Any] = {}
    for key in allowed:
        if key not in merged:
            continue
        out[key] = merged[key]
    return out


_NORMALIZERS = {
    "login": _normalize_login,
    "announce": _normalize_announce,
    "mail": _normalize_mail,
    "cloudsave": _normalize_cloudsave,
    "remote_config": _normalize_remote_config,
    "telemetry": _normalize_telemetry,
    "leaderboard": _normalize_leaderboard,
    "economy": _normalize_economy,
    "achievement": _normalize_achievement,
    "gift": _normalize_gift,
    "guild": _normalize_guild,
    "battlepass": _normalize_battlepass,
    "periodic_task": _normalize_tasks,
    "compliance": _normalize_compliance,
}


def validate_feature_config(feature_key: str, cfg: Any, *, strict: bool = True) -> Dict[str, Any]:
    """Validate one feature config. Raises ConfigValidationError on hard failures when strict."""
    key = str(feature_key or "").strip()
    if key == "project":
        from services.baas.projects import validate
        try:
            return validate(_as_dict(cfg, key))
        except ValueError as exc:
            raise ConfigValidationError(str(exc)) from exc
    if key not in FEATURE_KEYS:
        if strict:
            raise ConfigValidationError(f"未知功能键：{key}")
        return _as_dict(cfg, key)
    raw = _as_dict(cfg, key)
    try:
        fn = _NORMALIZERS.get(key)
        if fn:
            return fn(raw)
        return _passthrough_known(key, raw)
    except ConfigValidationError:
        raise
    except Exception as exc:
        if strict:
            raise ConfigValidationError(f"{key} 配置无效：{exc}") from exc
        return deepcopy(default_feature_configs().get(key) or {})


def normalize_feature_configs(configs: Any, *, strict: bool = True) -> Dict[str, Dict[str, Any]]:
    """Validate a full feature_configs map."""
    if configs is None:
        return {}
    if not isinstance(configs, dict):
        raise ConfigValidationError("feature_configs 必须是对象")
    out: Dict[str, Dict[str, Any]] = {}
    for key, cfg in configs.items():
        fk = str(key)
        if fk != "project" and fk not in FEATURE_KEYS:
            # AFK / extension packs may inject extra feature_keys; keep opaque.
            if isinstance(cfg, dict):
                out[fk] = dict(cfg)
            elif strict:
                raise ConfigValidationError(f"未知功能键：{fk}")
            continue
        out[fk] = validate_feature_config(fk, cfg, strict=strict)
    return out
