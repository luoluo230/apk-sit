# -*- coding: utf-8 -*-
"""Shared BaaS DDL and data migrations for SQLite and PostgreSQL backends."""

import json
from datetime import datetime, timezone

BAAS_SERVICES_V1_SQL = """
CREATE TABLE IF NOT EXISTS baas_services (
    service_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    env_key TEXT NOT NULL DEFAULT 'development',
    name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    feature_flags TEXT DEFAULT '{}',
    api_secret_hash TEXT DEFAULT '',
    config_version INTEGER DEFAULT 1,
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_baas_services_project ON baas_services(project_id, env_key);

CREATE TABLE IF NOT EXISTS baas_feature_configs (
    service_id TEXT NOT NULL,
    feature_key TEXT NOT NULL,
    config_json TEXT DEFAULT '{}',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (service_id, feature_key)
);

CREATE TABLE IF NOT EXISTS baas_players (
    player_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    auth_provider TEXT NOT NULL DEFAULT 'guest',
    external_id TEXT NOT NULL DEFAULT '',
    display_name TEXT DEFAULT '',
    profile_json TEXT DEFAULT '{}',
    token TEXT NOT NULL DEFAULT '',
    token_expires_at TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_baas_players_service ON baas_players(service_id, external_id);

CREATE TABLE IF NOT EXISTS baas_player_data (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    data_key TEXT NOT NULL,
    value_json TEXT DEFAULT 'null',
    version INTEGER DEFAULT 1,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (service_id, player_id, data_key)
);

CREATE TABLE IF NOT EXISTS baas_announcements (
    announcement_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    title TEXT DEFAULT '',
    body TEXT DEFAULT '',
    audience TEXT DEFAULT 'all',
    effective_at TEXT DEFAULT '',
    expires_at TEXT DEFAULT '',
    status TEXT DEFAULT 'draft',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS baas_mail_messages (
    mail_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    title TEXT DEFAULT '',
    body TEXT DEFAULT '',
    attachments_json TEXT DEFAULT '[]',
    status TEXT DEFAULT 'unread',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    claimed_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS baas_leaderboard_scores (
    service_id TEXT NOT NULL,
    board_id TEXT NOT NULL,
    period_key TEXT NOT NULL DEFAULT '',
    player_id TEXT NOT NULL,
    display_name TEXT DEFAULT '',
    score REAL DEFAULT 0,
    metric TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (service_id, board_id, period_key, player_id)
);

CREATE TABLE IF NOT EXISTS baas_wallets (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    currency_id TEXT NOT NULL,
    balance INTEGER DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (service_id, player_id, currency_id)
);

CREATE TABLE IF NOT EXISTS baas_shop_orders (
    order_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    price INTEGER DEFAULT 0,
    currency_id TEXT DEFAULT 'gold',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS baas_player_achievements (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    achievement_id TEXT NOT NULL,
    status TEXT DEFAULT 'locked',
    progress INTEGER DEFAULT 0,
    updated_at TEXT NOT NULL,
    claimed_at TEXT DEFAULT '',
    PRIMARY KEY (service_id, player_id, achievement_id)
);

CREATE TABLE IF NOT EXISTS baas_gift_redemptions (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    code TEXT NOT NULL,
    rewards_json TEXT DEFAULT '[]',
    created_at TEXT NOT NULL,
    PRIMARY KEY (service_id, player_id, code)
);

CREATE TABLE IF NOT EXISTS baas_guilds (
    guild_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    name TEXT NOT NULL,
    leader_player_id TEXT NOT NULL,
    member_count INTEGER DEFAULT 1,
    payload_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS baas_guild_members (
    guild_id TEXT NOT NULL,
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    role TEXT DEFAULT 'member',
    joined_at TEXT NOT NULL,
    PRIMARY KEY (service_id, player_id)
);

CREATE TABLE IF NOT EXISTS baas_battlepass_progress (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    season_id TEXT NOT NULL,
    level INTEGER DEFAULT 1,
    xp INTEGER DEFAULT 0,
    premium INTEGER DEFAULT 0,
    claimed_levels_json TEXT DEFAULT '[]',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (service_id, player_id, season_id)
);

CREATE TABLE IF NOT EXISTS baas_periodic_tasks (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    task_type TEXT DEFAULT 'daily',
    progress INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active',
    updated_at TEXT NOT NULL,
    claimed_at TEXT DEFAULT '',
    PRIMARY KEY (service_id, player_id, task_id)
);

CREATE TABLE IF NOT EXISTS baas_compliance_sessions (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    last_heartbeat_at TEXT NOT NULL,
    total_minutes INTEGER DEFAULT 0,
    payload_json TEXT DEFAULT '{}',
    PRIMARY KEY (service_id, player_id)
);

CREATE TABLE IF NOT EXISTS baas_gift_codes (
    service_id TEXT NOT NULL,
    code TEXT NOT NULL,
    rewards_json TEXT DEFAULT '[]',
    max_uses INTEGER DEFAULT 0,
    use_count INTEGER DEFAULT 0,
    expires_at TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (service_id, code)
);

CREATE TABLE IF NOT EXISTS baas_rooms (
    room_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting',
    state_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_baas_rooms_service_status ON baas_rooms(service_id, status);

CREATE TABLE IF NOT EXISTS baas_room_replays (
    replay_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    room_id TEXT NOT NULL DEFAULT '',
    battle_id TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_baas_room_replays_service ON baas_room_replays(service_id, created_at);
"""

