"""Rehearse migration and recovery on a new loopback-only PostgreSQL cluster.

No caller-supplied database URL or source data is used. Run as a non-root user.
"""
from contextlib import contextmanager, closing
from pathlib import Path
import argparse
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

# Compare the business columns, including non-ASCII fields, without generated defaults.
ROWS = {
    "projects": (("project_id", "payload", "updated_at"), ("demo", '{"name":"岚屿"}', "2026-12-29")),
    "project_versions": (("version_id", "project_id", "payload", "updated_at"),
                         ("demo::1", "demo", '{"version_code":"1"}', "2026-12-29")),
    "release_orders": (("release_order_id", "project_id", "env_key", "channel_id", "platform", "version_id",
                        "version_name", "version_code", "status", "created_at", "updated_at"),
                       ("order", "demo", "testing", "1001", "android", "demo::1", "1.0.0", "1",
                        "verified", "2026-12-29", "2026-12-29")),
    "release_order_events": (("id", "release_order_id", "event_type", "created_at"),
                             (1, "order", "verified", "2026-12-29")),
    "baas_players": (("player_id", "service_id", "display_name", "created_at", "updated_at"),
                     ("player", "svc", "测试玩家", "2026-12-29", "2026-12-29")),
    "baas_wallets": (("service_id", "player_id", "currency_id", "balance", "updated_at"),
                     ("svc", "player", "gold", 123, "2026-12-29")),
}


def run(*cmd, env=None):
    proc = subprocess.run(cmd, cwd=CORE, env=env, timeout=180, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL if cmd[-1] == "start" else subprocess.PIPE,
                          stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode or cmd[0] == sys.executable:
        print((proc.stdout or b"").decode("utf8", errors="replace"), flush=True)
    proc.check_returncode()


@contextmanager
def cluster(root, binaries):
    if os.name == "nt":
        # initdb drops the administrator token; grant only the current account access.
        account = subprocess.check_output(["whoami"], text=True).strip()
        run("icacls", root, "/grant", f"{account}:(OI)(CI)F")
    data = root / "cluster"
    password = secrets.token_hex(24)
    pw = root / "initial-password"
    pw.write_text(password + "\n", encoding="ascii")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    run(binaries / "initdb", "-D", data, "-U", "p7", "-A", "scram-sha-256",
        "--pwfile", pw, "--encoding", "UTF8", "--locale", "C")
    pw.unlink()
    ctl = binaries / "pg_ctl"
    options = f"-h 127.0.0.1 -p {port}"
    if os.name != "nt":
        options += f" -k '{root}'"
    run(ctl, "-D", data, "-l", root / "postgres.log", "-o", options, "-w", "start")
    try:
        env = dict(os.environ, PGHOST="127.0.0.1", PGPORT=str(port), PGUSER="p7", PGPASSWORD=password)
        for name in ("source_db", "restored_db", "legacy_rehearsal_db"):
            run(binaries / "createdb", name, env=env)
        yield f"postgresql://p7:{password}@127.0.0.1:{port}/", env
    finally:
        run(ctl, "-D", data, "-m", "fast", "-w", "stop")


def prepare_sqlite(root):
    import config
    config.DATA_DIR = str(root)
    from models import db_sqlite

    db_sqlite.init_db()
    with db_sqlite.get_cursor() as cur:
        for table, (columns, values) in ROWS.items():
            markers = ",".join("?" for _ in columns)
            cur.execute(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({markers})", values)
    db_sqlite.reset_db_connection(close_all=True)
    from scripts.data_archive import create_archive, restore_archive

    archive = root / "backup.zip"
    create_archive(root, archive)
    restore_archive(archive, root / "restored")
    copy = root / "restored" / "apk_site.db"
    with closing(sqlite3.connect(copy)) as dst:
        verify(dst.cursor())
    return str(copy)


def verify(cur):
    for table, (columns, expected) in ROWS.items():
        cur.execute(f"SELECT {','.join(columns)} FROM {table}")
        if cur.fetchall() != [expected]:
            raise RuntimeError(f"Unexpected rows in {table}")


def check_postgres(url):
    import psycopg2
    with closing(psycopg2.connect(url)) as conn, conn.cursor() as cur:
        verify(cur)
        cur.execute("UPDATE baas_wallets SET balance=0 WHERE player_id='player'")
        cur.execute("INSERT INTO release_order_events (release_order_id,event_type,created_at) "
                    "VALUES ('order','rollback','2026-12-29') RETURNING id")
        if cur.fetchone()[0] <= 1:
            raise RuntimeError("Invalid next event ID")
        conn.rollback()
        verify(cur)


def rehearse(root, binaries):
    from scripts.migrate_sqlite_to_postgres import apply_postgres

    for key in list(os.environ):
        if key.startswith("PG"):
            os.environ.pop(key)
    os.environ.update(DATABASE_URL="sqlite://", USE_SQLITE="true", P7_TEST_POSTGRES="0")
    suite = [sys.executable, "-X", "utf8", "-m", "pytest", "tests/test_project_storage_contract.py",
             "tests/test_schema_parity.py", "-q", "--tb=short"]
    run(*suite)
    run(sys.executable, "-X", "utf8", "scripts/portal_pg_workers.py", "--sqlite")
    source = prepare_sqlite(root)
    with cluster(root, binaries) as (prefix, env):
        url = prefix + "source_db"
        os.environ.update(DATABASE_URL=url, USE_SQLITE="false")
        result = apply_postgres(url, source)
        if any(table not in result["migrated_tables"] for table in ROWS):
            raise RuntimeError("Missing migrated business table")
        check_postgres(url)
        dump = root / "source.dump"
        run(binaries / "pg_dump", "-Fc", "-f", dump, "source_db", env=env)
        run(binaries / "pg_restore", "--exit-on-error", "-d", "restored_db", dump, env=env)
        check_postgres(prefix + "restored_db")
        pg_test = dict(env, DATABASE_URL=prefix + "restored_db", USE_SQLITE="false", P7_TEST_POSTGRES="1")
        run(*(arg for arg in suite if arg != "tests/test_schema_parity.py"), env=pg_test)
        run(*(arg for arg in suite if arg != "tests/test_project_storage_contract.py"),
            env=dict(pg_test, P7_LEGACY_REHEARSAL="1", DATABASE_URL=prefix + "legacy_rehearsal_db"))
        run(sys.executable, "-X", "utf8", "scripts/portal_pg_workers.py", env=pg_test)
        from models import db_postgres
        db_postgres.reset_db_connection(close_all=True)
    print(json.dumps({"tables_verified": list(ROWS), "sqlite_restore": True,
                      "postgres_migration": True, "postgres_restore": True, "rollback": True}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="portal-restore-") as directory:
        rehearse(Path(directory), args.pg_bin.resolve())
