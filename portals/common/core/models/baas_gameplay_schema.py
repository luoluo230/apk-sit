"""Gameplay, realms and telemetry schema shared by both database engines."""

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
