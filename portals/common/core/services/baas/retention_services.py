# -*- coding: utf-8 -*-
"""Phase 2: leaderboard, economy, achievement, gift."""

from __future__ import annotations

from typing import Any, Dict, List

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso, new_id
from services.baas.service_crud import feature_enabled, get_feature_config


# --- Leaderboard ---


def _leaderboard_boards(service_id: str) -> List[Dict[str, Any]]:
    cfg = get_feature_config(service_id, "leaderboard")
    boards = cfg.get("boards") if isinstance(cfg, dict) else None
    result = [b for b in (boards or []) if isinstance(b, dict) and str(b.get("id") or "").strip()]
    if feature_enabled(service_id, "arena"):
        arena = get_feature_config(service_id, "arena")
        board_id = str(arena.get("rating_board_id") or "arena")
        if not any(b["id"] == board_id for b in result):
            result.append({
                "id": board_id, "name": "竞技场积分榜", "metric": "rating",
                "sort": "desc", "update_policy": "latest", "period": "none",
                "season_id": arena.get("season_id") or "arena_s1", "limit": 100, "scope": "service",
            })
    return result


def _resolve_board(service_id: str, board_id: str) -> Dict[str, Any]:
    bid = str(board_id or "").strip()
    if not bid:
        raise ValueError("榜单 id 必填")
    for board in _leaderboard_boards(service_id):
        if str(board.get("id")) == bid:
            return board
    # Guild-war specialty boards may be generated from active season without a catalog row.
    if bid.startswith("guild_war:"):
        season = bid.split(":", 1)[-1].strip() or "default"
        return {
            "id": bid,
            "name": bid,
            "metric": "score",
            "sort": "desc",
            "update_policy": "best",
            "period": "none",
            "season_id": season,
            "limit": 100,
            "scope": "cross_server",
        }
    raise ValueError(f"未知榜单：{bid}")


def list_boards(service_id: str) -> List[Dict[str, Any]]:
    """Client discovery: board config summary."""
    if not feature_enabled(service_id, "leaderboard"):
        return []
    out = []
    for board in _leaderboard_boards(service_id):
        out.append(
            {
                "id": str(board.get("id")),
                "name": str(board.get("name") or board.get("id")),
                "metric": str(board.get("metric") or "score"),
                "sort": str(board.get("sort") or "desc"),
                "update_policy": str(board.get("update_policy") or "best"),
                "period": str(board.get("period") or "none"),
                "season_id": str(board.get("season_id") or ""),
                "limit": int(board.get("limit") or 100),
                "scope": str(board.get("scope") or "service"),
            }
        )
    return out


def _apply_update_policy(policy: str, sort: str, incoming: float, existing: float | None) -> float:
    pol = str(policy or "best").lower()
    order = str(sort or "desc").lower()
    value = float(incoming)
    if existing is None or pol == "latest":
        return value
    prev = float(existing)
    if pol == "sum":
        return prev + value
    # best
    if order == "asc":
        return min(prev, value)
    return max(prev, value)


def submit_score(
    service_id: str,
    player_id: str,
    board_id: str,
    score: float,
    *,
    display_name: str = "",
    metric: str = "",
    arena_settlement: bool = False,
) -> Dict[str, Any]:
    if not feature_enabled(service_id, "leaderboard"):
        raise ValueError("排行榜功能未启用")
    board = _resolve_board(service_id, board_id)
    bid = str(board["id"])
    if not arena_settlement and bid == str(get_feature_config(service_id, "arena").get("rating_board_id") or "arena"):
        raise ValueError("竞技场积分由服务端结算")
    from services.baas.config.period_keys import board_period_key

    period_key = board_period_key(board)
    board_metric = str(board.get("metric") or "score")
    # Client-supplied metric is ignored; board config wins.
    _ = metric
    policy = str(board.get("update_policy") or "best")
    sort = str(board.get("sort") or "desc")
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        existing = cur.execute(
            """
            SELECT score FROM baas_leaderboard_scores
            WHERE service_id=? AND board_id=? AND period_key=? AND player_id=?
            """,
            (service_id, bid, period_key, player_id),
        ).fetchone()
        prev = float(existing["score"]) if existing else None
        new_score = _apply_update_policy(policy, sort, float(score), prev)
        cur.execute(
            """
            INSERT INTO baas_leaderboard_scores (
                service_id, board_id, period_key, player_id, display_name, score, metric, updated_at
            ) VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(service_id, board_id, period_key, player_id) DO UPDATE SET
                score=excluded.score,
                display_name=excluded.display_name,
                metric=excluded.metric,
                updated_at=excluded.updated_at
            """,
            (service_id, bid, period_key, player_id, display_name or player_id, new_score, board_metric, now),
        )
    return {
        "board_id": bid,
        "player_id": player_id,
        "score": new_score,
        "period_key": period_key,
        "metric": board_metric,
        "update_policy": policy,
    }


