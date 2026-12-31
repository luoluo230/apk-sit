"""BaaS wallets. Callers can share one transaction with their grant or order."""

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
