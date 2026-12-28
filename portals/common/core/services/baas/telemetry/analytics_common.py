# -*- coding: utf-8 -*-
"""Shared helpers for telemetry analytics view-models."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Sequence

from services.baas.telemetry.rollup import ensure_recent_rollups, load_daily_range, rebuild_day


def parse_range(day_from: str = "", day_to: str = "") -> tuple[date, date]:
    today = datetime.now(timezone.utc).date()
    end = date.fromisoformat(day_to[:10]) if day_to else today
    start = date.fromisoformat(day_from[:10]) if day_from else (end - timedelta(days=6))
    if start > end:
        start, end = end, start
    return start, end


def day_list(start: date, end: date) -> List[str]:
    days: List[str] = []
    cur = start
    while cur <= end:
        days.append(cur.isoformat())
        cur += timedelta(days=1)
    return days


def prepare_range(service_id: str, start: date, end: date) -> Dict[str, Dict[str, float]]:
    span = (end - start).days + 1
    ensure_recent_rollups(service_id, days=min(max(span, 2), 14))
    d = start
    while d <= end:
        rebuild_day(service_id, d.isoformat())
        d += timedelta(days=1)
    return load_daily_range(service_id, start.isoformat(), end.isoformat())


def series_from(by_day: Dict[str, Dict[str, float]], days: Sequence[str], key: str) -> List[float]:
    return [float((by_day.get(d) or {}).get(key) or 0) for d in days]


def avg(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def sumv(values: List[float]) -> float:
    return float(sum(values)) if values else 0.0
