# -*- coding: utf-8 -*-
"""BaaS remote config since_version short-circuit."""

from __future__ import annotations

import os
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


_TEST_PROJECT = "test_baas_rc_proj"
_GAME_ID = "baas-rc-game"
_GAME_KEY = "baas-rc-key-secret"


class BaasRemoteConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service, rotate_api_secret

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS RC Test",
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

    def _headers(self):
        return {"X-Baas-Api-Key": self.api_secret}

    def test_put_bumps_version_and_since_short_circuits(self):
        from services.baas import remote_config_service

        first = remote_config_service.put_remote_config(
            self.service_id, {"promo": True}, actor="test"
        )
        v1 = int(first["version"])
        full = self.client.get(
            f"/api/baas/v1/{self.service_id}/remote-config",
            headers=self._headers(),
            query_string={"since_version": 0},
        )
        self.assertEqual(full.status_code, 200)
        data = full.get_json()["data"]
        self.assertFalse(data.get("unchanged"))
        self.assertEqual(data.get("version"), v1)
        self.assertEqual(data.get("payload", {}).get("promo"), True)

        same = self.client.get(
            f"/api/baas/v1/{self.service_id}/remote-config",
            headers=self._headers(),
            query_string={"since_version": v1},
        )
        self.assertTrue(same.get_json()["data"].get("unchanged"))

        second = remote_config_service.put_remote_config(
            self.service_id, {"promo": False}, actor="test"
        )
        self.assertEqual(int(second["version"]), v1 + 1)


if __name__ == "__main__":
    unittest.main()
