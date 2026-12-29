"""Player identity and session persistence, scoped to one BaaS service."""
from contextlib import contextmanager

from models.db import get_cursor, init_db


@contextmanager
def transaction():
    init_db()
    with get_cursor() as cur:
        yield cur


def by_identity(cur, service, provider, external_id):
    return cur.execute(
        "SELECT * FROM baas_players WHERE service_id=? AND auth_provider=? AND external_id=?",
        (service, provider, external_id),
    ).fetchone()


def by_installation(cur, service, installation):
    return cur.execute(
        "SELECT p.* FROM baas_player_identity_aliases a JOIN baas_players p "
        "ON p.service_id=a.service_id AND p.player_id=a.player_id "
        "WHERE a.service_id=? AND a.alias_type='guest_installation' AND a.alias_value=?",
        (service, installation),
    ).fetchone()


def get(cur, service, player):
    return cur.execute(
        "SELECT * FROM baas_players WHERE service_id=? AND player_id=?", (service, player)
    ).fetchone()


def session(cur, service, player, token):
    return cur.execute(
        "SELECT * FROM baas_players WHERE service_id=? AND player_id=? AND token=?", (service, player, token)
    ).fetchone()


def update_profile(cur, service, player, profile, now):
    cur.execute(
        "UPDATE baas_players SET profile_json=?, updated_at=? WHERE service_id=? AND player_id=?",
        (profile, now, service, player),
    )


def bind(cur, service, player, username, name, profile, installation, now):
    cur.execute(
        "UPDATE baas_players SET auth_provider='password', external_id=?, display_name=?, profile_json=?, "
        "updated_at=? WHERE service_id=? AND player_id=?", (username, name, profile, now, service, player),
    )
    if installation:
        cur.execute(
            "INSERT INTO baas_player_identity_aliases "
            "(service_id, alias_type, alias_value, player_id, created_at, updated_at) "
            "VALUES (?, 'guest_installation', ?, ?, ?, ?) "
            "ON CONFLICT(service_id, alias_type, alias_value) DO UPDATE SET "
            "player_id=excluded.player_id, updated_at=excluded.updated_at",
            (service, installation, player, now, now),
        )
    return get(cur, service, player)


def insert(cur, service, player, provider, external_id, name, profile, token, expires, now):
    cur.execute(
        "INSERT INTO baas_players (player_id, service_id, auth_provider, external_id, display_name, "
        "profile_json, token, token_expires_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (player, service, provider, external_id, name, profile, token, expires, now, now),
    )


def rotate_session(cur, row, token, expires, now):
    updated = cur.execute(
        "UPDATE baas_players SET token=?, token_expires_at=?, updated_at=? "
        "WHERE service_id=? AND player_id=? AND token=? RETURNING player_id",
        (token, expires, now, row["service_id"], row["player_id"], row["token"]),
    ).fetchone()
    if updated is None:
        raise ValueError("会话已更新，请重新登录")
