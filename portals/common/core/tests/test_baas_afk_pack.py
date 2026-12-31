# -*- coding: utf-8 -*-
"""AFK pack: gacha, hero, idle, tower, iap integration tests."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
import sys
import unittest

_CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

os.environ.setdefault("APK_DEBUG", "false")
os.environ.setdefault("FORCE_LOGIN", "false")

from config import load_dotenv

load_dotenv()

from app_new import app  # noqa: F401

from models.db import get_cursor
from services.baas import auth_service, resource_service, hero_service, idle_service, iap_service, pve_service, tower_service, afk_friend_service
from services.baas import inventory_service
from services.baas.afk import afk_growth_service
from services.baas.battle_antifraud import compute_replay_hash
from services.baas.projects.afk.config import feature_configs as default_feature_configs
from services.baas.wallet_helpers import credit_wallet

_TEST_PROJECT = "test_baas_afk_pack_proj"
_GAME_ID = "baas-afk-pack-game"
_GAME_KEY = "baas-afk-pack-key-secret"


class BaasAfkPackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service, update_service

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS AFK Pack Test",
            "game_id": _GAME_ID,
            "game_key": _GAME_KEY,
            "server_mode": "casual_baas",
            "status": "active",
            "created_by": "admin",
        }
        projects_repo.upsert_project(_TEST_PROJECT, projects_db[_TEST_PROJECT])
        svc, cls.api_secret = ensure_service(_TEST_PROJECT, "development", actor="admin")
        cls.service_id = svc["service_id"]
        flags = {k: True for k in ("login", "hero", "gacha", "idle", "tower", "iap", "pve", "economy", "inventory")}
        test_configs = default_feature_configs()
        test_configs["economy"].update(outputs=["hero.1"], actions={
            "recruit": {"pool": "fixture", "cost": {"diamond": 1},
                        "outcomes": [{"weight": 1, "grant": {"hero.1": 1}}]}})
        test_configs["iap"]["dev_verify_always_ok"] = True
        update_service(
            _TEST_PROJECT,
            cls.service_id,
            {"feature_flags": flags, "feature_configs": test_configs},
            actor="admin",
        )
        os.environ["BAAS_ALLOW_DEV_IAP"] = "1"
        login = auth_service.guest_login(cls.service_id, display_name="afk_tester")
        cls.player_id = login["player_id"]
        with get_cursor() as cur:
            credit_wallet(cur, cls.service_id, cls.player_id, "diamond", 10000)
            credit_wallet(cur, cls.service_id, cls.player_id, "gold", 100000)

    def test_gacha_pull_grants_hero(self):
        pull = resource_service.resources(self.service_id, self.player_id, action="recruit", request_id=uuid.uuid4().hex)
        self.assertEqual({"hero.1": 1}, pull["awarded"])
        roster = hero_service.get_roster(self.service_id, self.player_id)
        self.assertGreaterEqual(roster["count"], 1)

    def test_hero_level_up(self):
        resource_service.resources(self.service_id, self.player_id, action="recruit", request_id=uuid.uuid4().hex)
        roster = hero_service.get_roster(self.service_id, self.player_id)
        if not roster["heroes"]:
            self.skipTest("no hero from gacha")
        hid = roster["heroes"][0]["hero_id"]
        up = hero_service.level_up(self.service_id, self.player_id, hid)
        self.assertGreaterEqual(up["level"], 2)

    def test_idle_claim_after_pve_clear(self):
        team = {"heroes": [1, 2, 3]}
        start = pve_service.start_battle(self.service_id, self.player_id, "AFK_01_01", team=team)
        seed = int(start["seed"])
        win = True
        stars = 1
        ticks = 20
        checksum = hashlib.sha256(f"{seed}:AFK_01_01:{int(win)}:{stars}".encode()).hexdigest()[:16]
        replay_hash = compute_replay_hash(seed=seed, battle_type="pve", team=team, win=win, ticks=ticks)
        pve_service.settle_battle(
            self.service_id,
            self.player_id,
            start["battle_id"],
            win=win,
            stars=stars,
            duration_ms=5000,
            checksum=checksum,
            replay_hash=replay_hash,
            replay_ticks=ticks,
        )
        with get_cursor() as cur:
            cur.execute(
                """
                INSERT INTO baas_idle_state (service_id, player_id, last_claim_at, updated_at)
                VALUES (?,?,?,?)
                ON CONFLICT(service_id, player_id) DO UPDATE SET last_claim_at=excluded.last_claim_at
                """,
                (self.service_id, self.player_id, "2020-01-01T00:00:00Z", "2020-01-01T00:00:00Z"),
            )
        status = idle_service.get_status(self.service_id, self.player_id)
        self.assertTrue(status.get("eligible"))
        claim = idle_service.claim(self.service_id, self.player_id)
        self.assertGreater(claim.get("claimed_gold", 0), 0)

    def test_tower_floor_progression(self):
        team = {"heroes": [1, 2, 3]}
        start = tower_service.start_battle(self.service_id, self.player_id, "main", 1, team=team)
        stage_key = "main:1"
        seed = int(start["seed"])
        result = tower_service.settle_battle(
            self.service_id,
            self.player_id,
            start["battle_id"],
            win=False,
            stars=0,
            duration_ms=1,
            checksum="forged",
            replay_hash="forged",
            replay_ticks=0,
        )
        self.assertTrue(result.get("win"))
        self.assertFalse(result.get("client_report", {}).get("win"))
        prog = tower_service.get_progress(self.service_id, self.player_id, "main")
        self.assertEqual(prog["current_floor"], 1)

    def test_iap_dev_receipt_requires_explicit_runtime_switch(self):
        original = os.environ.pop("BAAS_ALLOW_DEV_IAP", None)
        try:
            order = iap_service.create_order(self.service_id, self.player_id, "iap_diamond_300", platform="dev")
            with self.assertRaises(ValueError):
                iap_service.verify_and_deliver(self.service_id, self.player_id, order["order_id"], receipt="forbidden-dev-receipt")
        finally:
            if original is not None:
                os.environ["BAAS_ALLOW_DEV_IAP"] = original

    def test_order_channel_replay_and_history(self):
        from unittest.mock import patch
        from uuid import uuid4
        args = self.service_id, self.player_id, "iap_diamond_300"
        order = iap_service.create_order(*args, platform="dev")
        verify = self.service_id, self.player_id, order["order_id"]
        with self.assertRaises(ValueError):
            iap_service.verify_and_deliver(*verify, platform="apple")
        receipt = uuid4().hex
        with patch.dict("os.environ", {"BAAS_ALLOW_DEV_IAP": "1"}):
            issued = iap_service.verify_and_deliver(*verify, receipt=receipt)
            self.assertEqual(issued, iap_service.verify_and_deliver(*verify, receipt=receipt))
            another = iap_service.create_order(*args, platform="dev")
            with self.assertRaises(ValueError):
                iap_service.verify_and_deliver(*verify[:2], another["order_id"], receipt=receipt)
        history = {x["order_id"]: x["status"] for x in iap_service.player_orders(*verify[:2])}
        self.assertEqual(history[verify[2]], "delivered")
        self.assertEqual(history[another["order_id"]], "pending")

    def test_provider_receipt_contracts(self):
        from unittest.mock import patch
        from services.baas.iap_verify import verify_platform_receipt
        cfg = {"apple_bundle_id": "game.test", "apple_shared_secret": "fixture", "apple_sandbox": True}
        row = {"product_id": "sku", "transaction_id": "purchase"}
        reply = {"status": 0, "environment": "Sandbox", "receipt": {"bundle_id": "game.test", "in_app": [row]}}
        with patch("services.baas.iap_verify._post_json", return_value=reply):
            self.assertEqual(verify_platform_receipt("apple", "sku", "fixture", cfg)["transaction_id"], "purchase")
            with self.assertRaises(ValueError):
                verify_platform_receipt("apple", "sku", "fixture", dict(cfg, apple_sandbox=False))
            with self.assertRaises(ValueError):
                verify_platform_receipt("apple", "different", "fixture", cfg)
        wx = dict(wechat_app_id="game", wechat_mch_id="123", _order_id="o1", _price_fen=600)
        result = dict(trade_state="SUCCESS", out_trade_no="o1", appid="game", mchid="123",
                      amount={"total": 600, "currency": "CNY"}, transaction_id="purchase")
        with patch("services.baas.wechat_order.query_order", return_value=result):
            self.assertEqual(verify_platform_receipt("wechat", "sku", "", wx)["transaction_id"], "purchase")
            for bad in (dict(_order_id="other"), dict(_price_fen=601), dict(wechat_mch_id="124")):
                with self.assertRaises(ValueError):
                    verify_platform_receipt("wechat", "sku", "", dict(wx, **bad))

    def test_retry_failed_delivery_and_deduplicate(self):
        from unittest.mock import patch

        def order():
            return iap_service.create_order(self.service_id, self.player_id, "iap_diamond_60", platform="dev")["order_id"]

        oid = order()

        def deliver(target):
            return iap_service.verify_and_deliver(self.service_id, self.player_id, target, receipt=oid)

        with patch("services.baas.afk.afk_reward_grants.grant_rewards", side_effect=ValueError("grant failed")):
            with self.assertRaises(ValueError):
                deliver(oid)
        history = iap_service.player_orders(self.service_id, self.player_id)
        self.assertEqual(next(x["status"] for x in history if x["order_id"] == oid), "pending")
        result = deliver(oid)
        self.assertEqual(result["status"], "delivered")
        self.assertEqual(deliver(oid), result)
        with self.assertRaises(ValueError):
            deliver(order())

    def test_wechat_signed_lookup(self):
        import base64
        import tempfile
        import time
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        from services.baas import wechat_order

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with tempfile.TemporaryDirectory() as tmp:
            private, public = Path(tmp) / "merchant.pem", Path(tmp) / "platform.pem"
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                   serialization.NoEncryption()))
            public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                              serialization.PublicFormat.SubjectPublicKeyInfo))
            env = dict(WX_PAY_MERCHANT_SERIAL="serial", WX_PAY_PRIVATE_KEY_FILE=str(private),
                       WX_PAY_PUBLIC_KEY_FILE=str(public), WX_PAY_PUBLIC_KEY_ID="platform")
            ts, body = str(int(time.time())), b'{"trade_state":"SUCCESS"}'
            signed = key.sign((ts + "\nnonce\n").encode() + body + b"\n", padding.PKCS1v15(), hashes.SHA256())
            response = SimpleNamespace(status_code=200, content=body, headers={
                "Wechatpay-Timestamp": ts, "Wechatpay-Nonce": "nonce", "Wechatpay-Serial": "platform",
                "Wechatpay-Signature": base64.b64encode(signed).decode()})
            with patch.dict(os.environ, env), patch.object(wechat_order.requests, "get", return_value=response):
                self.assertEqual(wechat_order.query_order("iap_1", "123")["trade_state"], "SUCCESS")
                response.content = b'{}'
                with self.assertRaises(ValueError):
                    wechat_order.query_order("iap_1", "123")

    def test_iap_dev_verify(self):
        order = iap_service.create_order(self.service_id, self.player_id, "iap_diamond_60", platform="dev")
        receipt = f"dev-receipt-{order['order_id']}"
        delivered = iap_service.verify_and_deliver(
            self.service_id, self.player_id, order["order_id"], receipt=receipt
        )
        self.assertEqual(delivered.get("status"), "delivered")
        self.assertGreater(delivered.get("rewards", {}).get("diamond", 0), 0)

    def test_equipment_enhance_and_star_up(self):
        resource_service.resources(self.service_id, self.player_id, action="recruit", request_id=uuid.uuid4().hex)
        roster = hero_service.get_roster(self.service_id, self.player_id)
        if not roster["heroes"]:
            self.skipTest("no hero")
        hid = roster["heroes"][0]["hero_id"]
        with get_cursor() as cur:
            inventory_service.grant_item(cur, self.service_id, self.player_id, "enhance_stone", quantity=20)
            inventory_service.grant_item(cur, self.service_id, self.player_id, "star_up_crystal", quantity=10)
            cur.execute(
                "UPDATE baas_player_heroes SET shards=? WHERE service_id=? AND player_id=? AND hero_id=?",
                (500, self.service_id, self.player_id, hid),
            )
        eq = afk_growth_service.get_equipment_state(self.service_id, self.player_id)
        self.assertGreaterEqual(len(eq.get("equipment") or []), 8)
        enh = afk_growth_service.enhance_equipment(self.service_id, self.player_id, "weapon")
        self.assertGreaterEqual(enh.get("enhance_level", 0), 1)
        star = afk_growth_service.star_up_hero(self.service_id, self.player_id, hid, use_crystal=True)
        self.assertGreaterEqual(star.get("star", 1), 2)

    def test_tower_assist_uses_friend_owned_hero_only(self):
        friend = auth_service.guest_login(self.service_id, display_name="assist_friend")
        friend_id = friend["player_id"]
        friend_roster = hero_service.get_roster(self.service_id, friend_id)
        friend_hero = int(friend_roster["heroes"][0]["hero_id"])
        afk_friend_service.add_friend(self.service_id, self.player_id, friend_id)
        own_roster = hero_service.get_roster(self.service_id, self.player_id)
        team = {"heroes": [int(h["hero_id"]) for h in own_roster["heroes"][:3]]}
        floor = tower_service.get_progress(self.service_id, self.player_id, "main")["next_floor"]
        result = tower_service.start_battle_with_assist(
            self.service_id, self.player_id, "main", floor, team=team,
            assist_friend_id=friend_id, assist_hero_id=friend_hero,
        )
        self.assertTrue(result.get("assist_used"))
        self.assertGreater(result.get("assist_power", 0), 0)
        with self.assertRaises(ValueError):
            tower_service.start_battle_with_assist(
                self.service_id, self.player_id, "main", floor, team=team,
                assist_friend_id=friend_id, assist_hero_id=999999,
            )

    def test_dungeon_run_after_pve_unlock(self):
        for _ in range(5):
            resource_service.resources(self.service_id, self.player_id, action="recruit", request_id=uuid.uuid4().hex)
        roster = hero_service.get_roster(self.service_id, self.player_id)
        heroes = roster.get("heroes") or []
        if len(heroes) < 3:
            self.skipTest("need heroes")
        team_ids = [int(h["hero_id"]) for h in heroes[:3]]
        team = {"heroes": team_ids}
        start = pve_service.start_battle(self.service_id, self.player_id, "AFK_01_01", team=team)
        seed = int(start["seed"])
        checksum = hashlib.sha256(f"{seed}:AFK_01_01:1:1".encode()).hexdigest()[:16]
        replay_hash = compute_replay_hash(seed=seed, battle_type="pve", team=team, win=True, ticks=20)
        pve_service.settle_battle(
            self.service_id, self.player_id, start["battle_id"],
            win=True, stars=1, duration_ms=5000, checksum=checksum, replay_hash=replay_hash, replay_ticks=20,
        )
        with get_cursor() as cur:
            for sid in [f"AFK_{ch:02d}_{lv:02d}" for ch in range(1, 3) for lv in range(1, 11)]:
                cur.execute(
                    """
                    INSERT INTO baas_chapter_progress (service_id, player_id, stage_id, stars, best_time_ms, cleared, updated_at)
                    VALUES (?,?,?,?,?,?,?)
                    ON CONFLICT(service_id, player_id, stage_id) DO UPDATE SET cleared=1
                    """,
                    (self.service_id, self.player_id, sid, 3, 0, 1, "2026-01-01T00:00:00Z"),
                )
            for hid in team_ids:
                cur.execute(
                    "UPDATE baas_player_heroes SET level=80 WHERE service_id=? AND player_id=? AND hero_id=?",
                    (self.service_id, self.player_id, hid),
                )
            credit_wallet(cur, self.service_id, self.player_id, "gold", 500000)
        dgs = afk_growth_service.list_dungeons_status(self.service_id, self.player_id)
        solo_gold = next((d for d in dgs.get("dungeons") or [] if d.get("id") == "solo_gold"), None)
        if not solo_gold or not solo_gold.get("unlocked"):
            self.skipTest("solo_gold not unlocked in config")
        result = afk_growth_service.run_dungeon(self.service_id, self.player_id, "solo_gold", team=team)
        self.assertIn("rewards", result)


if __name__ == "__main__":
    unittest.main()
