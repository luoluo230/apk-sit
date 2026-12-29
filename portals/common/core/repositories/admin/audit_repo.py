"""Audit log repository wrappers."""

from __future__ import annotations

from typing import Any, Dict, List

from data._store import AUDIT_LOG_FILE
from repositories.admin.shared_documents import read


def list_entries() -> List[Dict[str, Any]]:
    return read(AUDIT_LOG_FILE)