BAAS_SERVICES_V2_ALTER_SQL = """
ALTER TABLE baas_services ADD COLUMN description TEXT DEFAULT '';
ALTER TABLE baas_services ADD COLUMN icon_url TEXT DEFAULT '';
ALTER TABLE baas_services ADD COLUMN disabled INTEGER DEFAULT 0;
"""

# A player may upgrade a guest session to a password account without losing the
# anonymous installation identity that is used for automatic resume.  Keep that
# secondary identity normalized and indexed instead of searching profile_json.
BAAS_PLAYER_IDENTITY_ALIASES_V1_SQL = """
CREATE TABLE IF NOT EXISTS baas_player_identity_aliases (
    service_id TEXT NOT NULL,
    alias_type TEXT NOT NULL,
    alias_value TEXT NOT NULL,
    player_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (service_id, alias_type, alias_value)
);
CREATE INDEX IF NOT EXISTS idx_baas_player_identity_aliases_player
    ON baas_player_identity_aliases(service_id, player_id);
"""


def backfill_guest_installation_aliases(conn) -> None:
    """Import aliases created by pre-alias account-binding releases once.

    This is a schema-migration operation, never part of the login request.  A
    malformed historical profile is skipped so it cannot block database upgrade.
    """
    rows = conn.execute(
        "SELECT service_id, player_id, profile_json FROM baas_players "
        "WHERE auth_provider='password'"
    ).fetchall()
    now = datetime.now(timezone.utc).isoformat()
    aliases = []
    for row in rows:
        try:
            profile = json.loads(str(row["profile_json"] or "{}"))
        except (TypeError, ValueError):
            continue
        alias = str(profile.get("guest_installation_id") or "").strip()
        if alias:
            aliases.append((str(row["service_id"]), alias, str(row["player_id"]), now, now))
    if aliases:
        conn.executemany(
            """
            INSERT INTO baas_player_identity_aliases (
                service_id, alias_type, alias_value, player_id, created_at, updated_at
            ) VALUES (?, 'guest_installation', ?, ?, ?, ?)
            ON CONFLICT(service_id, alias_type, alias_value) DO NOTHING
            """,
            aliases,
        )


