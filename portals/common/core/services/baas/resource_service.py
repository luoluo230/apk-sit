"""Project-defined exchanges. Only server configuration determines resource deltas."""
import json
import re
import secrets

from models.db import get_cursor
from repositories import baas_wallets as wallets
from services.baas.helpers import _now_iso
from services.baas.service_crud import feature_enabled, get_feature_config

_KEY = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,95}")


def _amounts(value, initial):
    if not isinstance(value, dict) or any(k not in initial or type(v) is not int or not 0 < v < 2**63
                                          for k, v in value.items()):
        raise ValueError("资源规则配置无效")


def validate_actions(actions, initial, outputs=()):
    allowed = set(initial).union(outputs)
    if any(not isinstance(k, str) or not _KEY.fullmatch(k) for k in allowed):
        raise ValueError("资源标识无效")
    for action, rule in actions.items():
        if not isinstance(action, str) or not _KEY.fullmatch(action) or not isinstance(rule, dict):
            raise ValueError("项目未开放此操作")
        cost, grant, limit = rule.get("cost", {}), rule.get("grant", {}), rule.get("limit", 0)
        if type(limit) is not int or not 0 <= limit < 2**31 or (not cost and not limit):
            raise ValueError("无消耗操作必须限次")
        _amounts(cost, initial)
        _amounts(grant, allowed)
        for field in ("shop", "pool", "guard"):
            if field in rule and (not isinstance(rule[field], str) or not _KEY.fullmatch(rule[field])):
                raise ValueError("目录标识无效")
        if "shop" in rule and ("pool" in rule or not grant):
            raise ValueError("商品必须配置交付资源")
        if "pool" not in rule:
            if "outcomes" in rule:
                raise ValueError("随机奖励必须指定池")
            continue
        rows = rule.get("outcomes")
        if grant or not isinstance(rows, list) or not rows:
            raise ValueError("奖池必须提供候选结果")
        total = 0
        for row in rows:
            if not isinstance(row, dict) or type(row.get("weight")) is not int or row["weight"] <= 0 or not row.get("grant"):
                raise ValueError("候选结果或权重无效")
            _amounts(row["grant"], allowed)
            total += row["weight"]
        if total >= 2**31:
            raise ValueError("权重超出范围")


def _resolve(rule):
    if "pool" not in rule:
        return rule.get("grant", {})
    rows = rule["outcomes"]
    ticket = secrets.randbelow(sum(row["weight"] for row in rows))
    for row in rows:
        ticket -= row["weight"]
        if ticket < 0:
            return row["grant"]
    raise ValueError("候选结果无效")


