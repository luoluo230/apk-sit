#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Postgres compose + schema init + pytest gate (P0-02 Step 6)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
CORE = os.path.join(ROOT, "portals", "common", "core")
COMPOSE = os.path.join(ROOT, "docker-compose.postgres-test.yml")
PG_URL = "postgresql://apk_site:apk_site_dev@127.0.0.1:5433/apk_site"


def _run(cmd: list[str], cwd: str | None = None, env: dict | None = None) -> int:
    print("+", " ".join(cmd))
    merged = os.environ.copy()
    if env:
        merged.update(env)
    try:
        return subprocess.call(cmd, cwd=cwd or ROOT, env=merged)
    except FileNotFoundError:
        return 127


def main() -> int:
    if os.getenv("SKIP_POSTGRES_COMPOSE") == "1":
        print("PostgreSQL verification disabled; no PostgreSQL evidence")
        return 2

    compose = ["docker", "compose", "-p", f"portal-test-{os.getpid()}", "-f", COMPOSE]
    pg_env = {"DATABASE_URL": PG_URL, "USE_SQLITE": "false", "P7_TEST_POSTGRES": "1"}
    try:
        if _run([*compose, "up", "-d", "--wait"]):
            print("PostgreSQL unavailable; SQLite cannot substitute for this gate")
            return 2
        if _run([sys.executable, "-c", "from models.db import init_db; init_db()"], CORE, pg_env):
            return 1
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "apk_site.db")
            seed = ("import sys,config; config.DATA_DIR=sys.argv[1]; "
                    "from models import db_sqlite; db_sqlite.init_db(); db_sqlite.reset_db_connection(close_all=True)")
            if _run([sys.executable, "-c", seed, tmp], CORE, {"DATABASE_URL": "sqlite://", "USE_SQLITE": "true"}):
                return 1
            if _run([sys.executable, "scripts/migrate_sqlite_to_postgres.py", "--sqlite", source, "--dry-run"], CORE, pg_env):
                return 1
        if _run([sys.executable, "-m", "pytest", "-q", "tests/test_project_storage_contract.py"], CORE, pg_env):
            return 1
        if _run([sys.executable, "-X", "utf8", "scripts/portal_pg_workers.py"], CORE, pg_env):
            return 1
    finally:
        cleanup = _run([*compose, "down", "--volumes"])
    if cleanup:
        return cleanup
    print("postgres_compose_pytest_gate PASS (postgresql backend)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
