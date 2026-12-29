"""Ordered baas core migrations shared by both database adapters."""


def apply(conn, _migration_applied, _mark_migration):
    _services(conn, _migration_applied, _mark_migration)
    _gifts(conn, _migration_applied, _mark_migration)
    _identity(conn, _migration_applied, _mark_migration)
    _rooms(conn, _migration_applied, _mark_migration)
    _arena(conn, _migration_applied, _mark_migration)


def _services(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_services_v1"):
        from models.baas_migrations import BAAS_SERVICES_V1_SQL

        conn.executescript(BAAS_SERVICES_V1_SQL)
        _mark_migration(conn, "baas_services_v1")


def _gifts(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_gm_v1"):
        conn.executescript(
            """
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
            """
        )
        _mark_migration(conn, "baas_gm_v1")
    if not _migration_applied(conn, "baas_gm_v2"):
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS baas_player_bans (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                reason TEXT DEFAULT '',
                expires_at TEXT DEFAULT '',
                created_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                PRIMARY KEY (service_id, player_id)
            );
            CREATE TABLE IF NOT EXISTS baas_ip_bans (
                service_id TEXT NOT NULL,
                ip_pattern TEXT NOT NULL,
                reason TEXT DEFAULT '',
                expires_at TEXT DEFAULT '',
                created_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                PRIMARY KEY (service_id, ip_pattern)
            );
            CREATE TABLE IF NOT EXISTS baas_activities (
                activity_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                title TEXT DEFAULT '',
                activity_type TEXT DEFAULT 'event',
                starts_at TEXT DEFAULT '',
                ends_at TEXT DEFAULT '',
                gates_json TEXT DEFAULT '{}',
                payload_json TEXT DEFAULT '{}',
                status TEXT DEFAULT 'draft',
                created_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        gift_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_gift_codes)").fetchall()}
        if "code_type" not in gift_cols:
            conn.execute("ALTER TABLE baas_gift_codes ADD COLUMN code_type TEXT DEFAULT 'shared'")
        if "per_player_limit" not in gift_cols:
            conn.execute("ALTER TABLE baas_gift_codes ADD COLUMN per_player_limit INTEGER DEFAULT 1")
        if "assigned_player_id" not in gift_cols:
            conn.execute("ALTER TABLE baas_gift_codes ADD COLUMN assigned_player_id TEXT DEFAULT ''")
        if "meta_json" not in gift_cols:
            conn.execute("ALTER TABLE baas_gift_codes ADD COLUMN meta_json TEXT DEFAULT '{}'")
        ann_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_announcements)").fetchall()}
        if "display_type" not in ann_cols:
            conn.execute("ALTER TABLE baas_announcements ADD COLUMN display_type TEXT DEFAULT 'login'")
        if "priority" not in ann_cols:
            conn.execute("ALTER TABLE baas_announcements ADD COLUMN priority INTEGER DEFAULT 0")
        mail_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_mail_messages)").fetchall()}
        if "body_links_json" not in mail_cols:
            conn.execute("ALTER TABLE baas_mail_messages ADD COLUMN body_links_json TEXT DEFAULT '[]'")
        _mark_migration(conn, "baas_gm_v2")
    if not _migration_applied(conn, "baas_gift_redemptions_v3"):
        red_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_gift_redemptions)").fetchall()}
        if red_cols and "redemption_id" not in red_cols:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS baas_gift_redemptions_v2 (
                    redemption_id TEXT PRIMARY KEY,
                    service_id TEXT NOT NULL,
                    player_id TEXT NOT NULL,
                    code TEXT NOT NULL,
                    rewards_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_baas_gift_redemptions_lookup
                    ON baas_gift_redemptions_v2(service_id, player_id, code);
                INSERT OR IGNORE INTO baas_gift_redemptions_v2 (
                    redemption_id, service_id, player_id, code, rewards_json, created_at
                )
                SELECT service_id || ':' || player_id || ':' || code, service_id, player_id, code, rewards_json, created_at
                FROM baas_gift_redemptions;
                DROP TABLE baas_gift_redemptions;
                ALTER TABLE baas_gift_redemptions_v2 RENAME TO baas_gift_redemptions;
                """
            )
        _mark_migration(conn, "baas_gift_redemptions_v3")


def _identity(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_services_v2"):
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_services)").fetchall()}
        if "description" not in cols:
            conn.execute("ALTER TABLE baas_services ADD COLUMN description TEXT DEFAULT ''")
        if "icon_url" not in cols:
            conn.execute("ALTER TABLE baas_services ADD COLUMN icon_url TEXT DEFAULT ''")
        if "disabled" not in cols:
            conn.execute("ALTER TABLE baas_services ADD COLUMN disabled INTEGER DEFAULT 0")
        _mark_migration(conn, "baas_services_v2")
    if not _migration_applied(conn, "baas_player_identity_aliases_v1"):
        from models.baas_migrations import (
            BAAS_PLAYER_IDENTITY_ALIASES_V1_SQL,
            backfill_guest_installation_aliases,
        )

        conn.executescript(BAAS_PLAYER_IDENTITY_ALIASES_V1_SQL)
        backfill_guest_installation_aliases(conn)
        _mark_migration(conn, "baas_player_identity_aliases_v1")


def _rooms(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_rooms_v1"):
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS baas_rooms (
                room_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'waiting',
                state_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_baas_rooms_service_status
                ON baas_rooms(service_id, status);
            CREATE TABLE IF NOT EXISTS baas_room_replays (
                replay_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                room_id TEXT NOT NULL DEFAULT '',
                battle_id TEXT NOT NULL DEFAULT '',
                payload_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_baas_room_replays_service
                ON baas_room_replays(service_id, created_at);
            """
        )
        _mark_migration(conn, "baas_rooms_v1")


def _arena(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_pve_arena_v1"):
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS baas_battles (
                battle_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                battle_type TEXT NOT NULL DEFAULT 'pve',
                stage_id TEXT NOT NULL DEFAULT '',
                defender_id TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                seed INTEGER NOT NULL DEFAULT 0,
                team_json TEXT NOT NULL DEFAULT '{}',
                result_json TEXT NOT NULL DEFAULT '{}',
                started_at TEXT NOT NULL,
                settled_at TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_baas_battles_player
                ON baas_battles(service_id, player_id, status);
            CREATE TABLE IF NOT EXISTS baas_chapter_progress (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                stage_id TEXT NOT NULL,
                stars INTEGER NOT NULL DEFAULT 0,
                best_time_ms INTEGER NOT NULL DEFAULT 0,
                cleared INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (service_id, player_id, stage_id)
            );
            CREATE TABLE IF NOT EXISTS baas_player_snapshots (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                snapshot_type TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                power INTEGER NOT NULL DEFAULT 0,
                display_name TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (service_id, player_id, snapshot_type)
            );
            CREATE TABLE IF NOT EXISTS baas_arena_ratings (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                rating INTEGER NOT NULL DEFAULT 1000,
                wins INTEGER NOT NULL DEFAULT 0,
                losses INTEGER NOT NULL DEFAULT 0,
                daily_attempts_used INTEGER NOT NULL DEFAULT 0,
                daily_reset_date TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (service_id, player_id)
            );
            """
        )
        _mark_migration(conn, "baas_pve_arena_v1")
    if not _migration_applied(conn, "baas_pve_arena_v2"):
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_battles)").fetchall()}
        if cols and "replay_hash" not in cols:
            conn.execute("ALTER TABLE baas_battles ADD COLUMN replay_hash TEXT NOT NULL DEFAULT ''")
        _mark_migration(conn, "baas_pve_arena_v2")
