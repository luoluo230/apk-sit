# -*- coding: utf-8 -*-
"""P4-06 ads analytics module view-model."""

from __future__ import annotations

from typing import Any, Dict, List

from services.baas.service_crud import get_service
from services.baas.telemetry.analytics_common import avg as _avg
from services.baas.telemetry.analytics_common import day_list as _day_list
from services.baas.telemetry.analytics_common import parse_range as _parse_range
from services.baas.telemetry.analytics_common import prepare_range
from services.baas.telemetry.analytics_common import series_from as _series_from
from services.baas.telemetry.analytics_common import sumv as _sum
from services.baas.telemetry.feature_catalog import AD_TYPES, FEATURE_CATALOG


def build_module_ads(service_id: str, *, day_from: str = "", day_to: str = "") -> Dict[str, Any]:
    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    svc = get_service(service_id) or {}

    show = _series_from(by_day, days, "ad_show")
    complete = _series_from(by_day, days, "ad_complete")
    skip = _series_from(by_day, days, "ad_skip")
    click = _series_from(by_day, days, "ad_click")
    users = _series_from(by_day, days, "ad_users")
    avg_user = _series_from(by_day, days, "ad_avg_per_user")
    avg_dau = _series_from(by_day, days, "ad_avg_per_dau")
    complete_rate = _series_from(by_day, days, "ad_complete_rate")
    skip_rate = _series_from(by_day, days, "ad_skip_rate")
    revenue = _series_from(by_day, days, "ad_revenue_index")

    type_bar_cats = []
    type_bar_vals = []
    for t in AD_TYPES:
        type_bar_cats.append(t)
        type_bar_vals.append(_sum(_series_from(by_day, days, f"ad_type_{t}_show")))

    feat_rows = []
    # known features + any ad_feat_* keys seen
    feat_keys = set(FEATURE_CATALOG.keys())
    for day_m in by_day.values():
        for mk in day_m:
            if str(mk).startswith("ad_feat_") and str(mk).endswith("_show"):
                mid = str(mk)[len("ad_feat_") : -len("_show")]
                feat_keys.add(mid)
    for fk in sorted(feat_keys):
        label = str((FEATURE_CATALOG.get(fk) or {}).get("label") or fk)
        s = _sum(_series_from(by_day, days, f"ad_feat_{fk}_show"))
        c = _sum(_series_from(by_day, days, f"ad_feat_{fk}_click"))
        k = _sum(_series_from(by_day, days, f"ad_feat_{fk}_complete"))
        sk = _sum(_series_from(by_day, days, f"ad_feat_{fk}_skip"))
        rev = _sum(_series_from(by_day, days, f"ad_feat_{fk}_revenue"))
        if s or c or k or sk or rev:
            feat_rows.append(
                {
                    "feature_key": fk,
                    "label": label,
                    "show": s,
                    "click": c,
                    "complete": k,
                    "skip": sk,
                    "revenue": rev,
                    "skip_rate": (sk / s) if s else 0.0,
                }
            )
    feat_rows.sort(key=lambda r: float(r.get("show") or 0), reverse=True)

    hour_cats = [f"{h:02d}" for h in range(24)]
    hour_vals = [_sum(_series_from(by_day, days, f"ad_hour_{h:02d}")) for h in range(24)]

    day_table = []
    for i, day in enumerate(days):
        day_table.append(
            {
                "day": day,
                "show": show[i],
                "users": users[i],
                "avg_per_user": avg_user[i],
                "complete": complete[i],
                "skip": skip[i],
                "click": click[i],
                "complete_rate": complete_rate[i],
                "skip_rate": skip_rate[i],
                "revenue": revenue[i],
            }
        )

    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "kpis": [
            {"metric_key": "ad_show", "label": "展示总次数", "value": _sum(show), "is_rate": False},
            {"metric_key": "ad_users", "label": "看广告人数(日均)", "value": _avg(users), "is_rate": False},
            {"metric_key": "ad_avg_per_user", "label": "人均观看", "value": _avg(avg_user), "is_rate": False},
            {"metric_key": "ad_complete_rate", "label": "完播率", "value": _avg(complete_rate), "is_rate": True},
            {"metric_key": "ad_skip_rate", "label": "中断率", "value": _avg(skip_rate), "is_rate": True},
            {"metric_key": "ad_revenue_index", "label": "收益指数", "value": _sum(revenue), "is_rate": False},
        ],
        "charts": {
            "volume_line": {
                "days": days,
                "series": [
                    {"key": "ad_show", "label": "展示", "values": show},
                    {"key": "ad_complete", "label": "完播", "values": complete},
                    {"key": "ad_skip", "label": "中断", "values": skip},
                    {"key": "ad_click", "label": "点击", "values": click},
                ],
            },
            "users_line": {
                "days": days,
                "series": [
                    {"key": "ad_users", "label": "人数", "values": users},
                    {"key": "ad_avg_per_user", "label": "人均", "values": avg_user},
                    {"key": "ad_avg_per_dau", "label": "相对DAU", "values": avg_dau},
                ],
            },
            "type_bar": {"categories": type_bar_cats, "values": type_bar_vals, "label": "分类型展示"},
            "hour_bar": {"categories": hour_cats, "values": hour_vals, "label": "时段展示(UTC)"},
            "feat_bar": {
                "categories": [r["label"] for r in feat_rows[:12]],
                "values": [r["show"] for r in feat_rows[:12]],
                "label": "分功能展示",
            },
        },
        "by_feature": feat_rows,
        "table": day_table,
        "footnote": "收益指数来自 ad_revenue.props.revenue 合计，非广告平台对账。ad_impression 归一为 ad_show。",
    }
