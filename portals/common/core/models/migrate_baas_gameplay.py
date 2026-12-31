"""Ordered baas gameplay migrations shared by both database adapters."""


def apply(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_business_receipts_v1"):
        conn.execute("""CREATE TABLE IF NOT EXISTS baas_business_receipts (
            service_id TEXT NOT NULL, kind TEXT NOT NULL, reference TEXT NOT NULL,
            player_id TEXT NOT NULL, PRIMARY KEY(service_id,kind,reference))""")
        _mark_migration(conn, "baas_business_receipts_v1")
    if not _migration_applied(conn, "baas_resource_actions_v1"):
        conn.execute("""CREATE TABLE IF NOT EXISTS baas_resource_actions (
            service_id TEXT NOT NULL, player_id TEXT NOT NULL, request_id TEXT NOT NULL,
            action TEXT NOT NULL, PRIMARY KEY(service_id,player_id,request_id))""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_baas_actions ON baas_resource_actions(service_id,player_id,action)")
        _mark_migration(conn, "baas_resource_actions_v1")
    if not _migration_applied(conn, "baas_resource_actions_v2"):
        conn.execute("ALTER TABLE baas_resource_actions ADD COLUMN receipt_json TEXT")
        _mark_migration(conn, "baas_resource_actions_v2")
    _afk(conn, _migration_applied, _mark_migration)
    _phase_two(conn, _migration_applied, _mark_migration)
    _growth(conn, _migration_applied, _mark_migration)
    _realms(conn, _migration_applied, _mark_migration)
    _operations(conn, _migration_applied, _mark_migration)
    _leaderboard(conn, _migration_applied, _mark_migration)


def _afk(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_afk_pack_v1"):
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS baas_player_heroes (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                hero_id INTEGER NOT NULL,
                level INTEGER NOT NULL DEFAULT 1,
                exp INTEGER NOT NULL DEFAULT 0,
                equipment_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, player_id, hero_id)
            );
            CREATE TABLE IF NOT EXISTS baas_gacha_state (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                pool_id TEXT NOT NULL,
                pity_counter INTEGER NOT NULL DEFAULT 0,
                total_pulls INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, player_id, pool_id)
            );
            CREATE TABLE IF NOT EXISTS baas_gacha_pulls (
                pull_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                pool_id TEXT NOT NULL,
                result_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_baas_gacha_pulls_player
                ON baas_gacha_pulls(service_id, player_id, created_at);
            CREATE TABLE IF NOT EXISTS baas_idle_state (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                last_claim_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, player_id)
            );
            CREATE TABLE IF NOT EXISTS baas_tower_progress (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                tower_id TEXT NOT NULL,
                floor INTEGER NOT NULL DEFAULT 0,
                best_stars INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, player_id, tower_id)
            );
            CREATE TABLE IF NOT EXISTS baas_iap_orders (
                order_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT '',
                receipt_hash TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                rewards_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT '',
                verified_at TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_baas_iap_orders_player
                ON baas_iap_orders(service_id, player_id, status);
            """
        )
        _mark_migration(conn, "baas_afk_pack_v1")


def _phase_two(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_phase2_v1"):
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS baas_player_inventory (
                item_uid TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                item_def_id TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                meta_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_baas_player_inventory_player
                ON baas_player_inventory(service_id, player_id, item_def_id);
            CREATE TABLE IF NOT EXISTS baas_guild_war_entries (
                service_id TEXT NOT NULL,
                season_id TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                total_score INTEGER NOT NULL DEFAULT 0,
                battles_won INTEGER NOT NULL DEFAULT 0,
                battles_lost INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, season_id, guild_id)
            );
            CREATE TABLE IF NOT EXISTS baas_guild_war_matches (
                match_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                season_id TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                win INTEGER NOT NULL DEFAULT 0,
                score_delta INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_baas_guild_war_matches_guild
                ON baas_guild_war_matches(service_id, season_id, guild_id, created_at);
            """
        )
        _mark_migration(conn, "baas_phase2_v1")


def _growth(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_afk_growth_v1"):
        hero_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_player_heroes)").fetchall()}
        if hero_cols and "star" not in hero_cols:
            conn.execute("ALTER TABLE baas_player_heroes ADD COLUMN star INTEGER NOT NULL DEFAULT 1")
        if hero_cols and "shards" not in hero_cols:
            conn.execute("ALTER TABLE baas_player_heroes ADD COLUMN shards INTEGER NOT NULL DEFAULT 0")
        if hero_cols and "talent_points" not in hero_cols:
            conn.execute("ALTER TABLE baas_player_heroes ADD COLUMN talent_points INTEGER NOT NULL DEFAULT 0")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS baas_player_equipment (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                slot TEXT NOT NULL,
                quality INTEGER NOT NULL DEFAULT 3,
                enhance_level INTEGER NOT NULL DEFAULT 0,
                refine_level INTEGER NOT NULL DEFAULT 0,
                awaken INTEGER NOT NULL DEFAULT 0,
                gem_count INTEGER NOT NULL DEFAULT 0,
                affix_seed INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, player_id, slot)
            );
            CREATE TABLE IF NOT EXISTS baas_dungeon_daily (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                dungeon_id TEXT NOT NULL,
                run_date TEXT NOT NULL,
                run_count INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, player_id, dungeon_id, run_date)
            );
            CREATE TABLE IF NOT EXISTS baas_afk_solo_tower (
                service_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                floor INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (service_id, player_id)
            );
            """
        )
        _mark_migration(conn, "baas_afk_growth_v1")
    if not _migration_applied(conn, "baas_afk_relic_v1"):
        from models.baas_gameplay_schema import BAAS_AFK_RELIC_V1_SQL

        conn.executescript(BAAS_AFK_RELIC_V1_SQL)
        _mark_migration(conn, "baas_afk_relic_v1")
    if not _migration_applied(conn, "baas_dungeon_tier_v1"):
        from models.baas_gameplay_schema import BAAS_DUNGEON_TIER_V1_SQL

        conn.executescript(BAAS_DUNGEON_TIER_V1_SQL)
        _mark_migration(conn, "baas_dungeon_tier_v1")


def _realms(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_realms_v1"):
        from models.baas_gameplay_schema import BAAS_REALMS_V1_SQL

        conn.executescript(BAAS_REALMS_V1_SQL)
        _mark_migration(conn, "baas_realms_v1")
    if not _migration_applied(conn, "baas_realms_v2"):
        realm_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_realms)").fetchall()}
        if realm_cols:
            if "entry_host" not in realm_cols:
                conn.execute("ALTER TABLE baas_realms ADD COLUMN entry_host TEXT DEFAULT ''")
            if "entry_port" not in realm_cols:
                conn.execute("ALTER TABLE baas_realms ADD COLUMN entry_port INTEGER DEFAULT 0")
            if "remark" not in realm_cols:
                conn.execute("ALTER TABLE baas_realms ADD COLUMN remark TEXT DEFAULT ''")
        _mark_migration(conn, "baas_realms_v2")
    if not _migration_applied(conn, "baas_realms_v3"):
        from models.baas_gameplay_schema import BAAS_REALMS_V3_SQL

        realm_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_realms)").fetchall()}
        if realm_cols:
            if "max_registrations" not in realm_cols:
                conn.execute("ALTER TABLE baas_realms ADD COLUMN max_registrations INTEGER DEFAULT 0")
            if "max_online" not in realm_cols:
                conn.execute("ALTER TABLE baas_realms ADD COLUMN max_online INTEGER DEFAULT 0")
        conn.executescript(BAAS_REALMS_V3_SQL)
        _mark_migration(conn, "baas_realms_v3")


def _operations(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_ops_infra_v1"):
        from models.baas_gameplay_schema import BAAS_OPS_INFRA_V1_SQL

        cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_services)").fetchall()}
        if "ops_settings_json" not in cols:
            conn.execute("ALTER TABLE baas_services ADD COLUMN ops_settings_json TEXT DEFAULT '{}'")
        conn.executescript(BAAS_OPS_INFRA_V1_SQL)
        _mark_migration(conn, "baas_ops_infra_v1")
    if not _migration_applied(conn, "baas_telemetry_cockpit_v1"):
        from models.baas_gameplay_schema import BAAS_TELEMETRY_COCKPIT_V1_SQL

        tel_cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_telemetry_events)").fetchall()}
        if tel_cols and "source" not in tel_cols:
            conn.execute("ALTER TABLE baas_telemetry_events ADD COLUMN source TEXT DEFAULT 'client'")
        conn.executescript(BAAS_TELEMETRY_COCKPIT_V1_SQL)
        _mark_migration(conn, "baas_telemetry_cockpit_v1")


