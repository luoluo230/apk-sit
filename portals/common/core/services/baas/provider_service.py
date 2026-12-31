"""Exchange channel proofs through the deployment's server-side SDK verifier."""
import hashlib
import os
import re
from urllib.parse import urlparse

import requests

from models.db import get_cursor
from services.baas import auth_service as auth
from services.baas.service_crud import get_feature_config, feature_enabled
from services.baas.wallet_helpers import credit_wallet


def exchange(service, operation, channel, proof, player="", reference=""):
    url = os.getenv("MA_PROVIDER_URL", "")
    key = os.getenv("MA_PROVIDER_KEY", "")
    if not key or urlparse(url).scheme != "https":
        raise ValueError("渠道验证服务未配置")
    if not re.fullmatch(r"[a-z0-9_]{1,32}", channel) or not proof or len(proof) > 16384:
        raise ValueError("渠道凭据无效")
    args = dict(service=service, operation=operation, channel=channel, player=player, reference=reference)
    try:
        res = requests.post(url, headers={"Authorization": "Bearer " + key}, json=dict(args, proof=proof),
                            allow_redirects=False, timeout=8)
        data = res.json()
        if (res.status_code != 200 or data.get("verified") is not True
                or any(data.get(k) != v for k, v in args.items())):
            raise ValueError("verification failed")
        identity = data.get("subject" if operation == "login" else "event_id")
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("verification result incomplete")
        return hashlib.sha256((channel + ":" + identity).encode()).hexdigest()
    except (ValueError, requests.RequestException, AttributeError) as exc:
        raise ValueError("渠道验证未通过") from exc


def login(service, channel, proof):
    cfg = auth._ensure_login_enabled(service)
    identity = exchange(service, "login", channel, proof)
    with auth.players.transaction() as cur:
        row = auth.players.by_identity(cur, service, "sdk", identity)
        if row:
            auth._assert_not_banned(service, row["player_id"])
            return auth._refresh_token(cur, row, cfg)
        return auth._create_session(service, "sdk", identity, "Player", cfg)


def reward_ad(service, player, channel, placement, proof):
    config = get_feature_config(service, "economy")
    grant = (config.get("ad_rewards") or {}).get(placement, {})
    amount = int(grant.get("amount") or 0)
    currency = grant.get("currency")
    if (not feature_enabled(service, "economy") or amount < 1 or
            currency not in {c["id"] for c in config.get("currencies", [])}):
        raise ValueError("广告位未配置")
    event = exchange(service, "ad", channel, proof, player, placement)
    with get_cursor() as cur:
        unique = cur.execute(
            "INSERT INTO baas_business_receipts(service_id,kind,reference,player_id) VALUES(?,?,?,?) "
            "ON CONFLICT DO NOTHING RETURNING reference", (service, "ad", event, player),
        ).fetchone()
        if not unique:
            raise ValueError("广告奖励已发放")
        credit_wallet(cur, service, player, currency, amount)
    return {"currency": currency, "amount": amount}
