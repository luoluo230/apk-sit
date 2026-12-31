"""Project-defined exchanges. Only server configuration determines resource deltas."""
import re

from models.db import get_cursor
from repositories import baas_wallets as wallets
from services.baas.helpers import _now_iso
from services.baas.service_crud import feature_enabled, get_feature_config

_KEY = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,95}")


def validate_actions(actions, initial):
    for action, rule in actions.items():
        if not _KEY.fullmatch(action):
            raise ValueError("操作标识无效")
        if not isinstance(rule, dict):
            raise ValueError("项目未开放此操作")
        cost, grant, limit = rule.get("cost", {}), rule.get("grant", {}), rule.get("limit", 0)
        if type(limit) is not int or limit < 0 or (not cost and not limit):
            raise ValueError("无消耗操作必须限次")
        for amounts in (cost, grant):
            if not isinstance(amounts, dict) or any(k not in initial or type(v) is not int or v <= 0
                                                    for k, v in amounts.items()):
                raise ValueError("资源规则配置无效")


def resources(service, player, *, action=None, request_id=None):
    if not feature_enabled(service, "economy"):
        raise ValueError("经济模块未启用")
    config = get_feature_config(service, "economy")
    initial = {c["id"]: c.get("initial", 0) for c in config.get("currencies", [])}
    actions = config.get("actions", {})
    if any(not _KEY.fullmatch(k) or type(v) is not int or v < 0 for k, v in initial.items()):
        raise ValueError("资源配置无效")
    now = _now_iso()
    replayed = False
    with get_cursor() as cur:
        if action is not None:
            if not all(isinstance(k, str) and _KEY.fullmatch(k) for k in (action, request_id)):
                raise ValueError("操作或请求标识无效")
            cur.execute("UPDATE baas_players SET player_id=player_id WHERE service_id=? AND player_id=?",
                        (service, player))
            prior = cur.execute("SELECT action FROM baas_resource_actions WHERE service_id=? AND player_id=? "
                                "AND request_id=?", (service, player, request_id)).fetchone()
            if prior and prior["action"] != action:
                raise ValueError("请求标识已用于其他操作")
            replayed = bool(prior)
        for resource, opening in initial.items():
            cur.execute("INSERT INTO baas_wallets(service_id,player_id,currency_id,balance,updated_at) "
                        "VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING", (service, player, resource, opening, now))
        if action is not None and not replayed:
            rule = actions.get(action)
            validate_actions({action: rule}, initial)
            cost, grant, limit = rule.get("cost", {}), rule.get("grant", {}), rule.get("limit", 0)
            if limit:
                used = cur.execute("SELECT COUNT(*) AS n FROM baas_resource_actions WHERE service_id=? "
                                   "AND player_id=? AND action=?", (service, player, action)).fetchone()["n"]
                if used >= limit:
                    raise ValueError("已达操作次数上限")
            for key, value in cost.items():
                if wallets.debit(cur, service, player, key, value, now) is None:
                    raise ValueError("余额不足")
            for key, value in grant.items():
                wallets.adjust(cur, service, player, key, value, now)
            cur.execute("INSERT INTO baas_resource_actions(service_id, player_id, request_id, action) "
                        "VALUES(?,?,?,?)", (service, player, request_id, action))
        balances = {r["currency_id"]: int(r["balance"]) for r in wallets.list_rows(cur, service, player)
                    if r["currency_id"] in initial}
    return dict(balances=balances, actions=actions, replayed=replayed)
