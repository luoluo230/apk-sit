# -*- coding: utf-8 -*-
"""PVE + async arena integration tests."""

from __future__ import annotations

import hashlib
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

_TEST_PROJECT = "test_baas_pve_arena_proj"
_GAME_ID = "baas-pve-arena-game"
_GAME_KEY = "baas-pve-arena-key-secret"


class BaasPveArenaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo
        from services.baas.projects.afk.config import feature_configs as default_feature_configs
        from services.baas.service_crud import ensure_service, update_service

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS PVE Arena Test",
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
        update_service(
            _TEST_PROJECT,
            cls.service_id,
            {
                "feature_flags": {
                    "login": True,
                    "pve": True,
                    "hero": True,
                    "inventory": True,
                    "arena": True,
                    "leaderboard": True,
                    "economy": True,
                },
                "feature_configs": default_feature_configs(),
            },
            actor="admin",
        )

    def setUp(self):
        self.client = app.test_client()
        app.config["WTF_CSRF_ENABLED"] = False

    def _login(self, name="Hero"):
        base = f"/api/baas/v1/{self.service_id}"
        headers = {"X-Baas-Api-Key": self.api_secret, "Content-Type": "application/json"}
        resp = self.client.post(
            f"{base}/auth/guest",
            headers=headers,
            data=json.dumps({"display_name": name}),
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        player_headers = dict(headers)
        player_headers["Authorization"] = f"Bearer {data['token']}"
        player_headers["X-Baas-Player-Id"] = data["player_id"]
        return base, player_headers, data["player_id"]

    def _replay_hash(self, seed, battle_type, team, win, ticks, defender_id=""):
        from services.baas.battle_antifraud import compute_replay_hash

        return compute_replay_hash(
            seed=seed,
            battle_type=battle_type,
            team=team,
            defender_id=defender_id,
            win=win,
            ticks=ticks,
        )

    def test_pve_start_settle_flow(self):
        base, headers, _pid = self._login()
        prog = self.client.get(f"{base}/pve/progress", headers=headers)
        self.assertEqual(prog.status_code, 200)
        self.assertTrue(prog.get_json().get("ok"))
        team = {"heroes": [1, 2, 3]}
        start = self.client.post(
            f"{base}/pve/battle/start",
            headers=headers,
            data=json.dumps({"stage_id": "1-1", "team": team}),
        )
        self.assertEqual(start.status_code, 200)
        start_body = start.get_json()
        self.assertTrue(start_body.get("ok"))
        battle_id = start_body["data"]["battle_id"]
        seed = start_body["data"]["seed"]
        win = True
        stars = 3
        ticks = 20
        stage_id = start_body["data"]["stage_id"]
        checksum = hashlib.sha256(f"{seed}:{stage_id}:1:{stars}".encode()).hexdigest()[:16]
        replay_hash = self._replay_hash(seed, "pve", team, win, ticks)
        settle = self.client.post(
            f"{base}/pve/battle/settle",
            headers=headers,
            data=json.dumps({
                "battle_id": battle_id,
                "win": win,
                "stars": stars,
                "duration_ms": 12000,
                "checksum": checksum,
                "replay_hash": replay_hash,
                "replay_ticks": ticks,
            }),
        )
        self.assertEqual(settle.status_code, 200)
        settle_body = settle.get_json()
        self.assertTrue(settle_body.get("ok"))
        self.assertTrue(settle_body["data"].get("win"))
        progress = settle_body["data"].get("progress") or {}
        self.assertGreaterEqual(progress.get("total_cleared", 0), 1)

    def test_pve_settlement_ignores_forged_client_victory(self):
        base, headers, _pid = self._login("PveAuthority")
        team = {"heroes": [1, 2, 3]}
        start = self.client.post(f"{base}/pve/battle/start", headers=headers, data=json.dumps({"stage_id": "1-1", "team": team}))
        self.assertEqual(start.status_code, 200)
        battle_id = start.get_json()["data"]["battle_id"]
        # A forged loss must not discard a server-approved reward and a forged
        # win must not manufacture a reward; both settle to the frozen plan.
        settle = self.client.post(
            f"{base}/pve/battle/settle", headers=headers,
            data=json.dumps({"battle_id": battle_id, "win": False, "stars": 0, "duration_ms": 1, "checksum": "forged", "replay_hash": "forged", "replay_ticks": 0}),
        )
        self.assertEqual(settle.status_code, 200)
        result = settle.get_json()["data"]
        self.assertTrue(result["win"])
        self.assertGreater(result.get("experience", 0), 0)
        self.assertEqual(False, result["client_report"]["win"])

    def test_pre_authority_pending_battle_expires_instead_of_recomputing(self):
        base, headers, _pid = self._login("LegacyPending")
        team = {"heroes": [1, 2, 3]}
        start = self.client.post(
            f"{base}/pve/battle/start", headers=headers,
            data=json.dumps({"stage_id": "1-1", "team": team}),
        )
        self.assertEqual(start.status_code, 200)
        battle_id = start.get_json()["data"]["battle_id"]
        # Simulate a pending row created before the frozen-plan rollout.
        from models.db import get_cursor
        with get_cursor() as cur:
            cur.execute("UPDATE baas_battles SET result_json=? WHERE battle_id=?", ("{}", battle_id))
        settle = self.client.post(
            f"{base}/pve/battle/settle", headers=headers,
            data=json.dumps({"battle_id": battle_id, "win": True, "stars": 3}),
        )
        self.assertNotEqual(settle.status_code, 200)
        self.assertIn("重新发起挑战", settle.get_json().get("error", ""))
        with get_cursor() as cur:
            row = cur.execute("SELECT status FROM baas_battles WHERE battle_id=?", (battle_id,)).fetchone()
        self.assertEqual("expired", row["status"])

    def test_arena_offline_battle_flow(self):
        base, headers, pid = self._login("ArenaAtk")
        base2, headers2, pid2 = self._login("ArenaDef")
        self.assertNotEqual(pid, pid2)
        for h, defense, power in (
            (headers2, {"heroes": [4, 5]}, 315),
            (headers, {"heroes": [1, 2]}, 310),
        ):
            resp = self.client.post(
                f"{base}/arena/defense",
                headers=h,
                data=json.dumps({"defense": defense, "power": power}),
            )
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.get_json().get("ok"))
        opponents = self.client.get(f"{base}/arena/opponents?count=3", headers=headers)
        self.assertEqual(opponents.status_code, 200)
        defender_id = pid2
        team = {"heroes": [1, 2]}
        start = self.client.post(
            f"{base}/arena/battle/start",
            headers=headers,
            data=json.dumps({"defender_id": defender_id, "team": team}),
        )
        if start.status_code != 200:
            self.fail(start.get_json())
        start_data = start.get_json()["data"]
        battle_id = start_data["battle_id"]
        seed = start_data["seed"]
        # A defender may update its snapshot after matchmaking.  This must not
        # rewrite the plan already frozen for this battle.
        changed_defense = self.client.post(
            f"{base2}/arena/defense",
            headers=headers2,
            data=json.dumps({"defense": {"heroes": [4]}, "power": 1}),
        )
        self.assertEqual(changed_defense.status_code, 200)
        self.assertTrue(changed_defense.get_json().get("ok"))
        # The client deliberately reports a loss with invalid legacy proof.
        # Server-owned battle plan must still decide the result and ranking.
        win = False
        ticks = 0
        settle = self.client.post(
            f"{base}/arena/battle/settle",
            headers=headers,
            data=json.dumps({
                "battle_id": battle_id,
                "win": win,
                "duration_ms": 1,
                "checksum": "forged",
                "replay_hash": "forged",
                "replay_ticks": ticks,
            }),
        )
        self.assertEqual(settle.status_code, 200, settle.get_json())
        result = settle.get_json()["data"]
        from services.baas.retention_services import top_scores
        from services.baas.service_crud import get_feature_config

        board = get_feature_config(self.service_id, "arena").get("rating_board_id") or "arena"
        reject = self.client.post(f"{base}/leaderboards/{board}/submit", headers=headers, json={"score": 999999})
        self.assertEqual(reject.status_code, 400)
        self.assertIn("服务端结算", str(reject.get_json()))
        scores = top_scores(self.service_id, board)
        self.assertEqual(next(row["score"] for row in scores if row["player_id"] == pid), result["rating"])
        from services.baas.projects.afk.pve_service import _authoritative_outcome
        expected = _authoritative_outcome(seed, start_data["team_power"], start_data["defender"]["power"])
        self.assertEqual(expected["win"], result.get("win"))
        self.assertFalse(result.get("client_report", {}).get("win"))
        self.assertIn("rating", result)
        self.assertIn("arena_state", result)


if __name__ == "__main__":
    unittest.main()
