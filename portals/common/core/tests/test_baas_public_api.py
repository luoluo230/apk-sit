# -*- coding: utf-8 -*-
"""BaaS public API integration tests."""

from __future__ import annotations

import json
import os
import sys
import unittest
import uuid

_CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

os.environ.setdefault("APK_DEBUG", "false")
os.environ.setdefault("FORCE_LOGIN", "false")

from config import load_dotenv

load_dotenv()

from app_new import app  # noqa: F401


_TEST_PROJECT = "test_baas_public_proj"
_GAME_ID = "baas-public-game"
_GAME_KEY = "baas-public-key-secret"


class BaasPublicApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS Public Test",
            "game_id": _GAME_ID,
            "game_key": _GAME_KEY,
            "server_mode": "casual_baas",
            "status": "active",
            "created_by": "admin",
        }
        projects_repo.upsert_project(_TEST_PROJECT, projects_db[_TEST_PROJECT])
        svc, cls.api_secret = ensure_service(_TEST_PROJECT, "development", actor="admin")
        cls.service_id = svc["service_id"]
        if not cls.api_secret:
            from services.baas.service_crud import rotate_api_secret

            cls.api_secret, _ = rotate_api_secret(_TEST_PROJECT, cls.service_id)

    def setUp(self):
        self.client = app.test_client()
        app.config["WTF_CSRF_ENABLED"] = False

    def _headers(self):
        return {
            "X-Baas-Api-Key": self.api_secret,
            "Content-Type": "application/json",
        }

    def test_project_only_routes_are_closed_before_player_access(self):
        base = f"/api/baas/v1/{self.service_id}"
        for method, path in [("GET", "afk/home"), ("GET", "friends"), ("GET", "growth/equipment"),
                             ("POST", "heroes/1/star-up"), ("POST", "heroes/1/talent")]:
            with self.subTest(path=path):
                response = self.client.open(f"{base}/{path}", method=method, headers=self._headers())
                self.assertLess(response.status_code, 500)
                self.assertFalse(response.get_json()["ok"])
                self.assertIn("项目未启用该扩展", response.get_json()["error"])

    def test_resource_routes_replace_legacy_commerce(self):
        registered = {rule.rule for rule in app.url_map.iter_rules()}
        root = "/api/baas/v1/<service_id>/"
        for path in ("shop/catalog", "shop/purchase", "shop/wallet", "guild/shop/purchase",
                     "gacha/pools", "gacha/<pool_id>/pull", "gacha/<pool_id>/pity"):
            self.assertNotIn(root + path, registered)
        for path in ("economy/resources", "economy/settle"):
            self.assertIn(root + path, registered)

    def test_auth_missing_key_returns_error_code(self):
        resp = self.client.post(
            f"/api/baas/v1/{self.service_id}/auth/guest",
            headers={"Content-Type": "application/json"},
            data="{}",
        )
        self.assertEqual(resp.status_code, 401)
        body = resp.get_json()
        self.assertFalse(body.get("ok"))
        self.assertEqual(body.get("error_code"), "BAAS_AUTH_MISSING_KEY")
        self.assertIn("error", body)

    def test_baas_bootstrap(self):
        resp = self.client.get(
            "/api/public/baas-bootstrap",
            query_string={
                "game_id": _GAME_ID,
                "game_key": _GAME_KEY,
                "env": "development",
                "service_id": self.service_id,
            },
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertTrue(payload.get("ok"))
        self.assertEqual(payload.get("service_id"), self.service_id)
        self.assertIn("endpoints", payload)

    def test_bootstrap_rejects_service_from_another_environment(self):
        from services.baas.service_crud import ensure_service

        service, _ = ensure_service(_TEST_PROJECT, "testing", actor="admin")
        resp = self.client.get(
            "/api/public/client-bootstrap",
            query_string=dict(game_id=_GAME_ID, game_key=_GAME_KEY, env_key="development",
                              service_id=service["service_id"]),
        )
        self.assertFalse(resp.get_json().get("ok"))
        self.assertNotIn("public_api_base", resp.get_json())

    def test_password_realm_selection_and_resume(self):
        from services.baas import realm_service

        realm_service.ensure_default_realm(self.service_id)
        realm = realm_service.open_realm(self.service_id, name="Test Realm")["realm_id"]
        base = f"/api/baas/v1/{self.service_id}/auth"
        account = dict(username="user" + uuid.uuid4().hex[:8], password="Local-test-2026")
        headers = self._headers()
        headers["X-Baas-Realm-Id"] = "unknown-realm"
        invalid = self.client.post(base + "/register", headers=headers, json=account)
        self.assertFalse(invalid.get_json()["ok"])
        headers["X-Baas-Realm-Id"] = realm
        result = self.client.post(base + "/register", headers=headers, json=account).get_json()
        self.assertTrue(result["ok"], result.get("error"))
        self.assertEqual(result["data"]["realm_id"], realm)
        login = self.client.post(base + "/login", headers=self._headers(), json=account).get_json()
        self.assertTrue(login["ok"], login.get("error"))
        self.assertEqual(login["data"]["realm_id"], realm)

    def test_closed_realm_requires_reselection_and_all_closed_rolls_back(self):
        from services.baas import realm_service as realms
        from services.baas.bootstrap_service import build_baas_bootstrap
        from services.baas.service_crud import ensure_service

        svc, secret = ensure_service(_TEST_PROJECT, "realm-test", actor="admin")
        sid = svc["service_id"]
        if not secret:
            from services.baas.service_crud import rotate_api_secret
            secret, _ = rotate_api_secret(_TEST_PROJECT, sid)
        default = realms.ensure_default_realm(sid)["realm_id"]
        alt = realms.open_realm(sid, name="Extra")["realm_id"]
        guest = "g1_" + uuid.uuid4().hex
        headers = {"X-Baas-Api-Key": secret}
        def login(identity, rid=""):
            return self.client.post(f"/api/baas/v1/{sid}/auth/guest", headers=headers,
                                    json=dict(guest_id=identity, realm_id=rid)).get_json()

        first = login(guest, alt)["data"]
        realms.set_realm_status(sid, alt, "closed")
        self.assertFalse(login(guest)["ok"])
        self.assertFalse(login(guest, alt)["ok"])
        again = login(guest, default)["data"]
        self.assertEqual(first["player_id"], again["player_id"])
        realms.set_realm_status(sid, default, "closed")
        self.assertFalse(login("g1_" + uuid.uuid4().hex)["ok"])
        result = build_baas_bootstrap(project_id=_TEST_PROJECT, env_key="realm-test", service_id=sid)
        self.assertFalse(result["default_realm_id"])
        self.assertFalse(result["realms"])

    def test_password_auth_is_rate_limited_with_retry_header(self):
        from services import rate_limit

        base = f"/api/baas/v1/{self.service_id}"
        rate_limit._store.clear()
        try:
            for _ in range(rate_limit.LOGIN_LIMIT):
                response = self.client.post(
                    f"{base}/auth/login",
                    headers=self._headers(),
                    data=json.dumps({"username": "missing-account", "password": "bad-password"}),
                )
                self.assertNotEqual(429, response.status_code)
            blocked = self.client.post(
                f"{base}/auth/login",
                headers=self._headers(),
                data=json.dumps({"username": "missing-account", "password": "bad-password"}),
            )
            self.assertEqual(429, blocked.status_code)
            self.assertEqual("BAAS_AUTH_RATE_LIMITED", blocked.get_json()["error"]["code"])
            self.assertTrue(blocked.headers.get("Retry-After"))
        finally:
            rate_limit._store.clear()

    def test_password_login_does_not_enumerate_accounts(self):
        from services.baas import auth_service
        from services import rate_limit

        base = f"/api/baas/v1/{self.service_id}"
        username = "enum_" + uuid.uuid4().hex[:12]
        password = "secure-password"
        auth_service.register_password(self.service_id, username=username, password=password)
        rate_limit._store.clear()
        try:
            missing = self.client.post(
                f"{base}/auth/login", headers=self._headers(),
                data=json.dumps({"username": "missing-account", "password": password}),
            )
            wrong = self.client.post(
                f"{base}/auth/login", headers=self._headers(),
                data=json.dumps({"username": username, "password": "wrong-password"}),
            )
            self.assertEqual(missing.status_code, wrong.status_code)
            self.assertEqual(missing.get_json().get("error_code"), wrong.get_json().get("error_code"))
            self.assertEqual(missing.get_json()["error"], wrong.get_json()["error"])
        finally:
            rate_limit._store.clear()

    def test_provider_rejects_unbound_events(self):
        from unittest.mock import patch
        from services.baas import provider_service

        with patch.dict("os.environ", MA_PROVIDER_URL="https://fixture.invalid", MA_PROVIDER_KEY="fixture"), \
                patch.object(provider_service.requests, "post") as post:
            reply = post.return_value
            reply.status_code = 200
            fields = dict(service="s", operation="ad", channel="c", reference="bonus", player="p",
                          event_id="e", verified=True)
            reply.json.return_value = fields
            self.assertTrue(provider_service.exchange("s", "ad", "c", "proof", "p", "bonus"))
            for diff in (dict(player="other"), dict(reference="other"), dict(verified=False), dict(event_id="")):
                reply.json.return_value = dict(fields, **diff)
                with self.assertRaises(ValueError):
                    provider_service.exchange("s", "ad", "c", "proof", "p", "bonus")

    def test_sdk_login_and_ad_reward(self):
        from unittest.mock import patch
        from services.baas import provider_service

        base = f"/api/baas/v1/{self.service_id}"
        data = {"channel": "test", "proof": "fixture"}
        with patch.dict("os.environ", {"MA_PROVIDER_URL": "", "MA_PROVIDER_KEY": ""}):
            self.assertFalse(self.client.post(base + "/auth/provider", headers=self._headers(), json=data).get_json()["ok"])
        with patch.object(provider_service, "exchange", return_value=uuid.uuid4().hex):
            def login():
                return self.client.post(base + "/auth/provider", headers=self._headers(), json=data).get_json()["data"]
            first = login()
            second = login()
            self.assertEqual(first["player_id"], second["player_id"])
            headers = dict(self._headers(), Authorization="Bearer " + second["token"])
            headers["X-Baas-Player-Id"] = second["player_id"]
            rewards = {"currencies": [{"id": "gold"}], "ad_rewards": {"bonus": {"currency": "gold", "amount": 5}}}
            with patch.object(provider_service, "get_feature_config", return_value=rewards), patch.object(provider_service, "feature_enabled", return_value=True):
                def grant():
                    return self.client.post(base + "/ads/claim", headers=headers, json=dict(data, placement="bonus")).get_json()
                self.assertEqual(grant()["data"]["amount"], 5)
                self.assertFalse(grant()["ok"])

    def test_concurrent_cloudsave_and_logout(self):
        from concurrent.futures import ThreadPoolExecutor

        base = f"/api/baas/v1/{self.service_id}"
        guest = self.client.post(f"{base}/auth/guest", headers=self._headers(), data="{}").get_json()["data"]
        headers = self._headers()
        headers["Authorization"] = "Bearer " + guest["token"]
        headers["X-Baas-Player-Id"] = guest["player_id"]
        url = f"{base}/cloudsave/race"

        def save(index):
            with app.test_client() as client:
                payload = json.dumps({"value": {"index": index}, "expected_version": 0})
                return client.put(url, headers=headers, data=payload).get_json()

        with ThreadPoolExecutor(max_workers=8) as pool:
            replies = list(pool.map(save, range(8)))
        winners = [i for i, reply in enumerate(replies) if reply["ok"]]
        self.assertEqual(len(winners), 1)
        for reply in replies:
            if not reply["ok"]:
                self.assertIn("版本冲突", str(reply))
        data = self.client.get(url, headers=headers).get_json()["data"]
        self.assertEqual((data["version"], data["value"]["index"]), (1, winners[0]))
        self.assertTrue(self.client.post(f"{base}/auth/logout", headers=headers, data="{}").get_json()["ok"])
        self.assertFalse(self.client.get(url, headers=headers).get_json()["ok"])

    def test_guest_login_announce_mail_cloudsave_flow(self):
        base = f"/api/baas/v1/{self.service_id}"
        login_resp = self.client.post(
            f"{base}/auth/guest",
            headers=self._headers(),
            data=json.dumps({"display_name": "P1"}),
        )
        self.assertEqual(login_resp.status_code, 200)
        login = login_resp.get_json()["data"]
        player_headers = dict(self._headers())
        player_headers["Authorization"] = f"Bearer {login['token']}"
        player_headers["X-Baas-Player-Id"] = login["player_id"]

        ann = self.client.get(f"{base}/announcements/active", headers=self._headers())
        self.assertEqual(ann.status_code, 200)
        self.assertTrue(ann.get_json().get("ok"))

        mail = self.client.get(f"{base}/mail/inbox", headers=player_headers)
        self.assertEqual(mail.status_code, 200)
        self.assertTrue(mail.get_json().get("ok"))

        save = self.client.put(
            f"{base}/cloudsave/profile",
            headers=player_headers,
            data=json.dumps({"value": {"level": 1}}),
        )
        self.assertEqual(save.status_code, 200)
        self.assertTrue(save.get_json().get("ok"))

        load = self.client.get(f"{base}/cloudsave/profile", headers=player_headers)
        self.assertEqual(load.status_code, 200)
        body = load.get_json()["data"]
        self.assertEqual((body.get("value") or {}).get("level"), 1)

    def test_pvp_matchmake_and_frame_fanout(self):
        from models.db import get_cursor, init_db
        from services.baas import room_service

        init_db()
        with get_cursor() as cur:
            cur.execute(
                "UPDATE baas_services SET feature_flags=? WHERE service_id=?",
                ('{"login":true,"cloudsave":true,"mail":true,"announce":true,"pvp":true}', self.service_id),
            )

        room_service._rooms.clear()
        room_service._replays.clear()
        base = f"/api/baas/v1/{self.service_id}"

        def guest(name: str):
            resp = self.client.post(
                f"{base}/auth/guest",
                headers=self._headers(),
                data=json.dumps({"display_name": name}),
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()["data"]
            headers = dict(self._headers())
            headers["Authorization"] = f"Bearer {data['token']}"
            headers["X-Baas-Player-Id"] = data["player_id"]
            return data, headers

        p1, h1 = guest("FanA")
        p2, h2 = guest("FanB")

        m1 = self.client.post(f"{base}/pvp/matchmake", headers=h1, data=json.dumps({"battle_mode": "pvp_1v1"}))
        self.assertEqual(m1.status_code, 200)
        room1 = m1.get_json()["data"]
        room_id = room1["room_id"]

        m2 = self.client.post(f"{base}/pvp/matchmake", headers=h2, data=json.dumps({"battle_mode": "pvp_1v1"}))
        self.assertEqual(m2.status_code, 200)
        room2 = m2.get_json()["data"]
        self.assertEqual(room2["room_id"], room_id)
        self.assertEqual(room2["status"], "ready")

        start = self.client.post(f"{base}/rooms/{room_id}/start-battle", headers=h1, data=json.dumps({}))
        self.assertEqual(start.status_code, 200)
        self.assertEqual(start.get_json()["data"]["status"], "active")

        push = self.client.post(
            f"{base}/rooms/{room_id}/frames",
            headers=h1,
            data=json.dumps({"frame": {"action": "move", "x": 3}}),
        )
        self.assertEqual(push.status_code, 200)

        poll = self.client.get(
            f"{base}/rooms/{room_id}/frames?since_seq=0&wait_ms=2000",
            headers={**self._headers(), "X-Baas-Player-Id": p2["player_id"]},
        )
        self.assertEqual(poll.status_code, 200)
        polled = poll.get_json()["data"]
        frames = polled.get("frames") or []
        self.assertTrue(frames)
        self.assertEqual(frames[0].get("player_id"), p1["player_id"])

        finish = self.client.post(
            f"{base}/rooms/{room_id}/finish-battle",
            headers=h1,
            data=json.dumps({"result": {"winner": p1["player_id"]}}),
        )
        self.assertEqual(finish.status_code, 200)
        self.assertEqual(finish.get_json()["data"]["status"], "finished")


if __name__ == "__main__":
    unittest.main()
