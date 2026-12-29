"""Notification data access wrappers."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

from data._store import NOTIFICATIONS_FILE
from data.notifications import get_notifications_for_user, notifications_db
from repositories.admin.shared_documents import edit


def list_for_user(username: str, type_filter: str | None = None, limit: int | None = 200) -> List[Dict[str, Any]]:
    return get_notifications_for_user(username, type_filter or None, limit=limit)


def mark_read(username: str, nid: str) -> bool:
    return bool(_mark(username, nid)) if nid else False


def mark_all_read(username: str) -> int:
    return _mark(username, None)


def _mark(username, nid):
    count = 0
    now = datetime.now().isoformat()
    with edit((NOTIFICATIONS_FILE, list)) as (rows,):
        for item in rows:
            if item.get("user") != username or (nid and item.get("id") != nid):
                continue
            if not item.get("read_at"):
                item["read_at"] = now
                count += 1
            elif nid:
                count = 1
    notifications_db[:] = rows
    return count
