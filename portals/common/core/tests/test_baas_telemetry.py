# -*- coding: utf-8 -*-
"""BaaS telemetry ingest + feature noop."""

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


_TEST_PROJECT = "test_baas_tel_proj"
_GAME_ID = "baas-tel-game"
_GAME_KEY = "baas-tel-key-secret"


class BaasTelemetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service, rotate_api_secret

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS Tel Test",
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
        return {"X-Baas-Api-Key": self.api_secret, "Content-Type": "application/json"}

    def test_ingest_and_summary(self):
        resp = self.client.post(
            f"/api/baas/v1/{self.service_id}/telemetry/events",
            headers=self._headers(),
            data=json.dumps(
                {
                    "events": [
                        {"name": "tutorial_start", "props": {"step": 1}},
                        {"name": "tutorial_start", "props": {"step": 2}},
                        {"name": "purchase_click", "props": {}},
                    ]
                }
            ),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["data"].get("accepted"), 3)

        from services.baas import telemetry_service

        summary = telemetry_service.summarize(self.service_id, hours=24)
        names = {row["event_name"]: row["count"] for row in summary.get("by_event") or []}
        self.assertGreaterEqual(names.get("tutorial_start", 0), 2)

    def test_batch_limit(self):
        events = [{"name": f"e{i}"} for i in range(51)]
        resp = self.client.post(
            f"/api/baas/v1/{self.service_id}/telemetry/events",
            headers=self._headers(),
            data=json.dumps({"events": events}),
        )
        self.assertEqual(resp.status_code, 400)

    def test_feature_off_noop(self):
        from services.baas import telemetry_service
        from unittest import mock

        with mock.patch("services.baas.telemetry_service.feature_enabled", return_value=False):
            out = telemetry_service.ingest_events(
                self.service_id, [{"name": "x"}], player_id="", realm_id="", ip=""
            )
        self.assertTrue(out.get("noop"))
        self.assertEqual(out.get("accepted"), 0)


if __name__ == "__main__":
    unittest.main()
