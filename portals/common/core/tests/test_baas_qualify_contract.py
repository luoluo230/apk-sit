# -*- coding: utf-8 -*-
"""P4-02 contract qualify runner."""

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


_TEST_PROJECT = "test_p402_contract_proj"
_GAME_ID = "p402-contract-game"
_GAME_KEY = "p402-contract-key-secret"


class QualifyContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.service_crud import ensure_service, rotate_api_secret

        projects_db[_TEST_PROJECT] = {
            "name": "P402 Contract",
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

    def test_client_cannot_submit_server_events(self):
        response = app.test_client().post(
            f"/api/baas/v1/{self.service_id}/telemetry/events",
            headers={"X-Baas-Api-Key": self.api_secret, "X-Baas-Service-Id": self.service_id},
            json={"events": [{"name": "login_success", "source": "server"}]},
        )
        self.assertEqual(response.status_code, 400, response.get_json())
        self.assertFalse(response.get_json()["ok"])

    def test_contract_pass_local(self):
        from services.baas.qualify.contract_runner import FlaskClientAdapter, run_contract

        client = app.test_client()
        report = run_contract(
            base_url="http://local.test",
            service_id=self.service_id,
            api_key=self.api_secret,
            game_id=_GAME_ID,
            game_key=_GAME_KEY,
            http=FlaskClientAdapter(client),
        )
        self.assertTrue(report.get("ok"), report.get("hint_zh") or report)

    def test_contract_fail_bad_key(self):
        from services.baas.qualify.contract_runner import FlaskClientAdapter, run_contract

        client = app.test_client()
        report = run_contract(
            base_url="http://local.test",
            service_id=self.service_id,
            api_key="definitely-wrong-key",
            game_id=_GAME_ID,
            game_key=_GAME_KEY,
            http=FlaskClientAdapter(client),
        )
        self.assertFalse(report.get("ok"))
        self.assertTrue(report.get("failed_steps"))


if __name__ == "__main__":
    unittest.main()
