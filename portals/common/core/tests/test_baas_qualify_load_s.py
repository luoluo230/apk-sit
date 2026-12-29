# -*- coding: utf-8 -*-
"""P4-02 load qualify fixture (short) + summary."""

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


_TEST_PROJECT = "test_p402_load_proj"
_GAME_ID = "p402-load-game"
_GAME_KEY = "p402-load-key-secret"


class QualifyLoadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service, rotate_api_secret

        projects_db[_TEST_PROJECT] = {
            "name": "P402 Load",
            "game_id": _GAME_ID,
            "game_key": _GAME_KEY,
            "server_mode": "casual_baas",
            "capacity_tier": "S",
            "status": "active",
            "created_by": "admin",
        }
        projects_repo.upsert_project(_TEST_PROJECT, projects_db[_TEST_PROJECT])
        svc, cls.api_secret = ensure_service(_TEST_PROJECT, "development", actor="admin")
        cls.service_id = svc["service_id"]
        if not cls.api_secret:
            cls.api_secret, _ = rotate_api_secret(_TEST_PROJECT, cls.service_id)

    def test_load_fixture_pass(self):
        from services.baas.qualify import report_store
        from services.baas.qualify.load_runner import run_load
        from services.baas.qualify.summary_service import build_summary
        from services.baas.qualify.contract_runner import FlaskClientAdapter, run_contract

        client = app.test_client()
        contract = run_contract(
            base_url="http://local.test",
            service_id=self.service_id,
            api_key=self.api_secret,
            game_id=_GAME_ID,
            game_key=_GAME_KEY,
            http=FlaskClientAdapter(client),
        )
        report_store.save_report(self.service_id, "contract", contract)

        load = run_load(
            base_url="http://local.test",
            service_id=self.service_id,
            api_key=self.api_secret,
            tier="S",
            game_id=_GAME_ID,
            game_key=_GAME_KEY,
            fixture=True,
            flask_client=client,
        )
        self.assertTrue(load.get("ok"), load)
        self.assertNotIn("health", load.get("paths_hit") or [])
        report_store.save_report(self.service_id, "load", load)

        summary = build_summary(project_id=_TEST_PROJECT, service_id=self.service_id)
        self.assertTrue(summary.get("deployment_qualified"))
        self.assertEqual(summary.get("badge_zh"), "合格")
        from services.baas.qualify.summary_service import runtime_summary

        for health, ready in ((True, False), (False, True), (False, False)):
            live = runtime_summary(_TEST_PROJECT, self.service_id, {
                "health": {"ok": health}, "ready": {"ok": ready},
            })
            self.assertFalse(live["deployment_qualified"])
            self.assertFalse(live["infra"]["ok"])
            self.assertEqual(live["badge_zh"], "不合格")


if __name__ == "__main__":
    unittest.main()
