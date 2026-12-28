# -*- coding: utf-8 -*-
"""Phase 3: guild, battlepass, periodic tasks."""

from __future__ import annotations

from typing import Any, Dict, List

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso, new_id
from services.baas.service_crud import feature_enabled, get_feature_config


def create_guild(service_id: str, player_id: str, name: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "guild"):
        raise ValueError("公会功能未启用")
    gname = str(name or "").strip()
    if not gname:
        raise ValueError("公会名必填")
    cfg = get_feature_config(service_id, "guild")
    create_cost = int(cfg.get("create_cost") or 0)
    guild_id = new_id("guild_")
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        if create_cost > 0:
            wallet = cur.execute(
                "SELECT balance FROM baas_wallets WHERE service_id=? AND player_id=? AND currency_id=?",
                (service_id, player_id, "gold"),
            ).fetchone()
            balance = int(wallet["balance"] or 0) if wallet else 0
            if balance < create_cost:
                raise ValueError("创建公会费用不足")
            cur.execute(
                """
                INSERT INTO baas_wallets (service_id, player_id, currency_id, balance, updated_at)
                VALUES (?,?,?,?,?)
                ON CONFLICT(service_id, player_id, currency_id) DO UPDATE SET
                    balance=excluded.balance, updated_at=excluded.updated_at
                """,
                (service_id, player_id, "gold", balance - create_cost, now),
            )
        cur.execute(
            """
            INSERT INTO baas_guilds (guild_id, service_id, name, leader_player_id, member_count, payload_json, created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (guild_id, service_id, gname, player_id, 1, "{}", now, now),
        )
        cur.execute(
            "INSERT INTO baas_guild_members (guild_id, service_id, player_id, role, joined_at) VALUES (?,?,?,?,?)",
            (guild_id, service_id, player_id, "leader", now),
        )
    return {"guild_id": guild_id, "name": gname, "leader_player_id": player_id, "create_cost": create_cost}


def join_guild(service_id: str, player_id: str, guild_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "guild"):
        raise ValueError("公会功能未启用")
    cfg = get_feature_config(service_id, "guild")
    gid = str(guild_id or "").strip()
    init_db()
    with get_cursor() as cur:
        guild = cur.execute("SELECT * FROM baas_guilds WHERE service_id=? AND guild_id=?", (service_id, gid)).fetchone()
        if not guild:
            raise ValueError("公会不存在")
        if int(guild["member_count"] or 0) >= int(cfg.get("max_members") or 50):
            raise ValueError("公会已满")
        exists = cur.execute(
            "SELECT 1 FROM baas_guild_members WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchone()
        if exists:
            raise ValueError("已在公会中")
        now = _now_iso()
        cur.execute(
            "INSERT INTO baas_guild_members (guild_id, service_id, player_id, role, joined_at) VALUES (?,?,?,?,?)",
            (gid, service_id, player_id, "member", now),
        )
        cur.execute(
            "UPDATE baas_guilds SET member_count=member_count+1, updated_at=? WHERE guild_id=?",
            (now, gid),
        )
    return {"guild_id": gid, "player_id": player_id, "role": "member"}


def get_guild(service_id: str, guild_id: str) -> Dict[str, Any]:
    init_db()
    with get_cursor() as cur:
        guild = cur.execute("SELECT * FROM baas_guilds WHERE service_id=? AND guild_id=?", (service_id, guild_id)).fetchone()
        if not guild:
            raise ValueError("公会不存在")
        members = cur.execute(
            "SELECT player_id, role, joined_at FROM baas_guild_members WHERE guild_id=? ORDER BY joined_at",
            (guild_id,),
        ).fetchall()
    return {
        "guild_id": guild["guild_id"],
        "name": guild["name"],
        "leader_player_id": guild["leader_player_id"],
        "member_count": guild["member_count"],
        "members": [dict(m) for m in members],
    }


def battlepass_state(service_id: str, player_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "battlepass"):
        raise ValueError("战令功能未启用")
    cfg = get_feature_config(service_id, "battlepass")
    season_id = str(cfg.get("season_id") or "s1")
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_battlepass_progress WHERE service_id=? AND player_id=? AND season_id=?",
            (service_id, player_id, season_id),
        ).fetchone()
    if not row:
        return {"season_id": season_id, "level": 1, "xp": 0, "premium": False, "claimed_levels": [], "claimed_premium_levels": []}
    prem_row = None
    with get_cursor() as cur2:
        cur2.execute(
            """
            CREATE TABLE IF NOT EXISTS baas_battlepass_premium_claims (
                service_id TEXT NOT NULL, player_id TEXT NOT NULL, season_id TEXT NOT NULL,
                claimed_levels_json TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY (service_id, player_id, season_id)
            )
            """
        )
        prem_row = cur2.execute(
            "SELECT claimed_levels_json FROM baas_battlepass_premium_claims WHERE service_id=? AND player_id=? AND season_id=?",
            (service_id, player_id, season_id),
        ).fetchone()
    return {
        "season_id": season_id,
        "level": int(row["level"] or 1),
        "xp": int(row["xp"] or 0),
        "premium": bool(row["premium"]),
        "claimed_levels": _json_load(row["claimed_levels_json"], []),
        "claimed_premium_levels": _json_load(prem_row["claimed_levels_json"], []) if prem_row else [],
    }


def battlepass_add_xp(service_id: str, player_id: str, xp: int) -> Dict[str, Any]:
    state = battlepass_state(service_id, player_id)
    cfg = get_feature_config(service_id, "battlepass")
    max_level = int(cfg.get("levels") or 30)
    new_xp = int(state["xp"]) + int(xp)
    level = min(max_level, int(state["level"]) + new_xp // 100)
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO baas_battlepass_progress (service_id, player_id, season_id, level, xp, premium, claimed_levels_json, updated_at)
            VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(service_id, player_id, season_id) DO UPDATE SET
                level=excluded.level, xp=excluded.xp, updated_at=excluded.updated_at
            """,
            (
                service_id,
                player_id,
                state["season_id"],
                level,
                new_xp % 100,
                1 if bool(state.get("premium")) else 0,
                _json_dump(state.get("claimed_levels") or []),
                now,
            ),
        )
    return battlepass_state(service_id, player_id)