BAAS_AFK_RELIC_V1_SQL = """
CREATE TABLE IF NOT EXISTS baas_afk_artifacts (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    artifact_id TEXT NOT NULL,
    level INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (service_id, player_id, artifact_id)
);
CREATE TABLE IF NOT EXISTS baas_afk_rune_inscriptions (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    slot TEXT NOT NULL,
    socket_index INTEGER NOT NULL,
    rune_id TEXT NOT NULL,
    rune_quality INTEGER NOT NULL DEFAULT 3,
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (service_id, player_id, slot, socket_index)
);
"""


BAAS_DUNGEON_TIER_V1_SQL = """
CREATE TABLE IF NOT EXISTS baas_dungeon_tier (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    dungeon_id TEXT NOT NULL,
    tier INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (service_id, player_id, dungeon_id)
);
"""

BAAS_REALMS_V1_SQL = """
CREATE TABLE IF NOT EXISTS baas_realms (
    realm_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new',
    open_at TEXT NOT NULL DEFAULT '',
    target_merge_realm_id TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_baas_realms_service ON baas_realms(service_id, status);

CREATE TABLE IF NOT EXISTS baas_player_realm (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    realm_id TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (service_id, player_id)
);
CREATE INDEX IF NOT EXISTS idx_baas_player_realm ON baas_player_realm(service_id, realm_id);

CREATE TABLE IF NOT EXISTS baas_realm_merge_jobs (
    job_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    source_realm_id TEXT NOT NULL,
    target_realm_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    finished_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS baas_nodes (
    node_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL DEFAULT '',
    host TEXT NOT NULL DEFAULT '',
    port INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'online',
    last_heartbeat TEXT NOT NULL DEFAULT '',
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_baas_nodes_service ON baas_nodes(service_id, status);
"""

# 区服客户端入口（逻辑区可挂入口 host:port；非强制独立进程）
BAAS_REALMS_V2_SQL = """
-- applied via ALTER in sqlite/postgres migrators when columns missing
"""

# 区服容量上限 + 在线 presence（ALTER + CREATE 在 migrator）
BAAS_REALMS_V3_SQL = """
CREATE TABLE IF NOT EXISTS baas_player_presence (
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    realm_id TEXT NOT NULL DEFAULT '',
    last_seen TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (service_id, player_id)
);
CREATE INDEX IF NOT EXISTS idx_baas_player_presence_realm
    ON baas_player_presence(service_id, realm_id, last_seen);
"""

BAAS_OPS_INFRA_V1_SQL = """
CREATE TABLE IF NOT EXISTS baas_remote_configs (
    service_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1,
    payload_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT '',
    updated_by TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS baas_telemetry_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_id TEXT NOT NULL,
    player_id TEXT NOT NULL DEFAULT '',
    realm_id TEXT NOT NULL DEFAULT '',
    event_name TEXT NOT NULL,
    props_json TEXT NOT NULL DEFAULT '{}',
    client_ts TEXT NOT NULL DEFAULT '',
    server_ts TEXT NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'client'
);
CREATE INDEX IF NOT EXISTS idx_baas_telemetry_service_ts
    ON baas_telemetry_events(service_id, server_ts);
CREATE INDEX IF NOT EXISTS idx_baas_telemetry_event
    ON baas_telemetry_events(service_id, event_name);
"""

BAAS_TELEMETRY_COCKPIT_V1_SQL = """
CREATE TABLE IF NOT EXISTS baas_telemetry_daily (
    service_id TEXT NOT NULL,
    day TEXT NOT NULL,
    metric_key TEXT NOT NULL,
    value REAL NOT NULL DEFAULT 0,
    dims_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (service_id, day, metric_key)
);
CREATE TABLE IF NOT EXISTS baas_telemetry_player_day (
    service_id TEXT NOT NULL,
    day TEXT NOT NULL,
    player_id TEXT NOT NULL,
    first_seen INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (service_id, day, player_id)
);
CREATE INDEX IF NOT EXISTS idx_baas_telemetry_player_day_svc
    ON baas_telemetry_player_day(service_id, day);
"""
