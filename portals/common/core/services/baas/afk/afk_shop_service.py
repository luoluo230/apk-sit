# -*- coding: utf-8 -*-
"""AFK shop catalog + purchase from baas_bundle shop tables."""

from __future__ import annotations

from typing import Any, Dict, List

from repositories import baas_wallets
from services.baas.afk.afk_config_loader import load_afk_bundle
from services.baas.afk.afk_reward_grants import grant_rewards
from services.baas.helpers import _now_iso, new_id
from services.baas.service_crud import feature_enabled, get_feature_config


class ProductNotFound(ValueError):
    """The economy catalog may own this product."""


def _shop_goods() -> List[Dict[str, Any]]:
    bundle = load_afk_bundle() or {}
    shop = bundle.get("shop") or {}
    shops = {str(s.get("shop_id") or ""): s for s in (shop.get("shops") or [])}
    out = []
    for g in shop.get("goods") or []:
        sid = str(g.get("shop_id") or "")
        shop_row = shops.get(sid, {})
        currency = str(shop_row.get("currency") or "gold")
        gid = str(g.get("goods_id") or "")
        out.append({
            "id": gid,
            "product_id": gid,
            "name": g.get("name_zh") or g.get("item_key") or gid,
            "shop_id": sid,
            "price": int(g.get("price") or 0),
            "currency_id": currency,
            "item_key": str(g.get("item_key") or ""),
            "quantity": int(g.get("count") or 1),
            "limit_per_refresh": int(g.get("limit_per_refresh") or 0),
            "unlock_stage": int(g.get("unlock_stage") or 0),
        })
    return out


def shop_catalog(service_id: str) -> List[Dict[str, Any]]:
    goods = _shop_goods()
    if goods:
        return goods
    cfg = get_feature_config(service_id, "economy")
    return list(cfg.get("products") or [])


def purchase(service_id: str, player_id: str, product_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "economy"):
        raise ValueError("经济系统未启用")
    pid = str(product_id or "").strip()
    product = next((p for p in shop_catalog(service_id) if str(p.get("id")) == pid), None)
    if not product:
        raise ProductNotFound("商品不存在")
    price = int(product.get("price") or 0)
    if price < 0:
        raise ValueError("商品价格不能为负数")
    try:
        from services.baas.afk.afk_vip_service import shop_discount_mul
        price = max(1, int(price * shop_discount_mul(service_id, player_id)))
    except Exception:
        pass
    currency = str(product.get("currency_id") or "gold")
    item_key = str(product.get("item_key") or "")
    qty = int(product.get("quantity") or 1)
    order_id = new_id("ord_")
    limit = int(product.get("limit_per_player") or 0)
    if item_key and qty <= 0:
        raise ValueError("商品数量无效")
    with baas_wallets.checkout(service_id, player_id, pid, currency, price, limit, order_id, _now_iso()) as cur:
        granted = grant_rewards(cur, service_id, player_id, {item_key: qty} if item_key else {}, strict=True)
    return {"order_id": order_id, "product_id": pid, "spent": price, "currency_id": currency, "grants": granted}
