# -*- coding: utf-8 -*-
"""BaaS clock / bootstrap time fields."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime

_CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

os.environ.setdefault("APK_DEBUG", "false")
os.environ.setdefault("FORCE_LOGIN", "false")

from config import load_dotenv

load_dotenv()

from app_new import app  # noqa: F401


_TEST_PROJECT = "test_baas_clock_proj"
_GAME_ID = "baas-clock-game"
_GAME_KEY = "baas-clock-key-secret"


class BaasClockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service, rotate_api_secret

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS Clock Test",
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
            cls.api_secret, _ = rotate_api_secret(_TEST_PROJECT, cls.service_id)

    def setUp(self):
        self.client = app.test_client()
        app.config["WTF_CSRF_ENABLED"] = False

    def test_now_payload_freeze(self):
        from datetime import timezone as dt_timezone
        from unittest import mock

        from services.baas import clock_service

        # 2024-10-27 05:53:20 +08:00
        fixed = datetime(2024, 10, 26, 21, 53, 20, tzinfo=dt_timezone.utc)
        with mock.patch.object(clock_service, "_tz_name", return_value="Asia/Shanghai"):
            payload = clock_service.now_payload(at=fixed)
        self.assertEqual(payload["server_time_unix_ms"], int(fixed.timestamp() * 1000))
        self.assertEqual(payload["timezone"], "Asia/Shanghai")
        self.assertIn("+08:00", payload["server_time_iso"])

    def test_bootstrap_and_time_share_fields(self):
        boot = self.client.get(
            "/api/public/baas-bootstrap",
            query_string={
                "game_id": _GAME_ID,
                "game_key": _GAME_KEY,
                "env": "development",
                "service_id": self.service_id,
            },
        )
        self.assertEqual(boot.status_code, 200)
        body = boot.get_json()
        self.assertTrue(body.get("ok"))
        self.assertIn("server_time_unix_ms", body)
        self.assertIsInstance(body.get("server_time_unix_ms"), int)
        self.assertIn("maintenance", body)
        self.assertIn("remote_config_version", body)

        time_resp = self.client.get(
            f"/api/baas/v1/{self.service_id}/time",
            headers={"X-Baas-Api-Key": self.api_secret},
        )
        self.assertEqual(time_resp.status_code, 200)
        data = time_resp.get_json().get("data") or {}
        for key in ("server_time_unix_ms", "server_time_iso", "timezone"):
            self.assertIn(key, data)


if __name__ == "__main__":
    unittest.main()
