# -*- coding: utf-8 -*-
"""P4-05 multi-module ops analytics view-models (series + per-module)."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from services.baas.service_crud import get_service
from services.baas.telemetry.analytics_common import avg as _avg
from services.baas.telemetry.analytics_common import day_list as _day_list
from services.baas.telemetry.analytics_common import parse_range as _parse_range
from services.baas.telemetry.analytics_common import prepare_range
from services.baas.telemetry.analytics_common import series_from as _series_from
from services.baas.telemetry.analytics_common import sumv as _sum
from services.baas.telemetry.rollup import load_daily_range

FUNNEL_KEYS = [
    ("funnel_app_open", "启动 app_open"),
    ("funnel_login", "登录成功"),
    ("funnel_tutorial", "教程完成"),
    ("funnel_first_clear", "首关通关"),
]

MODULE_KEYS = ("retention", "funnel", "features", "feature-detail", "holistic", "ads", "money")


def build_series(
    service_id: str,
    *,
    keys: Sequence[str],
    day_from: str = "",
    day_to: str = "",
) -> Dict[str, Any]:
    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    want = [str(k).strip() for k in keys if str(k).strip()]
    if not want:
        want = ["dau", "d1_retention", "d3_retention", "d7_retention"]
    series = {k: _series_from(by_day, days, k) for k in want}
    svc = get_service(service_id) or {}
    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "series": series,
    }


def _spark(by_day: Dict[str, Dict[str, float]], days: Sequence[str], key: str) -> Dict[str, Any]:
    vals = _series_from(by_day, days, key)
    return {"key": key, "days": list(days), "values": vals}


def build_overview(service_id: str, *, day_from: str = "", day_to: str = "") -> Dict[str, Any]:
    """Lean overview: KPIs + sparks + advice + module jump cards (no full charts)."""
    from services.baas.telemetry.metrics import build_cockpit

    cockpit = build_cockpit(service_id, day_from=day_from, day_to=day_to, rebuild=True)
    start, end = _parse_range(day_from or cockpit.get("from", ""), day_to or cockpit.get("to", ""))
    by_day = load_daily_range(service_id, start.isoformat(), end.isoformat())
    days = _day_list(start, end)
    sparks = [
        _spark(by_day, days, "dau"),
        _spark(by_day, days, "d1_retention"),
        _spark(by_day, days, "pay_rate"),
        _spark(by_day, days, "new_users"),
    ]
    modules = [
        {"id": "ops-holistic", "label": "整体观察", "hint": "留存×转化×功能对照"},
        {"id": "ops-retention", "label": "留存与流失", "hint": "D1/D3/D7 与次日流失代理"},
        {"id": "ops-funnel", "label": "新手转化", "hint": "漏斗柱状与分阶段日曲线"},
        {"id": "ops-features", "label": "功能总览", "hint": "对比曲线 + 进详情"},
        {"id": "ops-ads", "label": "广告统计", "hint": "人均/分功能/时段/中断"},
        {"id": "ops-money", "label": "变现健康", "hint": "IAP/商城/付费率趋势"},
    ]
    return {
        "service_id": service_id,
        "env_key": cockpit.get("env_key") or "",
        "from": cockpit.get("from"),
        "to": cockpit.get("to"),
        "kpis": cockpit.get("kpis") or [],
        "advice": cockpit.get("advice") or [],
        "goals": cockpit.get("goals") or [],
        "sparks": sparks,
        "modules": modules,
        "retention_extra": {
            "d3_retention": _avg(_series_from(by_day, days, "d3_retention")),
            "d7_retention": _avg(_series_from(by_day, days, "d7_retention")),
            "churn_d1": _avg(_series_from(by_day, days, "churn_d1")),
        },
    }


def build_module_retention(service_id: str, *, day_from: str = "", day_to: str = "") -> Dict[str, Any]:
    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    svc = get_service(service_id) or {}
    d1 = _series_from(by_day, days, "d1_retention")
    d3 = _series_from(by_day, days, "d3_retention")
    d7 = _series_from(by_day, days, "d7_retention")
    churn = _series_from(by_day, days, "churn_d1")
    new_users = _series_from(by_day, days, "new_users")
    table = []
    for i, day in enumerate(days):
        table.append(
            {
                "day": day,
                "new_users": new_users[i],
                "d1_retention": d1[i],
                "d3_retention": d3[i],
                "d7_retention": d7[i],
                "churn_d1": churn[i],
            }
        )
    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "kpis": [
            {"metric_key": "d1_retention", "label": "D1 留存", "value": _avg([v for v in d1 if v > 0] or [0]), "is_rate": True},
            {"metric_key": "d3_retention", "label": "D3 留存", "value": _avg([v for v in d3 if v > 0] or [0]), "is_rate": True},
            {"metric_key": "d7_retention", "label": "D7 留存", "value": _avg([v for v in d7 if v > 0] or [0]), "is_rate": True},
            {"metric_key": "churn_d1", "label": "次日流失代理", "value": _avg(churn), "is_rate": True},
        ],
        "charts": {
            "retention_line": {
                "days": days,
                "series": [
                    {"key": "d1_retention", "label": "D1", "values": d1},
                    {"key": "d3_retention", "label": "D3", "values": d3},
                    {"key": "d7_retention", "label": "D7", "values": d7},
                ],
            },
            "churn_line": {
                "days": days,
                "series": [{"key": "churn_d1", "label": "次日流失(1-D1)", "values": churn}],
            },
            "new_users_bar": {"categories": days, "values": new_users, "label": "新增"},
        },
        "table": table,
        "footnote": "次日流失代理 = 1 − D1 留存（仅当当日 D1 cohort>0）。",
    }


def build_module_funnel(service_id: str, *, day_from: str = "", day_to: str = "") -> Dict[str, Any]:
    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    svc = get_service(service_id) or {}
    latest = by_day.get(days[-1]) or {}
    bar_cats = []
    bar_vals = []
    prev = None
    steps = []
    for key, label in FUNNEL_KEYS:
        val = float(latest.get(key) or 0)
        drop = None
        if prev is not None and prev > 0:
            drop = max(0.0, (prev - val) / prev)
        steps.append({"key": key, "label": label, "value": val, "drop_rate": drop})
        bar_cats.append(label)
        bar_vals.append(val)
        prev = val
    line_series = []
    for key, label in FUNNEL_KEYS:
        line_series.append({"key": key, "label": label, "values": _series_from(by_day, days, key)})
    # Conversion rates day-over-day for login/app_open
    conv = []
    opens = _series_from(by_day, days, "funnel_app_open")
    logins = _series_from(by_day, days, "funnel_login")
    for i, day in enumerate(days):
        rate = (logins[i] / opens[i]) if opens[i] > 0 else 0.0
        conv.append({"day": day, "login_rate": rate, "app_open": opens[i], "login": logins[i]})
    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "kpis": [
            {"metric_key": s["key"], "label": s["label"], "value": s["value"], "is_rate": False} for s in steps
        ],
        "charts": {
            "funnel_bar": {"categories": bar_cats, "values": bar_vals, "label": "末日出漏斗"},
            "funnel_line": {"days": days, "series": line_series},
        },
        "table": conv,
        "steps": steps,
    }


def build_module_features(
    service_id: str, *, day_from: str = "", day_to: str = "", compare: str = ""
) -> Dict[str, Any]:
    from services.baas.telemetry.analytics_features_ext import build_features_hub

    return build_features_hub(service_id, day_from=day_from, day_to=day_to, compare=compare)


def build_module_money(service_id: str, *, day_from: str = "", day_to: str = "") -> Dict[str, Any]:
    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    svc = get_service(service_id) or {}
    iap = _series_from(by_day, days, "monetization_iap")
    shop = _series_from(by_day, days, "monetization_shop")
    fail = _series_from(by_day, days, "monetization_iap_fail")
    pay_rate = _series_from(by_day, days, "pay_rate")
    payers = _series_from(by_day, days, "payers")
    table = []
    for i, day in enumerate(days):
        table.append(
            {
                "day": day,
                "iap": iap[i],
                "shop": shop[i],
                "iap_fail": fail[i],
                "payers": payers[i],
                "pay_rate": pay_rate[i],
            }
        )
    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "kpis": [
            {"metric_key": "monetization_iap", "label": "IAP 成功", "value": _sum(iap), "is_rate": False},
            {"metric_key": "monetization_shop", "label": "商城购买", "value": _sum(shop), "is_rate": False},
            {"metric_key": "monetization_iap_fail", "label": "IAP 失败", "value": _sum(fail), "is_rate": False},
            {"metric_key": "pay_rate", "label": "付费率", "value": _avg(pay_rate), "is_rate": True},
        ],
        "charts": {
            "volume_bar": {
                "categories": ["IAP 成功", "商城购买", "IAP 失败"],
                "values": [_sum(iap), _sum(shop), _sum(fail)],
                "label": "区间合计",
            },
            "money_line": {
                "days": days,
                "series": [
                    {"key": "monetization_iap", "label": "IAP", "values": iap},
                    {"key": "monetization_shop", "label": "商城", "values": shop},
                    {"key": "monetization_iap_fail", "label": "失败", "values": fail},
                ],
            },
            "pay_rate_line": {
                "days": days,
                "series": [{"key": "pay_rate", "label": "付费率", "values": pay_rate}],
            },
        },
        "table": table,
    }


def build_module(
    service_id: str,
    module: str,
    *,
    day_from: str = "",
    day_to: str = "",
    compare: str = "",
    feature: str = "",
) -> Dict[str, Any]:
    m = str(module or "").strip().lower()
    if m == "retention":
        return build_module_retention(service_id, day_from=day_from, day_to=day_to)
    if m == "funnel":
        return build_module_funnel(service_id, day_from=day_from, day_to=day_to)
    if m == "features":
        return build_module_features(service_id, day_from=day_from, day_to=day_to, compare=compare)
    if m in ("feature-detail", "feature_detail"):
        from services.baas.telemetry.analytics_features_ext import build_feature_detail

        return build_feature_detail(service_id, feature, day_from=day_from, day_to=day_to)
    if m == "holistic":
        from services.baas.telemetry.analytics_features_ext import build_holistic

        return build_holistic(service_id, day_from=day_from, day_to=day_to, compare=compare)
    if m == "ads":
        from services.baas.telemetry.analytics_ads import build_module_ads

        return build_module_ads(service_id, day_from=day_from, day_to=day_to)
    if m == "money":
        return build_module_money(service_id, day_from=day_from, day_to=day_to)
    raise ValueError(f"未知分析模块: {module}")