def resources(service, player, *, action=None, request_id=None):
    if not feature_enabled(service, "economy"):
        raise ValueError("经济模块未启用")
    config = get_feature_config(service, "economy")
    initial = {c["id"]: c.get("initial", 0) for c in config.get("currencies", [])}
    pools = feature_enabled(service, "gacha")
    actions = {key: rule for key, rule in config.get("actions", {}).items() if pools or "pool" not in rule}
    outputs = config.get("outputs", [])
    validate_actions(actions, initial, outputs)
    catalog = {key: {k: rule[k] for k in ("shop", "pool", "name", "cost", "grant", "limit") if k in rule}
               for key, rule in actions.items()}
    receipt = {"spent": {}, "awarded": {}}
    if any(not _KEY.fullmatch(k) or type(v) is not int or v < 0 for k, v in initial.items()):
        raise ValueError("资源配置无效")
    now = _now_iso()
    from services.baas.projects import storage_player
    replayed = False
    with get_cursor() as cur:
        if action is not None:
            if not all(isinstance(k, str) and _KEY.fullmatch(k) for k in (action, request_id)):
                raise ValueError("操作或请求标识无效")
            cur.execute("UPDATE baas_players SET player_id=player_id WHERE service_id=? AND player_id=?",
                        (service, player))
        owner = storage_player(service, player)
        if action is not None:
            prior = cur.execute("SELECT action,receipt_json FROM baas_resource_actions WHERE service_id=? AND player_id=? "
                                "AND request_id=?", (service, owner, request_id)).fetchone()
            if prior and prior["action"] != action:
                raise ValueError("请求标识已用于其他操作")
            replayed = bool(prior)
            if replayed:
                if not prior["receipt_json"]:
                    raise ValueError("历史请求不可重复结算")
                receipt = json.loads(prior["receipt_json"])
        for resource, opening in initial.items():
            cur.execute("INSERT INTO baas_wallets(service_id,player_id,currency_id,balance,updated_at) "
                        "VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING", (service, owner, resource, opening, now))
        if action is not None and not replayed:
            rule = actions.get(action)
            if rule is None:
                raise ValueError("项目未开放此操作")
            if "guard" in rule:
                from services.baas.projects import authorize
                authorize(cur, service, player, rule["guard"])
            cost, limit = rule.get("cost", {}), rule.get("limit", 0)
            if limit:
                used = cur.execute("SELECT COUNT(*) AS n FROM baas_resource_actions WHERE service_id=? "
                                   "AND player_id=? AND action=?", (service, owner, action)).fetchone()["n"]
                if used >= limit:
                    raise ValueError("已达操作次数上限")
            for key, value in cost.items():
                if wallets.debit(cur, service, player, key, value, now, owner=owner) is None:
                    raise ValueError("余额不足")
            awarded = _resolve(rule)
            for key, value in awarded.items():
                if key in outputs:
                    from services.baas.projects import deliver
                    deliver(cur, service, player, key, value)
                    continue
                if int(wallets.get(cur, service, player, key, owner=owner)["balance"]) + value >= 2**63:
                    raise ValueError("资源余额超出范围")
                wallets.adjust(cur, service, player, key, value, now, owner=owner)
            receipt = {"spent": cost, "awarded": awarded}
            cur.execute("INSERT INTO baas_resource_actions(service_id, player_id, request_id, action, receipt_json) "
                        "VALUES(?,?,?,?,?)", (service, owner, request_id, action, json.dumps(receipt)))
        balances = {r["currency_id"]: int(r["balance"]) for r in wallets.list_rows(cur, service, player, owner=owner)
                    if r["currency_id"] in initial}
    return dict(balances=balances, actions=catalog, replayed=replayed, **receipt)


def grant_rewards(cur, service_id, player_id, rewards, *, strict=True):
    """Resolve resource types only from this service's project configuration."""
    from services.baas.projects import pack
    if pack(service_id) == "afk":
        from services.baas.afk.afk_reward_grants import grant_rewards as afk_grant
        return afk_grant(cur, service_id, player_id, rewards, strict=strict)
    from services.baas import inventory_service
    currencies = {c["id"] for c in get_feature_config(service_id, "economy").get("currencies", [])}
    items = {i["id"] for i in get_feature_config(service_id, "inventory").get("item_defs", [])}
    result = []
    for key, amount in rewards.items():
        if type(amount) is not int or amount < 1 or (key in currencies) == (key in items):
            raise ValueError("奖励未定义或类型不明确")
        if key in currencies and feature_enabled(service_id, "economy"):
            wallets.adjust(cur, service_id, player_id, key, amount, _now_iso())
            result.append(dict(type="currency", currency_id=key, amount=amount))
        elif key in items and feature_enabled(service_id, "inventory"):
            row = inventory_service.grant_item(cur, service_id, player_id, key, quantity=amount)
            if row["granted"] != amount:
                raise ValueError("道具库存不足")
            result.append(dict(type="item", item_id=key, quantity=amount))
        else:
            raise ValueError("项目未启用奖励模块")
    return result


def grant_attachments(cur, service_id, player_id, attachments):
    amounts = {}
    for row in attachments or []:
        if not isinstance(row, dict):
            raise ValueError("奖励格式无效")
        if row.get("type") == "currency":
            key, value = row.get("currency_id"), row.get("amount")
        elif row.get("type") in ("item", "material", "equipment") or "item_key" in row:
            key = row.get("item_id") or row.get("item_def_id") or row.get("key") or row.get("item_key")
            value = row.get("quantity", row.get("count", row.get("amount")))
        elif len(row) == 1:
            key, value = next(iter(row.items()))
        else:
            raise ValueError("奖励必须指定项目资源及数量")
        if not isinstance(key, str) or not key or type(value) is not int or value <= 0:
            raise ValueError("奖励资源或数量无效")
        amounts[key] = amounts.get(key, 0) + value
    return grant_rewards(cur, service_id, player_id, amounts) if amounts else []