def top_scores(
    service_id: str,
    board_id: str,
    limit: int = 50,
    *,
    period_key: str | None = None,
) -> List[Dict[str, Any]]:
    if not feature_enabled(service_id, "leaderboard"):
        return []
    board = _resolve_board(service_id, board_id)
    bid = str(board["id"])
    from services.baas.config.period_keys import board_period_key

    pk = period_key if period_key is not None else board_period_key(board)
    sort = str(board.get("sort") or "desc").lower()
    order_sql = "ASC" if sort == "asc" else "DESC"
    cfg_limit = int(board.get("limit") or 100)
    try:
        req_limit = int(limit or cfg_limit)
    except (TypeError, ValueError):
        req_limit = cfg_limit
    take = max(1, min(req_limit, cfg_limit, 500))
    init_db()
    with get_cursor() as cur:
        rows = cur.execute(
            f"""
            SELECT player_id, display_name, score, metric, period_key, updated_at
            FROM baas_leaderboard_scores
            WHERE service_id=? AND board_id=? AND period_key=?
            ORDER BY score {order_sql}, updated_at ASC
            LIMIT ?
            """,
            (service_id, bid, pk, take),
        ).fetchall()
    return [dict(r) for r in rows]


# --- Economy ---


def _wallet_row(cur, service_id: str, player_id: str, currency_id: str):
    return cur.execute(
        "SELECT * FROM baas_wallets WHERE service_id=? AND player_id=? AND currency_id=?",
        (service_id, player_id, currency_id),
    ).fetchone()


