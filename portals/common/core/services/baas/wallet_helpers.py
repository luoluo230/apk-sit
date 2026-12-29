# -*- coding: utf-8 -*-
"""BaaS 钱包读写辅助（供抽卡、挂机、IAP 等模块复用）。"""

from __future__ import annotations

from repositories import baas_wallets as wallets_repo
from services.baas.helpers import _now_iso


def get_balance(cur, service_id: str, player_id: str, currency_id: str) -> int:
    row = wallets_repo.get(cur, service_id, player_id, currency_id)
    return int(row["balance"] or 0) if row else 0


def credit_wallet(cur, service_id: str, player_id: str, currency_id: str, amount: int) -> int:
    cid = str(currency_id or "gold").strip() or "gold"
    delta = int(amount or 0)
    if delta <= 0:
        return get_balance(cur, service_id, player_id, cid)
    return wallets_repo.adjust(cur, service_id, player_id, cid, delta, _now_iso())


def debit_wallet(cur, service_id: str, player_id: str, currency_id: str, amount: int) -> int:
    cid = str(currency_id or "gold").strip() or "gold"
    cost = int(amount or 0)
    if cost <= 0:
        return get_balance(cur, service_id, player_id, cid)
    balance = wallets_repo.debit(cur, service_id, player_id, cid, cost, _now_iso())
    if balance is None:
        raise ValueError("余额不足")
    return balance
