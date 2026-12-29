# -*- coding: utf-8 -*-
"""SQLite and PostgreSQL must apply the same migration ids and table names."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQLITE = ROOT / "models" / "db_sqlite.py"
POSTGRES = ROOT / "models" / "db_postgres.py"
SHARED = [ROOT / "models" / filename for filename in ("baas_migrations.py", "baas_gameplay_schema.py")]
MIGRATIONS = [ROOT / "models" / f"migrate_baas_{name}.py" for name in ("core", "gameplay")]


def _migration_ids(path: Path) -> set:
    text = path.read_text(encoding="utf-8")
    return set(re.findall(r"_migration_applied\(conn,\s*['\"]([^'\"]+)", text))


def _tables(*paths: Path) -> set:
    found = set()
    for path in paths:
        text = path.read_text(encoding="utf-8")
        found.update(re.findall(r"CREATE TABLE IF NOT EXISTS\s+(\w+)", text, re.I))
    return found


def test_migration_ids_match():
    sqlite_ids = _migration_ids(SQLITE)
    postgres_ids = _migration_ids(POSTGRES)
    assert sqlite_ids == postgres_ids
    for backend in (SQLITE, POSTGRES):
        source = backend.read_text("utf8")
        calls = [source.index(f"{module.stem}.apply(conn,") for module in MIGRATIONS]
        assert calls == sorted(calls)
    common = [_migration_ids(module) for module in MIGRATIONS]
    assert not common[0].intersection(common[1])
    assert len(set.union(*common)) >= 20


def test_table_names_match():
    sqlite_tables = _tables(SQLITE, *SHARED, *MIGRATIONS)
    postgres_tables = _tables(POSTGRES, *SHARED, *MIGRATIONS)
    assert sqlite_tables == postgres_tables


def test_upgrade_old_database_then_reopen(tmp_path, monkeypatch):
    import os
    import pytest
    from urllib.parse import urlsplit
    from models.baas_migrations import BAAS_SERVICES_V1_SQL

    pg = os.environ.get("P7_LEGACY_REHEARSAL") == "1"
    if pg:
        url = urlsplit(os.environ["DATABASE_URL"])
        assert url.hostname == "127.0.0.1" and url.path == "/legacy_rehearsal_db"
        from models import db_postgres as db
    else:
        from models import db_sqlite as db
        monkeypatch.setattr(db, "DATA_DIR", str(tmp_path))
        monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "old.sqlite"))
    db.reset_db_connection(close_all=True)
    try:
        conn = db._get_conn()
        conn.executescript("""
            CREATE TABLE schema_migrations(name TEXT PRIMARY KEY, applied_at TEXT NOT NULL);
            INSERT INTO schema_migrations VALUES ('baas_services_v1','old');
            CREATE TABLE baas_leaderboard_scores(
                service_id TEXT, board_id TEXT, player_id TEXT, display_name TEXT, score REAL, updated_at TEXT
            );
            INSERT INTO baas_leaderboard_scores VALUES ('s','daily','p','name',42,NULL);
        """)
        conn.executescript(BAAS_SERVICES_V1_SQL)
        conn.execute("INSERT INTO baas_gift_redemptions VALUES ('s','p','gift','[1]','old')")
        conn.execute(
            "INSERT INTO baas_players(player_id, service_id, auth_provider, profile_json, created_at, updated_at) "
            "VALUES ('p','s','password',?,'old','old')", ('{"guest_installation_id":"legacy"}',),
        )
        conn.commit()
        with pytest.raises(Exception, match="(?i)not.null"):
            db.init_db()
        db.reset_db_connection(close_all=True)
        conn = db._get_conn()
        assert conn.execute("SELECT score FROM baas_leaderboard_scores").fetchone()[0] == 42
        assert not conn.execute("PRAGMA table_info(baas_leaderboard_scores_v2)").fetchall()
        conn.execute("UPDATE baas_leaderboard_scores SET updated_at='old' WHERE player_id='p'")
        conn.commit()
    finally:
        db.reset_db_connection(close_all=True)
    snapshots = []
    for _ in range(2):
        try:
            db.init_db()
            with db.get_cursor() as cur:
                def rows(sql):
                    return [tuple(row) for row in cur.execute(sql).fetchall()]

                snapshots.append(rows("SELECT name, applied_at FROM schema_migrations ORDER BY name"))
                assert rows("SELECT redemption_id, rewards_json FROM baas_gift_redemptions") == [("s:p:gift", "[1]")]
                assert rows("SELECT player_id, alias_value FROM baas_player_identity_aliases") == [("p", "legacy")]
                assert rows("SELECT player_id, period_key, score FROM baas_leaderboard_scores") == [("p", "", 42)]
                if not pg:
                    assert rows("PRAGMA integrity_check") == [("ok",)]
        finally:
            db.reset_db_connection(close_all=True)
    assert len(snapshots[0]) >= 22 and snapshots[0] == snapshots[1]
