# -*- coding: utf-8 -*-
"""P4-06 feature overview / detail / compare / holistic view-models."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from services.baas.service_crud import get_feature_config, get_service
from services.baas.telemetry.advice import compare_goals
from services.baas.telemetry.analytics_common import avg as _avg
from services.baas.telemetry.analytics_common import day_list as _day_list
from services.baas.telemetry.analytics_common import parse_range as _parse_range
from services.baas.telemetry.analytics_common import prepare_range
from services.baas.telemetry.analytics_common import series_from as _series_from
from services.baas.telemetry.event_names import DEFAULT_GOALS
from services.baas.telemetry.feature_catalog import FEATURE_CATALOG, get_feature, list_features
from services.baas.telemetry.metrics import HEAT_LABELS


def _selected_keys(raw: str) -> List[str]:
    keys = [k.strip() for k in str(raw or "").split(",") if k.strip()]
    if not keys:
        return list(FEATURE_CATALOG.keys())
    return [k for k in keys if k in FEATURE_CATALOG]


def build_features_hub(service_id: str, *, day_from: str = "", day_to: str = "", compare: str = "") -> Dict[str, Any]:
    """功能总览：全功能表 + 可选对比曲线/柱状。"""
    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    svc = get_service(service_id) or {}
    cfg = get_feature_config(service_id, "telemetry")
    goals = list(cfg.get("goals") or DEFAULT_GOALS)
    window = {k: _avg(_series_from(by_day, days, k)) for k in HEAT_LABELS}
    goal_map = {g["metric_key"]: g for g in compare_goals(window, goals)}

    rows = []
    for fk, meta in FEATURE_CATALOG.items():
        heat = str(meta.get("heat_key") or "")
        v = window.get(heat, 0)
        g = goal_map.get(heat) or {}
        lift = _avg(_series_from(by_day, days, f"feat_lift_d1_{fk}"))
        rows.append(
            {
                "feature_key": fk,
                "label": meta.get("label") or fk,
                "metric_key": heat,
                "value": v,
                "target": g.get("target") or 0,
                "status": g.get("status") if heat in goal_map else "green",
                "lift_d1": lift,
            }
        )
    rows.sort(key=lambda r: float(r.get("value") or 0))

    sel = _selected_keys(compare)
    if len(sel) < 2:
        sel = [r["feature_key"] for r in rows[:4]] or list(FEATURE_CATALOG.keys())[:3]

    line_series = []
    bar_cats = []
    bar_vals = []
    for fk in sel:
        meta = FEATURE_CATALOG[fk]
        heat = str(meta.get("heat_key") or "")
        label = str(meta.get("label") or fk)
        line_series.append({"key": heat, "label": label, "values": _series_from(by_day, days, heat)})
        bar_cats.append(label)
        bar_vals.append(window.get(heat, 0))

    lift_series = []
    for fk in sel:
        lift_series.append(
            {
                "key": f"feat_lift_d1_{fk}",
                "label": str(FEATURE_CATALOG[fk].get("label") or fk),
                "values": _series_from(by_day, days, f"feat_lift_d1_{fk}"),
            }
        )

    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "features": list_features(),
        "compare_keys": sel,
        "kpis": [
            {
                "metric_key": r["metric_key"],
                "label": r["label"],
                "value": r["value"],
                "target": r["target"],
                "status": r["status"],
                "is_rate": True,
            }
            for r in rows[:4]
        ],
        "charts": {
            "heat_bar": {"categories": bar_cats, "values": bar_vals, "label": "参与率对比"},
            "heat_line": {"days": days, "series": line_series},
            "lift_line": {"days": days, "series": lift_series},
        },
        "table": rows,
        "footnote": "D1 lift = 触达该功能的新增次日回访率 − 未触达者；需次日已发生。点击功能进入详情。",
    }


def build_feature_detail(service_id: str, feature_key: str, *, day_from: str = "", day_to: str = "") -> Dict[str, Any]:
    fk = str(feature_key or "").strip()
    meta = get_feature(fk)
    if not meta:
        raise ValueError(f"未知功能: {feature_key}")
    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    svc = get_service(service_id) or {}
    heat = str(meta.get("heat_key") or "")
    heat_vals = _series_from(by_day, days, heat)
    lift_vals = _series_from(by_day, days, f"feat_lift_d1_{fk}")
    touch_vals = _series_from(by_day, days, f"feat_touch_{fk}")

    # Step drop-off: prefer feature_step metrics; else fallback event unique counts
    step_rows = []
    fallback = list(meta.get("fallback_steps") or [])
    # Collect feature_step keys present in range
    step_keys: Dict[str, List[float]] = {}
    for day in days:
        day_m = by_day.get(day) or {}
        prefix = f"feat_step_{fk}_"
        for mk, val in day_m.items():
            if str(mk).startswith(prefix):
                step_id = str(mk)[len(prefix) :]
                step_keys.setdefault(step_id, [])
        for sk in list(step_keys.keys()):
            step_keys[sk].append(float(day_m.get(f"{prefix}{sk}") or 0))
    # Align lengths
    for sk, vals in step_keys.items():
        while len(vals) < len(days):
            vals.insert(0, 0.0)

    if step_keys:
        ordered = sorted(step_keys.keys())
        prev = None
        for sk in ordered:
            avg_v = _avg(step_keys[sk])
            drop = None
            if prev is not None and prev > 0:
                drop = max(0.0, (prev - avg_v) / prev)
            step_rows.append({"step": sk, "label": sk, "value": avg_v, "drop_rate": drop, "source": "feature_step"})
            prev = avg_v
        latest_bar = [float((by_day.get(days[-1]) or {}).get(f"feat_step_{fk}_{sk}") or 0) for sk in ordered]
        bar_cats = ordered
    else:
        prev = None
        bar_cats = []
        latest_bar = []
        succ_vals = _series_from(by_day, days, f"feat_success_{fk}")
        fail_vals = _series_from(by_day, days, f"feat_fail_{fk}")
        for step_id, label, event_name in fallback:
            if event_name == meta.get("fail"):
                vals = fail_vals
            elif event_name == meta.get("success") and event_name != meta.get("enter"):
                vals = succ_vals
            else:
                vals = touch_vals if any(touch_vals) else heat_vals
            avg_v = _avg(vals)
            drop = None
            if prev is not None and prev > 0 and event_name != meta.get("fail"):
                drop = max(0.0, (prev - avg_v) / prev)
            step_rows.append(
                {"step": step_id, "label": label, "value": avg_v, "drop_rate": drop, "source": "fallback"}
            )
            bar_cats.append(label)
            latest_bar.append(float((vals[-1] if vals else 0)))
            if event_name != meta.get("fail"):
                prev = avg_v

    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "feature_key": fk,
        "label": meta.get("label") or fk,
        "features": list_features(),
        "kpis": [
            {"metric_key": heat, "label": "参与率", "value": _avg(heat_vals), "is_rate": True},
            {"metric_key": f"feat_lift_d1_{fk}", "label": "D1 lift", "value": _avg(lift_vals), "is_rate": True},
            {"metric_key": f"feat_touch_{fk}", "label": "日均触达人数", "value": _avg(touch_vals), "is_rate": False},
        ],
        "charts": {
            "heat_line": {
                "days": days,
                "series": [{"key": heat, "label": "参与率", "values": heat_vals}],
            },
            "lift_line": {
                "days": days,
                "series": [{"key": f"feat_lift_d1_{fk}", "label": "D1 lift", "values": lift_vals}],
            },
            "steps_bar": {"categories": bar_cats, "values": latest_bar, "label": "步骤人数(末日)"},
        },
        "steps": step_rows,
        "table": [
            {
                "day": days[i],
                "heat": heat_vals[i],
                "lift_d1": lift_vals[i],
                "touch": touch_vals[i],
            }
            for i in range(len(days))
        ],
        "footnote": "步骤流失优先读 feature_step；否则回退功能进入漏斗。正 lift 表示触达该功能的新增更易次日回访。",
    }


def build_holistic(
    service_id: str,
    *,
    day_from: str = "",
    day_to: str = "",
    compare: str = "",
) -> Dict[str, Any]:
    """整体观察：留存/转化迷你 + 可选功能对照 lift / 参与。"""
    FUNNEL_KEYS = [
        ("funnel_app_open", "启动 app_open"),
        ("funnel_login", "登录成功"),
        ("funnel_tutorial", "教程完成"),
        ("funnel_first_clear", "首关通关"),
    ]

    start, end = _parse_range(day_from, day_to)
    by_day = prepare_range(service_id, start, end)
    days = _day_list(start, end)
    svc = get_service(service_id) or {}
    sel = _selected_keys(compare)
    if not sel:
        sel = list(FEATURE_CATALOG.keys())[:4]

    d1 = _series_from(by_day, days, "d1_retention")
    churn = _series_from(by_day, days, "churn_d1")
    funnel_series = []
    for key, label in FUNNEL_KEYS:
        funnel_series.append({"key": key, "label": label, "values": _series_from(by_day, days, key)})

    heat_series = []
    lift_series = []
    lift_table = []
    for fk in sel:
        meta = FEATURE_CATALOG[fk]
        label = str(meta.get("label") or fk)
        heat = str(meta.get("heat_key") or "")
        heat_series.append({"key": heat, "label": label, "values": _series_from(by_day, days, heat)})
        lift_vals = _series_from(by_day, days, f"feat_lift_d1_{fk}")
        lift_series.append({"key": f"feat_lift_d1_{fk}", "label": label, "values": lift_vals})
        avg_lift = _avg(lift_vals)
        lift_table.append(
            {
                "feature_key": fk,
                "label": label,
                "lift_d1": avg_lift,
                "heat": _avg(_series_from(by_day, days, heat)),
                "signal": "positive" if avg_lift > 0.02 else ("negative" if avg_lift < -0.02 else "neutral"),
            }
        )
    lift_table.sort(key=lambda r: float(r.get("lift_d1") or 0), reverse=True)

    return {
        "service_id": service_id,
        "env_key": svc.get("env_key") or "",
        "from": start.isoformat(),
        "to": end.isoformat(),
        "days": days,
        "features": list_features(),
        "compare_keys": sel,
        "kpis": [
            {"metric_key": "d1_retention", "label": "D1 留存", "value": _avg([v for v in d1 if v > 0] or [0]), "is_rate": True},
            {"metric_key": "churn_d1", "label": "次日流失", "value": _avg(churn), "is_rate": True},
            {
                "metric_key": "funnel_login",
                "label": "登录人数(末日)",
                "value": float((by_day.get(days[-1]) or {}).get("funnel_login") or 0),
                "is_rate": False,
            },
        ],
        "charts": {
            "retention_line": {
                "days": days,
                "series": [
                    {"key": "d1_retention", "label": "D1", "values": d1},
                    {"key": "churn_d1", "label": "次日流失", "values": churn},
                ],
            },
            "funnel_line": {"days": days, "series": funnel_series},
            "heat_line": {"days": days, "series": heat_series},
            "lift_line": {"days": days, "series": lift_series},
        },
        "table": lift_table,
        "footnote": "对照差非严格因果：正值≈触达该功能的新增更易留存；可多选功能叠加对比曲线。",
    }
