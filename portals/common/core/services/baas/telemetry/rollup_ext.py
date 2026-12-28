# -*- coding: utf-8 -*-
"""P4-06 rollup helpers: ads + feature_step counters + D1 feature lift."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Set, Tuple

from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.telemetry.feature_catalog import AD_TYPES, FEATURE_CATALOG


def _norm_ad_type(raw: str) -> str:
    t = str(raw or "").strip().lower() or "other"
    return t if t in AD_TYPES else "other"


def accumulate_ads_and_steps(
    rows: List[Any],
) -> Dict[str, Any]:
    """Scan day rows → ad counters + feature_step unique players by step."""
    ad_show = 0
    ad_complete = 0
    ad_skip = 0
    ad_click = 0
    ad_revenue = 0.0
    ad_users: Set[str] = set()
    by_type: Dict[str, Dict[str, int]] = {t: {"show": 0, "complete": 0, "skip": 0, "click": 0} for t in AD_TYPES}
    by_feature: Dict[str, Dict[str, int]] = {}
    by_hour: Dict[int, int] = {h: 0 for h in range(24)}
    # feature_key -> step -> players
    step_players: Dict[str, Dict[str, Set[str]]] = {}
    # feature touch / success / fail players
    touch: Dict[str, Set[str]] = {k: set() for k in FEATURE_CATALOG}
    success: Dict[str, Set[str]] = {k: set() for k in FEATURE_CATALOG}
    fail: Dict[str, Set[str]] = {k: set() for k in FEATURE_CATALOG}

    for r in rows:
        pid = str(r["player_id"] or "").strip()
        en = str(r["event_name"] or "")
        props = _json_load(r["props_json"], {}) if r["props_json"] else {}
        if not isinstance(props, dict):
            props = {}

        if en in ("ad_show", "ad_impression", "ad_complete", "ad_skip", "ad_click", "ad_revenue"):
            if pid:
                ad_users.add(pid)
            ad_type = _norm_ad_type(str(props.get("ad_type") or props.get("type") or ""))
            feat = str(props.get("feature_key") or props.get("feature") or "unknown").strip() or "unknown"
            by_feature.setdefault(feat, {"show": 0, "complete": 0, "skip": 0, "click": 0, "revenue": 0})
            ts = str(r["server_ts"] or "")
            hour = 0
            try:
                hour = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc).hour
            except Exception:
                hour = 0
            if en in ("ad_show", "ad_impression"):
                ad_show += 1
                by_type[ad_type]["show"] += 1
                by_feature[feat]["show"] += 1
                by_hour[hour] = by_hour.get(hour, 0) + 1
            elif en == "ad_complete":
                ad_complete += 1
                by_type[ad_type]["complete"] += 1
                by_feature[feat]["complete"] += 1
            elif en == "ad_skip":
                ad_skip += 1
                by_type[ad_type]["skip"] += 1
                by_feature[feat]["skip"] += 1
            elif en == "ad_click":
                ad_click += 1
                by_type[ad_type]["click"] += 1
                by_feature[feat]["click"] += 1
            elif en == "ad_revenue":
                try:
                    rev = float(props.get("revenue") or props.get("value") or 0)
                except (TypeError, ValueError):
                    rev = 0.0
                ad_revenue += max(0.0, rev)
                by_feature[feat]["revenue"] = float(by_feature[feat].get("revenue") or 0) + max(0.0, rev)

        if en == "feature_step" and pid:
            fk = str(props.get("feature_key") or props.get("feature") or "").strip()
            step = str(props.get("step") or props.get("step_id") or "").strip()
            if fk and step:
                step_players.setdefault(fk, {}).setdefault(step, set()).add(pid)

        if pid:
            for fk, meta in FEATURE_CATALOG.items():
                enter = str(meta.get("enter") or "")
                succ = str(meta.get("success") or "")
                fl = str(meta.get("fail") or "")
                if en == enter:
                    touch[fk].add(pid)
                if succ and en == succ:
                    success[fk].add(pid)
                if fl and en == fl:
                    fail[fk].add(pid)

    return {
        "ad_show": ad_show,
        "ad_complete": ad_complete,
        "ad_skip": ad_skip,
        "ad_click": ad_click,
        "ad_revenue": ad_revenue,
        "ad_users": ad_users,
        "by_type": by_type,
        "by_feature": by_feature,
        "by_hour": by_hour,
        "step_players": step_players,
        "touch": touch,
        "success": success,
        "fail": fail,
    }


def metrics_from_ads(acc: Dict[str, Any], dau: int) -> List[Tuple[str, float, Dict[str, Any]]]:
    show = int(acc.get("ad_show") or 0)
    complete = int(acc.get("ad_complete") or 0)
    skip = int(acc.get("ad_skip") or 0)
    click = int(acc.get("ad_click") or 0)
    users = acc.get("ad_users") or set()
    n_users = len(users)
    revenue = float(acc.get("ad_revenue") or 0)
    out: List[Tuple[str, float, Dict[str, Any]]] = [
        ("ad_show", float(show), {}),
        ("ad_complete", float(complete), {}),
        ("ad_skip", float(skip), {}),
        ("ad_click", float(click), {}),
        ("ad_users", float(n_users), {}),
        ("ad_avg_per_user", (show / n_users) if n_users else 0.0, {"show": show, "users": n_users}),
        ("ad_avg_per_dau", (show / dau) if dau else 0.0, {}),
        ("ad_complete_rate", (complete / show) if show else 0.0, {}),
        ("ad_skip_rate", (skip / show) if show else 0.0, {}),
        ("ad_click_rate", (click / show) if show else 0.0, {}),
        ("ad_revenue_index", revenue, {}),
    ]
    for t, c in (acc.get("by_type") or {}).items():
        out.append((f"ad_type_{t}_show", float(c.get("show") or 0), {}))
        out.append((f"ad_type_{t}_complete", float(c.get("complete") or 0), {}))
        out.append((f"ad_type_{t}_skip", float(c.get("skip") or 0), {}))
        out.append((f"ad_type_{t}_click", float(c.get("click") or 0), {}))
    for feat, c in (acc.get("by_feature") or {}).items():
        safe = str(feat).replace(" ", "_")[:40]
        out.append((f"ad_feat_{safe}_show", float(c.get("show") or 0), {"feature": feat}))
        out.append((f"ad_feat_{safe}_click", float(c.get("click") or 0), {"feature": feat}))
        out.append((f"ad_feat_{safe}_complete", float(c.get("complete") or 0), {"feature": feat}))
        out.append((f"ad_feat_{safe}_skip", float(c.get("skip") or 0), {"feature": feat}))
        out.append((f"ad_feat_{safe}_revenue", float(c.get("revenue") or 0), {"feature": feat}))
    for h, cnt in (acc.get("by_hour") or {}).items():
        out.append((f"ad_hour_{int(h):02d}", float(cnt), {"hour": int(h)}))
    # feature_step unique counts
    for fk, steps in (acc.get("step_players") or {}).items():
        for step, players in steps.items():
            safe_step = str(step).replace(" ", "_")[:32]
            out.append((f"feat_step_{fk}_{safe_step}", float(len(players)), {"feature": fk, "step": step}))
    for fk, players in (acc.get("touch") or {}).items():
        out.append((f"feat_touch_{fk}", float(len(players)), {}))
    for fk, players in (acc.get("success") or {}).items():
        out.append((f"feat_success_{fk}", float(len(players)), {}))
    for fk, players in (acc.get("fail") or {}).items():
        out.append((f"feat_fail_{fk}", float(len(players)), {}))
    return out


def compute_feature_d1_lift(
    cur: Any,
    service_id: str,
    day: date,
    active_today: Set[str],
) -> List[Tuple[str, float, Dict[str, Any]]]:
    """
    For yesterday's new users: D1 return rate among those who touched feature vs not.
    Stored on *yesterday* (cohort day) as feat_lift_d1_{key}.
    Called while rebuilding `day` (return day) with the same DB cursor.
    """
    sid = str(service_id or "").strip()
    cohort_day = (day - timedelta(days=1)).isoformat()
    init_metrics: List[Tuple[str, float, Dict[str, Any]]] = []
    cohort_rows = cur.execute(
        """
        SELECT player_id FROM baas_telemetry_player_day
        WHERE service_id=? AND day=? AND first_seen=1
        """,
        (sid, cohort_day),
    ).fetchall()
    cohort = [str(r["player_id"]) for r in cohort_rows]
    if not cohort:
        for fk in FEATURE_CATALOG:
            init_metrics.append((f"feat_lift_d1_{fk}", 0.0, {"cohort": 0, "note": "no_cohort"}))
        return init_metrics

    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc) - timedelta(days=1)
    end = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    rows = cur.execute(
        """
        SELECT player_id, event_name FROM baas_telemetry_events
        WHERE service_id=? AND server_ts >= ? AND server_ts < ?
        """,
        (sid, start.isoformat(), end.isoformat()),
    ).fetchall()
    touch_y: Dict[str, Set[str]] = {k: set() for k in FEATURE_CATALOG}
    enter_map = {str(v.get("enter") or ""): k for k, v in FEATURE_CATALOG.items() if v.get("enter")}
    for r in rows:
        pid = str(r["player_id"] or "")
        en = str(r["event_name"] or "")
        fk = enter_map.get(en)
        if fk and pid:
            touch_y[fk].add(pid)

    now = _now_iso()
    for fk in FEATURE_CATALOG:
        touched = [p for p in cohort if p in touch_y.get(fk, ())]
        untouched = [p for p in cohort if p not in touch_y.get(fk, ())]
        rate_t = (sum(1 for p in touched if p in active_today) / len(touched)) if touched else 0.0
        rate_u = (sum(1 for p in untouched if p in active_today) / len(untouched)) if untouched else 0.0
        lift = rate_t - rate_u if (touched and untouched) else 0.0
        cur.execute(
            """
            INSERT INTO baas_telemetry_daily (service_id, day, metric_key, value, dims_json, updated_at)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT(service_id, day, metric_key) DO UPDATE SET
                value=excluded.value, dims_json=excluded.dims_json, updated_at=excluded.updated_at
            """,
            (
                sid,
                cohort_day,
                f"feat_lift_d1_{fk}",
                float(lift),
                _json_dump(
                    {
                        "touched": len(touched),
                        "untouched": len(untouched),
                        "rate_touched": rate_t,
                        "rate_untouched": rate_u,
                    }
                ),
                now,
            ),
        )
        init_metrics.append(
            (
                f"feat_lift_d1_{fk}",
                float(lift),
                {"touched": len(touched), "untouched": len(untouched), "stored_on": cohort_day},
            )
        )
    return init_metrics
