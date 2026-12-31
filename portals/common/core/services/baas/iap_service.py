# -*- coding: utf-8 -*-
"""应用内购 IAP：创建订单、验单（开发模式可跳过）、发放钻石等。"""

from __future__ import annotations

from decimal import Decimal
import secrets
import hashlib
import os
from typing import Any, Dict

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso
from services.baas.iap_verify import verify_platform_receipt
from services.baas.service_crud import feature_enabled, get_feature_config


def _product_cfg(cfg: Dict[str, Any], product_id: str) -> Dict[str, Any]:
    pid = str(product_id or "").strip()
    for row in cfg.get("products") or []:
        if str(row.get("id") or "") == pid:
            return dict(row)
    raise ValueError("IAP 商品不存在")


def list_products(service_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "iap"):
        return {"products": []}
    cfg = get_feature_config(service_id, "iap")
    return {"products": list(cfg.get("products") or [])}


def create_order(service_id: str, player_id: str, product_id: str, *, platform: str = "dev") -> Dict[str, Any]:
    if not feature_enabled(service_id, "iap"):
        raise ValueError("IAP 功能未启用")
    product = _product_cfg(get_feature_config(service_id, "iap"), product_id)
    if not product:
        raise ValueError("商品不存在")
    order_id = "iap_" + secrets.token_hex(14)
    now = _now_iso()
    init_db()
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO baas_iap_orders (
                order_id, service_id, player_id, product_id, platform, receipt_hash, status, rewards_json, created_at, verified_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (order_id, service_id, player_id, product_id, str(platform or "dev"), "", "pending", _json_dump(product), now, ""),
        )
    return {"order_id": order_id, "product_id": product_id, "platform": platform, "status": "pending", "product": product}


def verify_and_deliver(
    service_id: str,
    player_id: str,
    order_id: str,
    *,
    receipt: str = "",
    platform: str = "",
    transaction_id: str = "",
) -> Dict[str, Any]:
    if not feature_enabled(service_id, "iap"):
        raise ValueError("IAP 功能未启用")
    try:
        return _verify_and_deliver_inner(
            service_id,
            player_id,
            order_id,
            receipt=receipt,
            platform=platform,
            transaction_id=transaction_id,
        )
    except ValueError as exc:
        from services.baas.telemetry.emit import emit_safe

        emit_safe(
            service_id,
            "iap_fail",
            player_id=player_id,
            props={"order_id": str(order_id or ""), "reason": str(exc)[:120]},
        )
        raise


