"""Merchant-side order lookup. Credentials are deployment secrets, never bootstrap data."""
import base64
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import quote

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding


def query_order(order_id: str, merchant: str) -> dict:
    if not re.fullmatch(r"[0-9A-Za-z_-]{1,32}", order_id) or not merchant.isdecimal():
        raise ValueError("微信支付订单号或商户号无效")
    try:
        serial = os.environ["WX_PAY_MERCHANT_SERIAL"]
        private = serialization.load_pem_private_key(Path(os.environ["WX_PAY_PRIVATE_KEY_FILE"]).read_bytes(), None)
        platform = serialization.load_pem_public_key(Path(os.environ["WX_PAY_PUBLIC_KEY_FILE"]).read_bytes())
        key_id = os.environ["WX_PAY_PUBLIC_KEY_ID"]
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise ValueError("微信支付商户或平台公钥配置缺失") from exc
    path = "/v3/pay/transactions/out-trade-no/" + quote(order_id, safe="") + "?mchid=" + merchant
    stamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    content = f"GET\n{path}\n{stamp}\n{nonce}\n\n".encode()
    signature = base64.b64encode(private.sign(content, padding.PKCS1v15(), hashes.SHA256())).decode()
    authorization = (f'WECHATPAY2-SHA256-RSA2048 mchid="{merchant}",nonce_str="{nonce}",'
                     f'timestamp="{stamp}",serial_no="{serial}",signature="{signature}"')
    try:
        response = requests.get("https://api.mch.weixin.qq.com" + path, timeout=10, allow_redirects=False,
                                headers={"Accept": "application/json", "Authorization": authorization,
                                         "Wechatpay-Serial": key_id})
        headers = response.headers
        ts = headers["Wechatpay-Timestamp"]
        if response.status_code != 200 or headers["Wechatpay-Serial"] != key_id or abs(time.time() - int(ts)) > 300:
            raise ValueError("未取得可信支付结果")
        message = (ts + "\n" + headers["Wechatpay-Nonce"] + "\n").encode() + response.content + b"\n"
        platform.verify(base64.b64decode(headers["Wechatpay-Signature"], validate=True),
                        message, padding.PKCS1v15(), hashes.SHA256())
        return json.loads(response.content)
    except Exception as exc:
        raise ValueError("微信支付查单或平台验签失败，请稍后重试") from exc
