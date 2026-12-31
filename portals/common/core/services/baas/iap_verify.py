# -*- coding: utf-8 -*-
"""IAP 平台验单：Apple App Store / 微信小游戏支付。"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict


def _post_json(url: str, payload: Dict[str, Any], *, timeout: int = 15) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def verify_apple_receipt(receipt: str, product_id: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """调用 Apple verifyReceipt；sandbox 失败时自动重试 production。"""
    secret = str(cfg.get("apple_shared_secret") or "").strip()
    if not secret:
        raise ValueError("Apple shared secret 未配置")
    body = str(receipt or "").strip()
    if not body:
        raise ValueError("Apple 收据为空")
    sandbox_url = "https://sandbox.itunes.apple.com/verifyReceipt"
    prod_url = "https://buy.itunes.apple.com/verifyReceipt"
    payload = {"receipt-data": body, "password": secret, "exclude-old-transactions": True}
    prefer_sandbox = bool(cfg.get("apple_sandbox", True))
    first_url = sandbox_url if prefer_sandbox else prod_url
    second_url = prod_url if prefer_sandbox else sandbox_url
    result = _post_json(first_url, payload)
    status = int(result.get("status", -1))
    # 21007: sandbox receipt sent to production
    # 21008: production receipt sent to sandbox
    if status in (21007, 21008):
        result = _post_json(second_url, payload)
        status = int(result.get("status", -1))
    if status != 0:
        raise ValueError(f"Apple 验单失败 status={status}")
    receipt_info = result.get("receipt") or {}
    bundle = str(cfg.get("apple_bundle_id") or "").strip()
    if not bundle or receipt_info.get("bundle_id") != bundle:
        raise ValueError("Apple 应用标识不匹配")
    if result.get("environment") != ("Sandbox" if prefer_sandbox else "Production"):
        raise ValueError("Apple 收据环境不匹配")
    in_app = list(receipt_info.get("in_app") or [])
    if not in_app and result.get("latest_receipt_info"):
        in_app = list(result.get("latest_receipt_info") or [])
    pid = str(product_id or "").strip()
    matched = [row for row in in_app if str(row.get("product_id") or "") == pid]
    if not matched:
        raise ValueError("Apple 收据中未找到对应商品")
    requested = str(cfg.get("_transaction_id") or "")
    if requested:
        matched = [x for x in matched if x.get("transaction_id") == requested]
    if len(matched) != 1:
        raise ValueError("请指定与订单对应的 Apple 交易号")
    tx = matched[0]
    tx_id = str(tx.get("transaction_id") or "")
    if not tx_id or tx.get("cancellation_date") or tx.get("cancellation_date_ms") or str(tx.get("quantity", 1)) != "1":
        raise ValueError("Apple 交易无效")
    return {"platform": "apple", "transaction_id": tx_id, "product_id": pid, "raw_status": status}


def verify_wechat_order(
    *,
    transaction_id: str,
    product_id: str,
    cfg: Dict[str, Any],
    receipt: str = "",
) -> Dict[str, Any]:
    from services.baas.wechat_order import query_order
    app_id = str(cfg.get("wechat_app_id") or "")
    merchant = str(cfg.get("wechat_mch_id") or "")
    oid = str(cfg.get("_order_id") or "")
    cents = cfg.get("_price_fen", 0)
    if not app_id or not merchant or not oid or cents <= 0:
        raise ValueError("微信支付缺少应用、商户、订单或价格")
    result = query_order(oid, merchant)
    amount = result.get("amount") or {}
    tx_id = result.get("transaction_id")
    if (result.get("trade_state") != "SUCCESS" or result.get("out_trade_no") != oid
            or result.get("appid") != app_id or result.get("mchid") != merchant
            or amount.get("currency") != "CNY" or amount.get("total") != cents
            or not tx_id or (transaction_id and tx_id != transaction_id)):
        raise ValueError("微信交易状态或订单信息不匹配")
    return {"platform": "wechat", "transaction_id": tx_id, "product_id": product_id}


def verify_platform_receipt(
    platform: str,
    product_id: str,
    receipt: str,
    cfg: Dict[str, Any],
    *,
    transaction_id: str = "",
) -> Dict[str, Any]:
    plat = str(platform or "dev").strip().lower()
    if plat in ("dev", "development", "test"):
        if not bool(cfg.get("dev_verify_always_ok")):
            raise ValueError("开发环境验单未启用")
        return {"platform": "dev", "transaction_id": transaction_id or receipt or "dev", "product_id": product_id}
    if plat in ("apple", "ios", "appstore"):
        return verify_apple_receipt(receipt, product_id, dict(cfg, _transaction_id=transaction_id))
    if plat in ("wechat", "wx", "weixin"):
        return verify_wechat_order(transaction_id=transaction_id, product_id=product_id, cfg=cfg, receipt=receipt)
    raise ValueError(f"不支持的 IAP 平台: {platform}")