def _verify_and_deliver_inner(
    service_id: str,
    player_id: str,
    order_id: str,
    *,
    receipt: str = "",
    platform: str = "",
    transaction_id: str = "",
) -> Dict[str, Any]:
    cfg = get_feature_config(service_id, "iap")
    oid = str(order_id or "").strip()
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_iap_orders WHERE order_id=? AND service_id=? AND player_id=?",
            (oid, service_id, player_id),
        ).fetchone()
        if not row:
            raise ValueError("订单不存在")
        if str(row["status"] or "") == "delivered":
            return _json_load(row["rewards_json"], {})
        if str(row["status"] or "") != "pending":
            raise ValueError("订单状态不可验单")
        product = _json_load(row["rewards_json"], {})
        plat = str(row["platform"] or "").strip().lower()
        if platform and platform.strip().lower() != plat:
            raise ValueError("支付渠道与订单不一致")
        if not plat:
            raise ValueError("缺少支付渠道")
        receipt_hash = hashlib.sha256(str(receipt or oid).encode()).hexdigest()[:32]
        dup = cur.execute(
            "SELECT 1 FROM baas_iap_orders WHERE service_id=? AND receipt_hash=? AND status='delivered' LIMIT 1",
            (service_id, receipt_hash),
        ).fetchone()
        if dup and receipt_hash:
            raise ValueError("收据已使用")
        dev_ok = bool(cfg.get("dev_verify_always_ok")) and os.getenv("BAAS_ALLOW_DEV_IAP", "").strip().lower() in ("1", "true", "yes")
        verify_info: Dict[str, Any]
        if plat in ("dev", "development", "test", "") and not dev_ok:
            raise ValueError("开发环境验单未启用；仅测试部署可设置 BAAS_ALLOW_DEV_IAP=1")
        if dev_ok and plat in ("dev", "development", "test", ""):
            verify_info = {"platform": "dev", "transaction_id": receipt_hash, "product_id": str(row["product_id"] or "")}
        else:
            verify_info = verify_platform_receipt(
                plat or str(row["platform"] or "dev"),
                str(row["product_id"] or ""),
                str(receipt or ""),
                dict(cfg, _order_id=oid, _price_fen=int(product.get("price_fen") or
                     Decimal(str(product.get("price_cny") or 0)) * 100)),
                transaction_id=str(transaction_id or ""),
            )
            receipt_hash = hashlib.sha256(str(verify_info.get("transaction_id") or receipt or oid).encode()).hexdigest()[:32]
            dup2 = cur.execute(
                "SELECT 1 FROM baas_iap_orders WHERE service_id=? AND receipt_hash=? AND status='delivered' LIMIT 1",
                (service_id, receipt_hash),
            ).fetchone()
            if dup2:
                raise ValueError("交易号已使用")
        # Lock after provider I/O. Serialize first-purchase bonuses for the same player.
        cur.execute("UPDATE baas_players SET player_id=player_id WHERE service_id=? AND player_id=?",
                    (service_id, player_id))
        claimed = cur.execute(
            "UPDATE baas_iap_orders SET status='delivering' WHERE order_id=? AND status='pending' RETURNING order_id",
            (oid,),
        ).fetchone()
        if not claimed:
            latest = cur.execute("SELECT status,rewards_json FROM baas_iap_orders WHERE order_id=?", (oid,)).fetchone()
            if latest and latest["status"] == "delivered":
                return _json_load(latest["rewards_json"], {})
            raise ValueError("订单状态已变更，请重试")
        unique = cur.execute(
            "INSERT INTO baas_business_receipts(service_id,kind,reference,player_id) VALUES(?,?,?,?) "
            "ON CONFLICT DO NOTHING RETURNING reference",
            (service_id, "iap", receipt_hash, player_id),
        ).fetchone()
        if not unique:
            raise ValueError("交易号已使用")
        delivered_before = cur.execute(
            "SELECT 1 FROM baas_iap_orders WHERE service_id=? AND player_id=? AND product_id=? AND status='delivered' AND order_id<>? LIMIT 1",
            (service_id, player_id, str(row["product_id"] or ""), oid),
        ).fetchone()
        if product.get("once_only") and delivered_before:
            raise ValueError("该商品仅可购买一次")
        rewards: Dict[str, Any] = {}
        reward_map = dict(product.get("rewards") or {})
        from services.baas.projects import pack
        afk = pack(service_id) == "afk"
        for currency in (("gold", "diamond") if afk else ()):
            amount = int(product.get(currency + "_grant") or product.get(currency) or 0)
            if amount > 0 and currency not in reward_map:
                reward_map[currency] = amount
        if not delivered_before:
            for key, value in dict(product.get("first_bonus") or {}).items():
                reward_map[str(key)] = int(reward_map.get(str(key)) or 0) + int(value or 0)
        if reward_map:
            from services.baas.resource_service import grant_rewards
            granted = grant_rewards(cur, service_id, player_id, reward_map, strict=True)
            item_grants = []
            for grant in granted:
                if str(grant.get("type") or "") == "currency":
                    currency = str(grant.get("currency_id") or "")
                    if currency:
                        rewards[currency] = int(rewards.get(currency) or 0) + int(grant.get("amount") or 0)
                else:
                    item_grants.append(grant)
            if item_grants:
                rewards["items"] = item_grants
        vip_exp = int(product.get("vip_exp") or 0)
        unlock_bp = bool(product.get("unlock_battlepass_premium"))
        if not rewards and vip_exp <= 0 and not unlock_bp:
            raise ValueError("商品缺少可发放的奖励")
        if (vip_exp > 0 or unlock_bp) and not afk:
            raise ValueError("项目未安装该权益适配器")
        if vip_exp > 0 or unlock_bp:
            from services.baas.afk.afk_vip_service import add_vip_exp
            add_vip_exp(service_id, player_id, vip_exp, unlock_bp_premium=unlock_bp)
        now = _now_iso()
        result = {
            "order_id": oid,
            "status": "delivered",
            "rewards": rewards,
            "verified_at": now,
            "verify": verify_info,
        }
        cur.execute(
            """
            UPDATE baas_iap_orders SET status=?, receipt_hash=?, verified_at=?, rewards_json=?
            WHERE order_id=?
            """,
            ("delivered", receipt_hash, now, _json_dump(result), oid),
        )
    from services.baas.telemetry.emit import emit_safe

    emit_safe(
        service_id,
        "iap_delivered",
        player_id=player_id,
        props={"order_id": oid, "product_id": str(row["product_id"] or "")},
    )
    return result

def player_orders(service_id: str, player_id: str):
    with get_cursor() as cur:
        rows = cur.execute(
            "SELECT order_id,product_id,platform,status,created_at,verified_at FROM baas_iap_orders "
            "WHERE service_id=? AND player_id=? ORDER BY created_at DESC LIMIT 100", (service_id, player_id),
        ).fetchall()
    return [dict(row) for row in rows]
