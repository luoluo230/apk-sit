# -*- coding: utf-8 -*-
"""P4-02 scale profiles + capacity_tier create/upgrade."""

from __future__ import annotations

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


class ScaleProfileTests(unittest.TestCase):
    def test_profiles_complete_and_l_ccu(self):
        from services.baas.scale_profiles import TIERS, get_profile, recommend_env

        for tier in TIERS:
            p = get_profile(tier)
            self.assertEqual(p["tier"], tier)
            self.assertIn("ccu_target", p)
            self.assertIn("peak_rps", p)
            self.assertIn("recommend", p)
            self.assertIn("gates", p)
            env = recommend_env(tier)
            self.assertIn("env", env)
        self.assertEqual(get_profile("L")["ccu_target"], 100_000)

    def test_create_baas_requires_tier(self):
        from services.admin import project_service

        with app.test_request_context():
            pid = "p402_tier_" + uuid.uuid4().hex[:8]
            bad, status = project_service.create_project(
                {
                    "id": pid,
                    "name": "No Tier",
                    "server_mode": "casual_baas",
                    "game_id": "g-" + pid,
                    "game_key": "k-" + pid + "-secret",
                },
                "admin",
                "default",
            )
            self.assertEqual(status, 400)

            pid2 = "p402_ok_" + uuid.uuid4().hex[:8]
            ok, status2 = project_service.create_project(
                {
                    "id": pid2,
                    "name": "With Tier",
                    "server_mode": "casual_baas",
                    "capacity_tier": "S",
                    "game_id": "g-" + pid2,
                    "game_key": "k-" + pid2 + "-secret",
                },
                "admin",
                "default",
            )
            self.assertEqual(status2, 200)
            from services.baas.capacity_tier_service import get_project_tier, upgrade_tier

            self.assertEqual(get_project_tier(pid2)["capacity_tier"], "S")
            upgrade_tier(pid2, "M", actor="admin")
            self.assertEqual(get_project_tier(pid2)["capacity_tier"], "M")
            with self.assertRaises(ValueError):
                upgrade_tier(pid2, "S", actor="admin")


if __name__ == "__main__":
    unittest.main()
