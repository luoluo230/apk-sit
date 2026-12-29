"""BaaS wallets. Callers can share one transaction with their grant or order."""
from contextlib import contextmanager

from models.db import get_cursor, init_db


def get(cur, service, player, currency):
    return cur.execute(
        "SELECT * FROM baas_wallets WHERE service_id=? AND player_id=? AND currency_id=?",
        (service, player, currency),
    ).fetchone()


def list_rows(cur, service, player):
    return cur.execute(
        "SELECT currency_id, balance, updated_at FROM baas_wallets WHERE service_id=? AND player_id=?",
        (service, player),
    ).fetchall()


def balances(service, player, currencies, now):
    init_db()
    with get_cursor() as cur:
        existing = {row["currency_id"] for row in list_rows(cur, service, player)}
        for currency, initial in currencies:
            if currency and currency not in existing:
                cur.execute(
                    "INSERT INTO baas_wallets (service_id, player_id, currency_id, balance, updated_at) "
                    "VALUES (?,?,?,?,?) ON CONFLICT(service_id, player_id, currency_id) DO NOTHING",
                    (service, player, currency, initial, now),
                )
        return {row["currency_id"]: int(row["balance"]) for row in list_rows(cur, service, player)}


def adjust(cur, service, player, currency, delta, now):
    # Administrative reductions clamp to zero. Purchases always use debit().
    row = cur.execute(
        "INSERT INTO baas_wallets (service_id, player_id, currency_id, balance, updated_at) "
        "VALUES (?,?,?,?,?) ON CONFLICT(service_id, player_id, currency_id) DO UPDATE SET "
        "balance=CASE WHEN baas_wallets.balance+? < 0 THEN 0 ELSE baas_wallets.balance+? END, "
        "updated_at=excluded.updated_at RETURNING balance",
        (service, player, currency, max(0, delta), now, delta, delta),
    ).fetchone()
    return int(row["balance"])


def debit(cur, service, player, currency, cost, now):
    if cost <= 0:
        raise ValueError("扣款金额必须为正数")
    row = cur.execute(
        "UPDATE baas_wallets SET balance=balance-?, updated_at=? "
        "WHERE service_id=? AND player_id=? AND currency_id=? AND balance>=? RETURNING balance",
        (cost, now, service, player, currency, cost),
    ).fetchone()
    return int(row["balance"]) if row else None


def purchase(service, player, product, currency, price, limit, order_id, now):
    with checkout(service, player, product, currency, price, limit, order_id, now):
        pass


@contextmanager
def checkout(service, player, product, currency, price, limit, order_id, now):
    if price < 0:
        raise ValueError("商品价格不能为负数")
    init_db()
    with get_cursor() as cur:
        # Serialize purchases for this wallet before checking per-player limits.
        cur.execute(
            "INSERT INTO baas_wallets (service_id,player_id,currency_id,balance,updated_at) "
            "VALUES (?,?,?,0,?) ON CONFLICT(service_id,player_id,currency_id) DO UPDATE SET "
            "updated_at=excluded.updated_at", (service, player, currency, now),
        )
        if limit > 0:
            bought = cur.execute(
                "SELECT COUNT(*) AS cnt FROM baas_shop_orders WHERE service_id=? AND player_id=? AND product_id=?",
                (service, player, product),
            ).fetchone()
            if int(bought["cnt"]) >= limit:
                raise ValueError("已达限购次数")
        if price and debit(cur, service, player, currency, price, now) is None:
            raise ValueError("余额不足")
        yield cur
        cur.execute(
            "INSERT INTO baas_shop_orders (order_id, service_id, player_id, product_id, price, currency_id, created_at) "
            "VALUES (?,?,?,?,?,?,?)", (order_id, service, player, product, price, currency, now),
        )