def _leaderboard(conn, _migration_applied, _mark_migration):
    if not _migration_applied(conn, "baas_leaderboard_period_v1"):
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(baas_leaderboard_scores)").fetchall()}
        if cols and "period_key" not in cols:
            # Keep the copy and rename atomic even on adapters that commit each execute.
            import sqlite3
            script = """
                CREATE TABLE baas_leaderboard_scores_v2 (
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
                INSERT INTO baas_leaderboard_scores_v2 (
                    service_id, board_id, period_key, player_id, display_name, score, metric, updated_at
                )
                SELECT service_id, board_id, '', player_id, display_name, score, '', updated_at
                FROM baas_leaderboard_scores;
                DROP TABLE baas_leaderboard_scores;
                ALTER TABLE baas_leaderboard_scores_v2 RENAME TO baas_leaderboard_scores;
            """
            if isinstance(conn, sqlite3.Connection):
                script = "BEGIN IMMEDIATE;\n" + script + "\nCOMMIT;"
            try:
                conn.executescript(script)
            except Exception:
                conn.rollback()
                raise
        elif cols and "metric" not in cols:
            conn.execute("ALTER TABLE baas_leaderboard_scores ADD COLUMN metric TEXT DEFAULT ''")
        _mark_migration(conn, "baas_leaderboard_period_v1")