def battlepass_claim(service_id: str, player_id: str, level: int) -> Dict[str, Any]:
    state = battlepass_state(service_id, player_id)
    if int(level) > int(state["level"]):
        raise ValueError("等级不足")
    claimed = list(state.get("claimed_levels") or [])
    claimed_premium = list(state.get("claimed_premium_levels") or [])
    is_premium = bool(state.get("premium"))
    grant_free = int(level) not in claimed
    grant_prem = is_premium and int(level) not in claimed_premium
    if not grant_free and not grant_prem:
        raise ValueError("已领取")
    rewards_granted = []
    cfg = get_feature_config(service_id, "battlepass")
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        for row in cfg.get("level_rewards") or []:
            if int(row.get("level") or 0) != int(level):
                continue
            free_rewards = dict(row.get("free_rewards") or row.get("free") or {})
            if grant_free and free_rewards:
                from services.baas.afk.afk_reward_grants import grant_rewards
                rewards_granted.extend(grant_rewards(cur, service_id, player_id, free_rewards))
                claimed.append(int(level))
            elif grant_free:
                claimed.append(int(level))
            if grant_prem:
                prem = dict(row.get("premium_rewards") or row.get("premium") or {})
                if prem:
                    from services.baas.afk.afk_reward_grants import grant_rewards
                    rewards_granted.extend(grant_rewards(cur, service_id, player_id, prem))
                claimed_premium.append(int(level))
            break
        cur.execute(
            """
            INSERT INTO baas_battlepass_progress (service_id, player_id, season_id, level, xp, premium, claimed_levels_json, updated_at)
            VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(service_id, player_id, season_id) DO UPDATE SET
                claimed_levels_json=excluded.claimed_levels_json, updated_at=excluded.updated_at
            """,
            (
                service_id,
                player_id,
                state["season_id"],
                int(state["level"]),
                int(state["xp"]),
                1 if bool(state.get("premium")) else 0,
                _json_dump(claimed),
                now,
            ),
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS baas_battlepass_premium_claims (
                service_id TEXT NOT NULL, player_id TEXT NOT NULL, season_id TEXT NOT NULL,
                claimed_levels_json TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY (service_id, player_id, season_id)
            )
            """
        )
        cur.execute(
            """
            INSERT INTO baas_battlepass_premium_claims (service_id, player_id, season_id, claimed_levels_json, updated_at)
            VALUES (?,?,?,?,?)
            ON CONFLICT(service_id, player_id, season_id) DO UPDATE SET
                claimed_levels_json=excluded.claimed_levels_json, updated_at=excluded.updated_at
            """,
            (service_id, player_id, state["season_id"], _json_dump(claimed_premium), now),
        )
    from services.baas.telemetry.emit import emit_safe

    emit_safe(service_id, "battlepass_claim", player_id=player_id, props={"level": int(level)})
    return {"level": int(level), "claimed_levels": claimed, "claimed_premium_levels": claimed_premium, "rewards": rewards_granted}


def list_periodic_tasks(service_id: str, player_id: str) -> List[Dict[str, Any]]:
    if not feature_enabled(service_id, "periodic_task"):
        return []
    cfg = get_feature_config(service_id, "periodic_task")
    init_db()
    with get_cursor() as cur:
        rows = cur.execute(
            "SELECT task_id, task_type, progress, status, claimed_at FROM baas_periodic_tasks WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchall()
    progress = {str(r["task_id"]): dict(r) for r in rows}
    out = []
    for task_type, tasks in (("daily", cfg.get("daily_tasks") or []), ("weekly", cfg.get("weekly_tasks") or [])):
        for t in tasks:
            tid = str(t.get("id") or "")
            row = progress.get(tid, {})
            out.append({
                "task_id": tid,
                "task_type": task_type,
                "name": t.get("name"),
                "target": t.get("target"),
                "progress": int(row.get("progress") or 0),
                "status": row.get("status") or "active",
            })
    return out


def claim_periodic_task(service_id: str, player_id: str, task_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "periodic_task"):
        raise ValueError("周期任务未启用")
    tid = str(task_id or "").strip()
    cfg = get_feature_config(service_id, "periodic_task")
    task_def = None
    for bucket in (cfg.get("daily_tasks") or []) + (cfg.get("weekly_tasks") or []):
        if str(bucket.get("id")) == tid:
            task_def = bucket
            break
    if not task_def:
        raise ValueError("未知任务")
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_periodic_tasks WHERE service_id=? AND player_id=? AND task_id=?",
            (service_id, player_id, tid),
        ).fetchone()
        if not row or row["status"] != "completed":
            raise ValueError("任务未完成")
        cur.execute(
            "UPDATE baas_periodic_tasks SET status='claimed', claimed_at=?, updated_at=? WHERE service_id=? AND player_id=? AND task_id=?",
            (now, now, service_id, player_id, tid),
        )
        if task_def.get("rewards"):
            from services.baas.afk.afk_reward_grants import grant_rewards
            grant_rewards(cur, service_id, player_id, dict(task_def["rewards"]))
    from services.baas.telemetry.emit import emit_safe

    emit_safe(service_id, "task_claim", player_id=player_id, props={"task_id": tid})
    return {"task_id": tid, "status": "claimed"}


def update_periodic_task(service_id: str, player_id: str, task_id: str, progress: int) -> Dict[str, Any]:
    if not feature_enabled(service_id, "periodic_task"):
        raise ValueError("周期任务未启用")
    tid = str(task_id or "").strip()
    cfg = get_feature_config(service_id, "periodic_task")
    target = None
    for bucket in (cfg.get("daily_tasks") or []) + (cfg.get("weekly_tasks") or []):
        if str(bucket.get("id")) == tid:
            target = int(bucket.get("target") or 1)
            break
    if target is None:
        raise ValueError("未知任务")
    status = "completed" if int(progress) >= target else "active"
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO baas_periodic_tasks (service_id, player_id, task_id, task_type, progress, status, updated_at, claimed_at)
            VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(service_id, player_id, task_id) DO UPDATE SET
                progress=excluded.progress, status=excluded.status, updated_at=excluded.updated_at
            """,
            (service_id, player_id, tid, "daily", int(progress), status, now, ""),
        )
    return {"task_id": tid, "progress": int(progress), "status": status}
