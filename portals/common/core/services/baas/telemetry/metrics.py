# -*- coding: utf-8 -*-
"""Cockpit metrics assembly for GM API."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from services.baas.service_crud import get_feature_config, get_service
from services.baas.telemetry.advice import build_advice, compare_goals
from services.baas.telemetry.event_names import DEFAULT_GOALS
from services.baas.telemetry.rollup import ensure_recent_rollups, load_daily_range, rebuild_day


HEAT_LABELS = {
    "heat_pve": "PVE 关卡",
    "heat_idle": "挂机",
    "heat_gacha": "抽卡",
    "heat_arena": "竞技场",
    "heat_tower": "爬塔",
    "heat_task": "周期任务",
    "heat_battlepass": "战令",
}

KPI_LABELS = {
    "dau": "日活跃",
    "new_users": "新增",
    "d1_retention": "次日留存",
    "payers": "付费人数",
    "pay_rate": "付费率",
    "arpu": "付费强度指数",
}


def _avg(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _sum(values: List[float]) -> float:
    return float(sum(values)) if values else 0.0


def build_cockpit(
    service_id: str,
    *,
    day_from: str = "",
    day_to: str = "",
    rebuild: bool = True,
) -> Dict[str, Any]:
    svc = get_service(service_id) or {}
    today = datetime.now(timezone.utc).date()
    end = date.fromisoformat(day_to[:10]) if day_to else today
    start = date.fromisoformat(day_from[:10]) if day_from else (end - timedelta(days=6))
    if start > end:
        start, end = end, start
    if rebuild:
        ensure_recent_rollups(service_id, days=min(8, (end - start).days + 2))
        # Ensure each day in range exists
        d = start
        while d <= end:
            rebuild_day(service_id, d.isoformat())
            d += timedelta(days=1)

    by_day = load_daily_range(service_id, start.isoformat(), end.isoformat())
    days = []
    cur = start
    while cur <= end:
        days.append(cur.isoformat())
        cur += timedelta(days=1)

    def series(key: str) -> List[float]:
        return [float((by_day.get(d) or {}).get(key) or 0) for d in days]

    latest = by_day.get(days[-1]) or {}
    metrics_latest = dict(latest)
    # Prefer period averages for rate-like KPIs
    metrics_window = {
        "dau": _avg(series("dau")),
        "new_users": _sum(series("new_users")),
        "d1_retention": _avg([v for v in series("d1_retention") if v > 0] or [0]),
        "payers": _avg(series("payers")),
        "pay_rate": _avg(series("pay_rate")),
        "arpu": _avg(series("arpu")),
    }
    for hk in HEAT_LABELS:
        metrics_window[hk] = _avg(series(hk))

    cfg = get_feature_config(service_id, "telemetry")
    goals = list(cfg.get("goals") or DEFAULT_GOALS)
    goal_rows = compare_goals(metrics_window, goals)
    goal_map = {g["metric_key"]: g for g in goal_rows}

    kpis = []
    for key, label in KPI_LABELS.items():
        g = goal_map.get(key) or {"target": 0, "status": "green", "warn_ratio": 0.8}
        kpis.append(
            {
                "metric_key": key,
                "label": label,
                "value": metrics_window.get(key, 0),
                "target": g.get("target"),
                "status": g.get("status") if key in goal_map else "green",
            }
        )

    # Funnel on latest day (unique players)
    funnel_keys = [
        ("funnel_app_open", "启动 app_open"),
        ("funnel_login", "登录成功"),
        ("funnel_tutorial", "教程完成"),
        ("funnel_first_clear", "首关通关"),
    ]
    funnel_steps = []
    prev = None
    for key, label in funnel_keys:
        val = float(latest.get(key) or 0)
        drop = None
        if prev is not None and prev > 0:
            drop = max(0.0, (prev - val) / prev)
        funnel_steps.append({"key": key, "label": label, "value": val, "drop_rate": drop})
        prev = val
    # D1 return approx: d1_retention * previous new_users shown as last step hint
    funnel_steps.append(
        {
            "key": "d1_return",
            "label": "次日回流（留存）",
            "value": float(latest.get("d1_retention") or 0),
            "drop_rate": None,
            "is_rate": True,
        }
    )

    heat_rows = []
    for key, label in HEAT_LABELS.items():
        g = goal_map.get(key) or {"target": 0, "status": "green"}
        heat_rows.append(
            {
                "metric_key": key,
                "label": label,
                "value": metrics_window.get(key, 0),
                "target": g.get("target") or 0,
                "status": g.get("status") if key in goal_map else "green",
            }
        )
    heat_rows.sort(key=lambda r: float(r.get("value") or 0))

    monetization = {
        "iap_delivered": _sum(series("monetization_iap")),
        "shop_purchase": _sum(series("monetization_shop")),
        "iap_fail": _sum(series("monetization_iap_fail")),
    }

    messages = build_advice(funnel_steps=funnel_steps, heat_rows=heat_rows, goal_rows=goal_rows)
    return {
        "service_id": service_id,
        "project_id": svc.get("project_id") or "",
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "kpis": kpis,
        "funnel": funnel_steps,
        "heat": heat_rows,
        "monetization": monetization,
        "goals": goal_rows,
        "advice": messages,
        "series_days": days,
    }


def save_telemetry_goals(service_id: str, payload: Dict[str, Any], *, actor: str = "") -> Dict[str, Any]:
    from services.baas.config import validate_feature_config
    from services.baas.service_crud import get_feature_config, patch_feature_config

    current = dict(get_feature_config(service_id, "telemetry") or {})
    if "goals" in payload:
        current["goals"] = payload.get("goals")
    if "funnel_stage_id" in payload:
        current["funnel_stage_id"] = payload.get("funnel_stage_id")
    if "max_batch" in payload:
        current["max_batch"] = payload.get("max_batch")
    validated = validate_feature_config("telemetry", current, strict=True)
    return patch_feature_config(service_id, "telemetry", validated)
