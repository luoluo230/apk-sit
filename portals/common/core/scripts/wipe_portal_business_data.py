# -*- coding: utf-8 -*-
"""Wipe portal business/test data; keep login admin + schema + channel catalog.

Usage (from portals/common/core):
  python scripts/wipe_portal_business_data.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
ROOT = CORE.parents[2]
sys.path.insert(0, str(CORE))
os.chdir(CORE)

from config import DATA_DIR, Config, load_dotenv  # noqa: E402

load_dotenv()

KEEP_TABLES = {
    "schema_migrations",
    "channels",  # global channel catalog
}

ADMIN_USER = {
    "password": "240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9",  # admin123
    "role": "super_admin",
    "created_at": datetime.now().isoformat(),
    "email": "admin@example.com",
    "preferences": {"favorites": {"page_favorites": {}, "project_favorites": []}},
}


def _wipe_postgres() -> dict:
    from models.db import get_cursor, init_db, list_json_documents, set_json_document

    init_db()
    report = {"backend": "postgres", "truncated": [], "kept": sorted(KEEP_TABLES), "json_docs": []}
    with get_cursor() as cur:
        rows = cur.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema='public' AND table_type='BASE TABLE'
            ORDER BY table_name
            """
        ).fetchall()
        tables = [str(r[0]) for r in rows]
        targets = [t for t in tables if t not in KEEP_TABLES]
        if targets:
            # One statement — CASCADE clears FKs safely.
            joined = ", ".join(f'"{t}"' for t in targets)
            cur.execute(f"TRUNCATE TABLE {joined} RESTART IDENTITY CASCADE")
            report["truncated"] = targets

    clean_docs = {
        "data/users.json": {"admin": ADMIN_USER},
        "data/projects.json": {},
        "data/project_versions.json": {},
        "data/project_tasks.json": {},
        "data/approvals.json": {},
        "data/approval_records.json": {},
        "data/notifications.json": {},
        "data/audit_log.json": [],
        "data/download_stats.json": {},
        "data/changelog.json": {},
        "data/login_attempts.json": {},
        "data/project_release_manifests.json": {},
    }
    for key, payload in clean_docs.items():
        set_json_document(key, payload)
        report["json_docs"].append(key)

    kept_keys = set(clean_docs.keys())
    for row in list_json_documents():
        key = str((row or {}).get("document_key") or "")
        if key and key not in kept_keys:
            with get_cursor() as cur:
                cur.execute("DELETE FROM json_documents WHERE document_key=?", (key,))
            report["json_docs"].append(f"deleted:{key}")
    return report


def _wipe_sqlite_file() -> str:
    db = Path(DATA_DIR) / "apk_site.db"
    if not db.exists():
        return "sqlite_absent"
    # Runtime uses PostgreSQL; leftover SQLite is unused. Never truncate in place
    # (a 0-byte DB while another process holds the handle bricks imports).
    notes = []
    for suffix in ("", "-shm", "-wal"):
        p = Path(str(db) + suffix) if suffix else db
        if not p.exists():
            continue
        try:
            p.unlink()
            notes.append(f"deleted:{p.name}")
        except PermissionError as exc:
            notes.append(f"locked_skip:{p.name}:{exc}")
    return ";".join(notes) if notes else "sqlite_absent"


def _wipe_json_files() -> list:
    data = Path(DATA_DIR)
    changed = []
    mapping = {
        "users.json": {"admin": ADMIN_USER},
        "projects.json": {},
        "project_release_manifests.json": {},
        "audit_log.json": [],
        "unity_version_catalog.json": {},
    }
    for name, payload in mapping.items():
        path = data / name
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        changed.append(str(path))
    cookie = data / ".audit-cookie.txt"
    if cookie.exists():
        cookie.unlink()
        changed.append(f"deleted:{cookie}")
    return changed


def _ensure_admin_login() -> None:
    """Pin admin/admin123 in the document store used by login (USE_SQLITE path)."""
    os.environ["PORTAL_DEV_ADMIN_PASSWORD"] = "admin123"
    from repositories.admin import users_repo

    row = users_repo.get_user("admin")
    if not row:
        users_repo.upsert_user("admin", dict(ADMIN_USER))
    else:
        users_repo.update_password("admin", "admin123")
        users_repo.upsert_user(
            "admin",
            {
                **dict(row),
                "password": ADMIN_USER["password"],
                "role": "super_admin",
                "disabled": False,
            },
        )


def main() -> int:
    url = (os.getenv("DATABASE_URL") or getattr(Config, "DATABASE_URL", "") or "").strip().lower()
    if not (url.startswith("postgresql://") or url.startswith("postgres://")):
        print("ERROR: expected PostgreSQL DATABASE_URL for this wipe script")
        return 1
    # Keep login deterministic; UserRepository otherwise seeds a random password.
    os.environ["PORTAL_DEV_ADMIN_PASSWORD"] = "admin123"
    # Clear legacy JSON first so init_db seed cannot rehydrate test projects.
    files = _wipe_json_files()
    report = _wipe_postgres()
    report["sqlite"] = _wipe_sqlite_file()
    report["files"] = files
    _ensure_admin_login()
    report["admin_login"] = "admin/admin123"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("DONE: business/test data wiped; login with admin / admin123")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
