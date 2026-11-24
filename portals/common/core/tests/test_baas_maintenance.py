# -*- coding: utf-8 -*-
"""BaaS whole-service maintenance gate."""

from __future__ import annotations

import json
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


_TEST_PROJECT = "test_baas_maint_proj"
_GAME_ID = "baas-maint-game"
_GAME_KEY = "baas-maint-key-secret"


class BaasMaintenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service, rotate_api_secret

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS Maint Test",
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
        from services.baas import maintenance_service

        maintenance_service.set_maintenance(
            self.service_id,
            {"enabled": False, "message": "服务器维护中，请稍后再试"},
            actor="test",
        )

    def _headers(self):
        return {"X-Baas-Api-Key": self.api_secret, "Content-Type": "application/json"}

    def test_guest_blocked_then_restored(self):
        from services.baas import maintenance_service

        maintenance_service.set_maintenance(
            self.service_id,
            {"enabled": True, "message": "停服升级"},
            actor="test",
        )
        blocked = self.client.post(
            f"/api/baas/v1/{self.service_id}/auth/guest",
            headers=self._headers(),
            data=json.dumps({"display_name": "m"}),
        )
        self.assertIn(blocked.status_code, (403, 503))
        body = blocked.get_json()
        self.assertEqual(body.get("error_code"), "BAAS_MAINTENANCE")

        boot = self.client.get(
            "/api/public/baas-bootstrap",
            query_string={
                "game_id": _GAME_ID,
                "game_key": _GAME_KEY,
                "env": "development",
                "service_id": self.service_id,
            },
        )
        self.assertTrue(boot.get_json().get("maintenance", {}).get("enabled"))
        self.assertIn("停服", boot.get_json().get("maintenance", {}).get("message") or "")

        # time still readable
        time_ok = self.client.get(
            f"/api/baas/v1/{self.service_id}/time",
            headers={"X-Baas-Api-Key": self.api_secret},
        )
        self.assertEqual(time_ok.status_code, 200)

        maintenance_service.set_maintenance(self.service_id, {"enabled": False}, actor="test")
        restored = self.client.post(
            f"/api/baas/v1/{self.service_id}/auth/guest",
            headers=self._headers(),
            data=json.dumps({"display_name": "m2"}),
        )
        self.assertEqual(restored.status_code, 200)
        self.assertTrue(restored.get_json().get("ok"))


if __name__ == "__main__":
    unittest.main()
