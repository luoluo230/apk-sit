# -*- coding: utf-8 -*-
"""Daily telemetry rollup for cockpit KPIs (P4-04)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.service_crud import get_feature_config
from services.baas.telemetry.rollup_ext import accumulate_ads_and_steps, compute_feature_d1_lift, metrics_from_ads


def _day_str(d: date) -> str:
    return d.isoformat()


def _parse_day(value: str) -> date:
    return date.fromisoformat(str(value or "")[:10])


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def ensure_recent_rollups(service_id: str, *, days: int = 2) -> None:
    today = _utc_today()
    for i in range(max(1, days)):
        rebuild_day(service_id, _day_str(today - timedelta(days=i)))


def rebuild_day(service_id: str, day: str) -> Dict[str, Any]:
    """Rebuild player_day + daily metrics for one UTC calendar day."""
    sid = str(service_id or "").strip()
    d = _parse_day(day)
    day_s = _day_str(d)
    start = datetime(d.year, d.month, d.day, tzinfo=timezone.utc).isoformat()
    end = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=1)
    end_s = end.isoformat()
    cfg = get_feature_config(sid, "telemetry")
    funnel_stage = str(cfg.get("funnel_stage_id") or "1-1")
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        rows = cur.execute(
            """
            SELECT player_id, event_name, props_json, server_ts
            FROM baas_telemetry_events
            WHERE service_id=? AND server_ts >= ? AND server_ts < ?
            """,
            (sid, start, end_s),
        ).fetchall()
        # Clear previous metrics for the day (player_day rewritten).
        cur.execute("DELETE FROM baas_telemetry_daily WHERE service_id=? AND day=?", (sid, day_s))
        cur.execute("DELETE FROM baas_telemetry_player_day WHERE service_id=? AND day=?", (sid, day_s))

        active: Dict[str, bool] = {}
        event_players: Dict[str, set] = {}
        stage_clear_first: set = set()
        payers: set = set()
        iap_count = 0
        shop_count = 0
        iap_fail = 0

        for r in rows:
            pid = str(r["player_id"] or "").strip()
            if not pid:
                continue
            en = str(r["event_name"] or "")
            active[pid] = True
            event_players.setdefault(en, set()).add(pid)
            if en == "stage_clear":
                props = _json_load(r["props_json"], {})
                if str(props.get("stage_id") or "") == funnel_stage:
                    stage_clear_first.add(pid)
            if en in ("iap_delivered", "shop_purchase"):
                payers.add(pid)
            if en == "iap_delivered":
                iap_count += 1
            if en == "shop_purchase":
                shop_count += 1
            if en == "iap_fail":
                iap_fail += 1

        ads_acc = accumulate_ads_and_steps(rows)

        # first_seen: player never appeared on any earlier player_day
        new_users = 0
        for pid in active:
            prev = cur.execute(
                """
                SELECT 1 FROM baas_telemetry_player_day
                WHERE service_id=? AND player_id=? AND day < ? LIMIT 1
                """,
                (sid, pid, day_s),
            ).fetchone()
            first = 0 if prev else 1
            if first:
                new_users += 1
            cur.execute(
                """
                INSERT INTO baas_telemetry_player_day (service_id, day, player_id, first_seen)
                VALUES (?,?,?,?)
                ON CONFLICT(service_id, day, player_id) DO UPDATE SET first_seen=excluded.first_seen
                """,
                (sid, day_s, pid, first),
            )

        dau = len(active)

        def _retention_n(n: int) -> Tuple[float, int, int]:
            """Of new users on day-n, how many are active today."""
            cohort_day = _day_str(d - timedelta(days=n))
            cohort = cur.execute(
                """
                SELECT player_id FROM baas_telemetry_player_day
                WHERE service_id=? AND day=? AND first_seen=1
                """,
                (sid, cohort_day),
            ).fetchall()
            cohort_ids = [str(r["player_id"]) for r in cohort]
            if not cohort_ids:
                return 0.0, 0, 0
            returned_n = sum(1 for pid in cohort_ids if pid in active)
            return returned_n / len(cohort_ids), len(cohort_ids), returned_n

        d1, d1_cohort, d1_returned = _retention_n(1)
        d3, d3_cohort, d3_returned = _retention_n(3)
        d7, d7_cohort, d7_returned = _retention_n(7)
        # 口径：次日流失代理 = 1 - D1 留存（仅当 D1 cohort>0；否则 0）
        churn_d1 = (1.0 - d1) if d1_cohort > 0 else 0.0
        pay_rate = (len(payers) / dau) if dau else 0.0
        # ARPU proxy: iap+shop event counts / dau (not currency; volume index)
        arpu = ((iap_count + shop_count) / dau) if dau else 0.0

        def heat(event_name: str) -> float:
            return (len(event_players.get(event_name) or ()) / dau) if dau else 0.0

        metrics: List[Tuple[str, float, Dict[str, Any]]] = [
            ("dau", float(dau), {}),
            ("new_users", float(new_users), {}),
            ("d1_retention", float(d1), {"cohort": d1_cohort, "returned": d1_returned}),
            ("d3_retention", float(d3), {"cohort": d3_cohort, "returned": d3_returned}),
            ("d7_retention", float(d7), {"cohort": d7_cohort, "returned": d7_returned}),
            ("churn_d1", float(churn_d1), {"cohort": d1_cohort, "note": "1 - d1_retention"}),
            ("payers", float(len(payers)), {}),
            ("pay_rate", float(pay_rate), {}),
            ("arpu", float(arpu), {"iap": iap_count, "shop": shop_count}),
            ("heat_pve", heat("stage_enter"), {}),
            ("heat_idle", heat("idle_claim"), {}),
            ("heat_gacha", heat("gacha_pull"), {}),
            ("heat_arena", heat("arena_battle"), {}),
            ("heat_tower", heat("tower_clear"), {}),
            ("heat_task", heat("task_claim"), {}),
            ("heat_battlepass", heat("battlepass_claim"), {}),
            ("funnel_app_open", float(len(event_players.get("app_open") or ())), {}),
            ("funnel_login", float(len(event_players.get("login_success") or ())), {}),
            ("funnel_tutorial", float(len(event_players.get("tutorial_complete") or ())), {}),
            ("funnel_first_clear", float(len(stage_clear_first)), {"stage_id": funnel_stage}),
            ("monetization_iap", float(iap_count), {}),
            ("monetization_shop", float(shop_count), {}),
            ("monetization_iap_fail", float(iap_fail), {}),
        ]
        metrics.extend(metrics_from_ads(ads_acc, dau))
        for key, value, dims in metrics:
            cur.execute(
                """
                INSERT INTO baas_telemetry_daily (service_id, day, metric_key, value, dims_json, updated_at)
                VALUES (?,?,?,?,?,?)
                ON CONFLICT(service_id, day, metric_key) DO UPDATE SET
                    value=excluded.value, dims_json=excluded.dims_json, updated_at=excluded.updated_at
                """,
                (sid, day_s, key, value, _json_dump(dims), now),
            )
        # Yesterday cohort D1 feature lift (written onto cohort day)
        compute_feature_d1_lift(cur, sid, d, set(active.keys()))
    return {"service_id": sid, "day": day_s, "dau": dau, "new_users": new_users, "d1_retention": d1}


def load_daily_range(service_id: str, day_from: str, day_to: str) -> Dict[str, Dict[str, float]]:
    """Return {day: {metric_key: value}}."""
    init_db()
    with get_cursor() as cur:
        rows = cur.execute(
            """
            SELECT day, metric_key, value FROM baas_telemetry_daily
            WHERE service_id=? AND day >= ? AND day <= ?
            """,
            (service_id, day_from, day_to),
        ).fetchall()
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        out.setdefault(str(r["day"]), {})[str(r["metric_key"])] = float(r["value"] or 0)
    return out
