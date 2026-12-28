# -*- coding: utf-8 -*-
"""Leaderboard / task period key helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict


def _now() -> datetime:
    return datetime.now(timezone.utc)


def period_key_for(period: str, *, season_id: str = "", now: datetime | None = None) -> str:
    """Return storage period_key for a board/task period policy."""
    p = str(period or "none").strip().lower() or "none"
    if p in ("", "none", "forever"):
        return ""
    ts = now or _now()
    if p == "daily":
        return ts.strftime("%Y-%m-%d")
    if p == "weekly":
        iso = ts.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if p == "season":
        sid = str(season_id or "").strip()
        if not sid:
            return "season:default"
        return f"season:{sid}"
    return ""


def board_period_key(board: Dict[str, Any], *, now: datetime | None = None) -> str:
    return period_key_for(
        str(board.get("period") or "none"),
        season_id=str(board.get("season_id") or ""),
        now=now,
    )