def get_wallet(service_id: str, player_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "economy"):
        return {"balances": {}}
    cfg = get_feature_config(service_id, "economy")
    init_db()
    with get_cursor() as cur:
        rows = cur.execute(
            "SELECT currency_id, balance FROM baas_wallets WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchall()
        balances = {str(r["currency_id"]): int(r["balance"] or 0) for r in rows}
        for cur_def in cfg.get("currencies") or []:
            cid = str(cur_def.get("id") or "")
            if cid and cid not in balances:
                balances[cid] = int(cur_def.get("initial") or 0)
                cur.execute(
                    """
                    INSERT INTO baas_wallets (service_id, player_id, currency_id, balance, updated_at)
                    VALUES (?,?,?,?,?)
                    """,
                    (service_id, player_id, cid, balances[cid], _now_iso()),
                )
    return {"balances": balances}


def shop_catalog(service_id: str) -> List[Dict[str, Any]]:
    try:
        from services.baas.afk.afk_shop_service import shop_catalog as afk_catalog
        rows = afk_catalog(service_id)
        if rows:
            return rows
    except Exception:
        pass
    cfg = get_feature_config(service_id, "economy")
    return list(cfg.get("products") or [])


def purchase(service_id: str, player_id: str, product_id: str) -> Dict[str, Any]:
    try:
        from services.baas.afk.afk_shop_service import purchase as afk_purchase
        return afk_purchase(service_id, player_id, product_id)
    except ValueError as exc:
        # Fall through to economy catalog when AFK shop does not own the product.
        if "不存在" not in str(exc):
            raise
    except Exception:
        pass
    if not feature_enabled(service_id, "economy"):
        raise ValueError("经济系统未启用")
    cfg = get_feature_config(service_id, "economy")
    pid = str(product_id or "").strip()
    product = next((p for p in (cfg.get("products") or []) if str(p.get("id")) == pid), None)
    if not product:
        raise ValueError("商品不存在")
    price = int(product.get("price") or 0)
    currency = str(product.get("currency_id") or "gold")
    limit_per_player = int(product.get("limit_per_player") or 0)
    init_db()
    with get_cursor() as cur:
        if limit_per_player > 0:
            bought = cur.execute(
                "SELECT COUNT(*) AS cnt FROM baas_shop_orders WHERE service_id=? AND player_id=? AND product_id=?",
                (service_id, player_id, pid),
            ).fetchone()
            if int(bought["cnt"] or 0) >= limit_per_player:
                raise ValueError("已达限购次数")
        wallet = _wallet_row(cur, service_id, player_id, currency)
        balance = int(wallet["balance"] or 0) if wallet else 0
        if balance < price:
            raise ValueError("余额不足")
        now = _now_iso()
        cur.execute(
            """
            INSERT INTO baas_wallets (service_id, player_id, currency_id, balance, updated_at)
            VALUES (?,?,?,?,?)
            ON CONFLICT(service_id, player_id, currency_id) DO UPDATE SET
                balance=excluded.balance, updated_at=excluded.updated_at
            """,
            (service_id, player_id, currency, balance - price, now),
        )
        order_id = new_id("ord_")
        cur.execute(
            """
            INSERT INTO baas_shop_orders (order_id, service_id, player_id, product_id, price, currency_id, created_at)
            VALUES (?,?,?,?,?,?,?)
            """,
            (order_id, service_id, player_id, pid, price, currency, now),
        )
    from services.baas.telemetry.emit import emit_safe

    emit_safe(
        service_id,
        "shop_purchase",
        player_id=player_id,
        props={"product_id": pid, "price": price, "currency_id": currency},
    )
    return {"order_id": order_id, "product_id": pid, "spent": price, "currency_id": currency}


# --- Achievement ---


def list_achievements(service_id: str, player_id: str) -> List[Dict[str, Any]]:
    if not feature_enabled(service_id, "achievement"):
        return []
    cfg = get_feature_config(service_id, "achievement")
    defs = {str(d.get("id")): d for d in (cfg.get("definitions") or []) if d.get("id")}
    init_db()
    with get_cursor() as cur:
        rows = cur.execute(
            "SELECT achievement_id, status, progress, claimed_at FROM baas_player_achievements WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchall()
    progress = {str(r["achievement_id"]): dict(r) for r in rows}
    out = []
    for aid, d in defs.items():
        row = progress.get(aid, {})
        out.append({
            "achievement_id": aid,
            "name": d.get("name"),
            "target": d.get("target"),
            "progress": int(row.get("progress") or 0),
            "status": row.get("status") or "locked",
            "claimed_at": row.get("claimed_at") or "",
        })
    return out


def claim_achievement(service_id: str, player_id: str, achievement_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "achievement"):
        raise ValueError("成就功能未启用")
    aid = str(achievement_id or "").strip()
    cfg = get_feature_config(service_id, "achievement")
    defn = next((d for d in (cfg.get("definitions") or []) if str(d.get("id")) == aid), None)
    if not defn:
        raise ValueError("未知成就")
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_player_achievements WHERE service_id=? AND player_id=? AND achievement_id=?",
            (service_id, player_id, aid),
        ).fetchone()
        if not row or row["status"] != "completed":
            raise ValueError("成就未完成")
        cur.execute(
            "UPDATE baas_player_achievements SET status='claimed', claimed_at=?, updated_at=? WHERE service_id=? AND player_id=? AND achievement_id=?",
            (now, now, service_id, player_id, aid),
        )
        if defn.get("rewards"):
            from services.baas.afk.afk_reward_grants import grant_rewards
            grant_rewards(cur, service_id, player_id, dict(defn["rewards"]))
    return {"achievement_id": aid, "status": "claimed", "claimed_at": now}


def report_achievement_progress(service_id: str, player_id: str, achievement_id: str, progress: int) -> Dict[str, Any]:
    if not feature_enabled(service_id, "achievement"):
        raise ValueError("成就功能未启用")
    aid = str(achievement_id or "").strip()
    cfg = get_feature_config(service_id, "achievement")
    defn = next((d for d in (cfg.get("definitions") or []) if str(d.get("id")) == aid), None)
    if not defn:
        raise ValueError("未知成就")
    target = int(defn.get("target") or 1)
    status = "completed" if int(progress) >= target else "in_progress"
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO baas_player_achievements (service_id, player_id, achievement_id, status, progress, updated_at, claimed_at)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(service_id, player_id, achievement_id) DO UPDATE SET
                progress=excluded.progress, status=excluded.status, updated_at=excluded.updated_at
            """,
            (service_id, player_id, aid, status, int(progress), now, ""),
        )
    return {"achievement_id": aid, "progress": int(progress), "status": status}


# --- Gift ---


def redeem_gift(service_id: str, player_id: str, code: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "gift"):
        raise ValueError("礼包功能未启用")
    c = str(code or "").strip().upper()
    if not c:
        raise ValueError("兑换码必填")
    cfg = get_feature_config(service_id, "gift")
    code_cfg = next((p for p in (cfg.get("codes") or []) if str(p.get("code", "")).upper() == c), None)
    packs_by_id = {str(p.get("id")): p for p in (cfg.get("packs") or []) if p.get("id")}
    rewards = list((code_cfg or {}).get("rewards") or [])
    if code_cfg and not rewards:
        pack_ref = packs_by_id.get(str(code_cfg.get("pack_id") or ""))
        if pack_ref and isinstance(pack_ref.get("rewards"), dict):
            rewards = [{"type": "currency", "currency_id": k, "amount": int(v or 0)} for k, v in pack_ref["rewards"].items()]
        elif pack_ref and isinstance(pack_ref.get("rewards"), list):
            rewards = list(pack_ref.get("rewards") or [])
    max_cfg_redeems = int((code_cfg or {}).get("max_redemptions") or (code_cfg or {}).get("max_redeems") or 1)
    init_db()
    with get_cursor() as cur:
        gm_code = cur.execute(
            "SELECT * FROM baas_gift_codes WHERE service_id=? AND code=?",
            (service_id, c),
        ).fetchone()
        if gm_code:
            code_type = str(gm_code["code_type"] or "shared").lower() if "code_type" in gm_code.keys() else "shared"
            assigned = str(gm_code["assigned_player_id"] or "").strip() if "assigned_player_id" in gm_code.keys() else ""
            per_player_limit = int(gm_code["per_player_limit"] or 1) if "per_player_limit" in gm_code.keys() else 1
            if assigned and assigned != player_id:
                raise ValueError("兑换码仅限指定玩家使用")
            if code_type == "personal":
                if assigned and assigned != player_id:
                    raise ValueError("个人兑换码不可使用")
            max_uses = int(gm_code["max_uses"] or 0)
            use_count = int(gm_code["use_count"] or 0)
            if max_uses > 0 and use_count >= max_uses:
                raise ValueError("兑换码已用完")
            exp = str(gm_code["expires_at"] or "").strip()
            if exp and exp < _now_iso():
                raise ValueError("兑换码已过期")
            rewards = _json_load(gm_code["rewards_json"], [])
            if per_player_limit > 0:
                used_count = cur.execute(
                    "SELECT COUNT(*) AS cnt FROM baas_gift_redemptions WHERE service_id=? AND player_id=? AND code=?",
                    (service_id, player_id, c),
                ).fetchone()
                if int(used_count["cnt"] or 0) >= per_player_limit:
                    raise ValueError("已达个人兑换上限")
        elif not code_cfg:
            raise ValueError("兑换码无效")
        else:
            global_used = cur.execute(
                "SELECT COUNT(*) AS cnt FROM baas_gift_redemptions WHERE service_id=? AND code=?",
                (service_id, c),
            ).fetchone()
            if max_cfg_redeems > 0 and int(global_used["cnt"] or 0) >= max_cfg_redeems:
                raise ValueError("兑换码已用完")
        used = cur.execute(
            "SELECT 1 FROM baas_gift_redemptions WHERE service_id=? AND player_id=? AND code=? LIMIT 1",
            (service_id, player_id, c),
        ).fetchone()
        code_type = str(gm_code["code_type"] or "shared").lower() if gm_code and "code_type" in gm_code.keys() else "shared"
        if used and code_type != "compensation":
            raise ValueError("已兑换过该礼包")
        now = _now_iso()
        rid = new_id("gred_")
        cur.execute(
            "INSERT INTO baas_gift_redemptions (redemption_id, service_id, player_id, code, rewards_json, created_at) VALUES (?,?,?,?,?,?)",
            (rid, service_id, player_id, c, _json_dump(rewards), now),
        )
        if gm_code:
            cur.execute(
                "UPDATE baas_gift_codes SET use_count=use_count+1 WHERE service_id=? AND code=?",
                (service_id, c),
            )
        from services.baas.wallet_helpers import credit_wallet
        from services.baas import inventory_service

        granted: List[Dict[str, Any]] = []
        for reward in rewards or []:
            rtype = str(reward.get("type") or "")
            if rtype == "currency":
                credit_wallet(
                    cur,
                    service_id,
                    player_id,
                    str(reward.get("currency_id") or "gold"),
                    int(reward.get("amount") or 0),
                )
                granted.append(reward)
            elif rtype in ("item", "material", "equipment") and feature_enabled(service_id, "inventory"):
                item_id = str(reward.get("item_id") or reward.get("item_def_id") or reward.get("key") or "")
                if item_id:
                    inventory_service.grant_item(
                        cur, service_id, player_id, item_id,
                        quantity=int(reward.get("quantity") or reward.get("amount") or 1),
                    )
                    granted.append(reward)
    from services.baas.telemetry.emit import emit_safe

    emit_safe(service_id, "gift_redeem", player_id=player_id, props={"code": c})
    return {"code": c, "rewards": granted or rewards}
