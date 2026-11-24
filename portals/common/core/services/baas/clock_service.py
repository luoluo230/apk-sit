# -*- coding: utf-8 -*-
"""Authoritative server clock for BaaS clients."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

_DEFAULT_TZ = "Asia/Shanghai"

# Fallback fixed offsets when IANA tzdata is unavailable (common on minimal Windows Python).
_FIXED_OFFSETS = {
    "Asia/Shanghai": timedelta(hours=8),
    "Asia/Chongqing": timedelta(hours=8),
    "Asia/Hong_Kong": timedelta(hours=8),
    "UTC": timedelta(0),
}


def _tz_name() -> str:
    return str(os.getenv("BAAS_TIMEZONE") or _DEFAULT_TZ).strip() or _DEFAULT_TZ


def _resolve_tz(tz_name: str) -> Tuple[Any, str]:
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(tz_name), tz_name
    except Exception:
        offset = _FIXED_OFFSETS.get(tz_name)
        if offset is not None:
            return timezone(offset, name=tz_name), tz_name
        return timezone.utc, "UTC"


def now_payload(*, at: Optional[datetime] = None) -> Dict[str, Any]:
    """Return clock fields shared by bootstrap and GET /time."""
    tz_name = _tz_name()
    tz, tz_name = _resolve_tz(tz_name)
    moment = at.astimezone(tz) if at is not None else datetime.now(tz)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=tz)
    unix_ms = int(moment.timestamp() * 1000)
    return {
        "server_time_unix_ms": unix_ms,
        "server_time_iso": moment.isoformat(),
        "timezone": tz_name,
    }
