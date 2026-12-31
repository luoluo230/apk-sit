# -*- coding: utf-8 -*-
"""Phase 2 reinforcement: IAP verify, inventory, guild war."""

from __future__ import annotations

import os
import sys
import unittest

_CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

os.environ.setdefault("APK_DEBUG", "false")
os.environ.setdefault("FORCE_LOGIN", "false")
os.environ["BAAS_ALLOW_DEV_IAP"] = "1"

from config import load_dotenv

load_dotenv()

from app_new import app  # noqa: F401

from models.db import get_cursor
from services.baas import auth_service, guild_war_service, iap_service, inventory_service, social_services
from services.baas.projects.afk.config import feature_configs as default_feature_configs
from services.baas.service_crud import ensure_service, update_service

_TEST_PROJECT = "test_baas_phase2_proj"
_GAME_ID = "baas-phase2-game"
_GAME_KEY = "baas-phase2-key-secret"


class BaasPhase2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from models.data import projects_db
        from repositories.admin import projects_repo

        projects_db[_TEST_PROJECT] = {
            "name": "BaaS Phase2 Test",
            "game_id": _GAME_ID,
            "game_key": _GAME_KEY,
            "server_mode": "casual_baas",
            "status": "active",
            "created_by": "admin",
        }
        projects_repo.upsert_project(_TEST_PROJECT, projects_db[_TEST_PROJECT])
        svc, _ = ensure_service(_TEST_PROJECT, "development", actor="admin")
        cls.service_id = svc["service_id"]
        flags = {k: True for k in ("login", "iap", "economy", "inventory", "guild", "leaderboard", "hero")}
        update_service(
            _TEST_PROJECT,
            cls.service_id,
            {"feature_flags": flags, "feature_configs": default_feature_configs()},
            actor="admin",
        )
        login = auth_service.guest_login(cls.service_id, display_name="phase2_tester")
        cls.player_id = login["player_id"]

    def test_scopes_claims_and_effective_flags(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from services.baas import (bootstrap_service, cloudsave_service, realm_service, resource_service,
                                   retention_services, projects, progress)
        env = "testing"
        svc, _ = ensure_service(_TEST_PROJECT, env, actor="admin")
        sid = svc["service_id"]
        item = dict(id="goal", target=2, rewards={"credit": 1})
        cfg = {"project": {"scope": "realm"}, "login": {"password_login_enabled": False},
               "periodic_task": {"weekly_tasks": [item], "daily_tasks": [dict(item, id="day")]},
               "achievement": {"definitions": [item]},
               "economy": {"currencies": [{"id": "credit", "initial": 5}],
                           "actions": {"spend": {"shop": "s", "cost": {"credit": 2}, "grant": {"credit": 1}}}}}
        update_service(_TEST_PROJECT, sid, {"feature_configs": cfg,
                       "feature_flags": dict.fromkeys((set(cfg) - {"project"}) | {"cloudsave"}, True)},
                       actor="admin")
        boot = bootstrap_service.build_baas_bootstrap(project_id=_TEST_PROJECT, service_id=sid, env_key=env)
        self.assertFalse(boot["feature_flags"]["password_login_enabled"])
        for key in ("friends", "growth", "retention", "hero"):
            self.assertFalse(boot["feature_flags"][key])
        self.assertEqual(boot["data_scope"], "realm")
        uid = auth_service.guest_login(sid)["player_id"]
        first = realm_service.ensure_default_realm(sid)["realm_id"]
        second = realm_service.open_realm(sid, name="other")["realm_id"]
        def apply():
            return resource_service.resources(sid, uid, action="spend", request_id="same")
        for scope in ("realm", "account"):
            update_service(_TEST_PROJECT, sid, {"feature_configs": {"project": {"scope": scope}}}, actor="admin")
            installation = "scope-check-device-" + scope
            uid = auth_service.guest_login(sid, guest_id=installation)["player_id"]
            realm_service.assign_player_realm(sid, uid, first)
            cloudsave_service.put_key(sid, uid, "slot", {"v": 1}, expected_version=0)
            self.assertFalse(apply()["replayed"])
            realm_service.assign_player_realm(sid, uid, second)
            self.assertEqual(bool(cloudsave_service.list_keys(sid, uid)), scope == "account")
            self.assertEqual(resource_service.resources(sid, uid)["balances"]["credit"], 4 if scope == "account" else 5)
            self.assertEqual(apply()["replayed"], scope == "account")
            realm_service.assign_player_realm(sid, uid, first)
            again = auth_service.guest_login(sid, guest_id=installation)
            self.assertEqual(again["player_id"], uid)
            self.assertTrue(apply()["replayed"])
            self.assertEqual(cloudsave_service.get_key(sid, uid, "slot")["value"], {"v": 1})
        with self.assertRaises(ValueError):
            projects.verified_progress(sid, uid, "task", "goal", {"progress": 99})
        for key, update, claim in (("day", social_services.update_periodic_task, social_services.claim_periodic_task),
                                   ("goal", social_services.update_periodic_task, social_services.claim_periodic_task),
                                   ("goal", retention_services.report_achievement_progress, retention_services.claim_achievement)):
            update(sid, uid, key, 2)
            def attempt(_):
                try:
                    claim(sid, uid, key)
                    return True
                except ValueError:
                    return False
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sum(pool.map(attempt, range(2))), 1)
            update(sid, uid, key, 2)
            self.assertFalse(attempt(0))
        self.assertEqual(resource_service.resources(sid, uid)["balances"]["credit"], 7)
        self.assertEqual({r["task_type"] for r in social_services.list_periodic_tasks(sid, uid)}, {"daily", "weekly"})
        from datetime import datetime, timezone
        with patch.object(progress, "datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 27, 23, 30, tzinfo=timezone.utc)
            self.assertEqual(progress.period("daily", {}), "daily:2026-12-27")
            self.assertEqual(progress.period("weekly", {}), "weekly:2026-12-21")
            self.assertEqual(progress.period("daily", {"offset_minutes": 60}), "daily:2026-12-28")
            self.assertEqual(progress.period("weekly", {"offset_minutes": 60}), "weekly:2026-12-28")
        original = progress.period
        for cycle in ("daily", "weekly"):
            with patch.object(progress, "period", lambda k, c: "next" if k == cycle else original(k, c)):
                for row in social_services.list_periodic_tasks(sid, uid):
                    self.assertEqual(row["status"], "active" if row["task_type"] == cycle else "claimed")

    def test_project_rules_are_scoped_and_fail_closed(self):
        from services.baas import hero_service, projects, resource_service
        from services.baas.registry import default_feature_configs
        from types import SimpleNamespace
        from unittest.mock import patch
        cfg = default_feature_configs()
        self.assertFalse(cfg.get("hero"))
        self.assertFalse(cfg["economy"]["currencies"])
        self.assertFalse(cfg["gacha"])
        svc, _ = ensure_service(_TEST_PROJECT, "staging", actor="admin")
        sid = svc["service_id"]
        cfg["economy"] = {
            "currencies": [{"id": "in", "initial": 8}, {"id": "out"}],
            "actions": {"transfer": {"shop": "demo", "cost": {"in": 3}, "grant": {"out": 4}, "limit": 1},
                        "invalid": {"shop": "demo", "cost": {"in": 2, "out": 20}, "grant": {"out": 1}}},
        }
        update_service(_TEST_PROJECT, sid, {"feature_flags": {"economy": True, "hero": True},
                                          "feature_configs": cfg}, actor="admin")
        player = auth_service.guest_login(sid)["player_id"]
        with self.assertRaises(ValueError):
            hero_service.get_roster(sid, player)
        resource_service.resources(sid, player, action="transfer", request_id="buy")
        for key in ("transfer", "invalid"):
            with self.assertRaises(ValueError):
                resource_service.resources(sid, player, action=key, request_id="next")
        self.assertEqual(resource_service.resources(sid, player)["balances"], {"in": 5, "out": 4})
        with patch.dict(projects._PACKS):
            projects.register("probe", hero=SimpleNamespace(get_roster=lambda service, who: (service, who)))
            update_service(_TEST_PROJECT, sid, {"feature_configs": {"project": {"pack": "probe"}}}, actor="admin")
            alternate = auth_service.guest_login(sid)["player_id"]
            self.assertEqual(hero_service.get_roster(sid, alternate), (sid, alternate))
            self.assertEqual(hero_service.get_roster(sid, player), (sid, player))
            self.assertEqual(projects.pack(self.service_id), "afk")
            with self.assertRaises(ValueError):
                hero_service.level_up(sid, player, 1)
            update_service(_TEST_PROJECT, sid, {"feature_flags": {"hero": False}}, actor="admin")
            with self.assertRaises(ValueError):
                hero_service.get_roster(sid, player)
            update_service(_TEST_PROJECT, sid, {"feature_configs": {"project": {}}}, actor="admin")

    def test_pool_receipt_and_visibility(self):
        from unittest.mock import patch
        from services.baas import resource_service as service
        from services.baas.config import validate_feature_config
        rule = {"pool": "a.b", "cost": {"one": 1, "two": 1}, "outcomes": [
            {"weight": 2, "grant": {"three": 1}}, {"weight": 1, "grant": {"three": 5}}]}
        cfg = {"currencies": [{"id": key, "initial": 2} for key in ("one", "two", "three")],
               "actions": {"testroll": rule}}
        settings = validate_feature_config("economy", cfg)
        with patch.object(service, "get_feature_config", return_value=settings), patch.object(
                service, "feature_enabled", return_value=True) as enabled:
            def call(key=None):
                return service.resources(self.service_id, self.player_id, action="testroll" if key else None, request_id=key)
            self.assertNotIn("outcomes", call()["actions"]["testroll"])
            with patch.object(service.secrets, "randbelow", side_effect=[0, 2]) as rand:
                self.assertEqual(call("r1")["awarded"], {"three": 1})
                self.assertEqual(call("r2")["awarded"], {"three": 5})
                replay = call("r1")
                self.assertEqual(replay["awarded"], {"three": 1})
                self.assertEqual(replay["balances"], {"one": 0, "two": 0, "three": 8})
                self.assertEqual(rand.call_count, 2)
            enabled.side_effect = lambda sid, flag: flag != "gacha"
            self.assertFalse(call()["actions"])
            with self.assertRaises(ValueError):
                call("disabled")
        for invalid in (0, -1, 1.2, True, 2**31):
            rule["outcomes"][0]["weight"] = invalid
            with self.assertRaises(ValueError):
                validate_feature_config("economy", cfg)

    def test_resource_actions_are_atomic_and_player_scoped(self):
        from unittest.mock import patch
        from services.baas import resource_service as service
        from services.baas.config import validate_feature_config

        settings = {"currencies": [{"id": k, "initial": v} for k, v in [("a", 4), ("b", 1), ("c", 0)]],
                    "actions": {"swap": {"cost": {"a": 2, "b": 1}, "grant": {"c": 3}},
                                "other": {"cost": {"a": 1}, "grant": {"b": 1}}}}
        normalized = validate_feature_config("economy", settings, strict=True)

        def apply(player, name="swap", key="probe"):
            return service.resources(self.service_id, player, action=name, request_id=key)
        with patch.object(service, "get_feature_config", return_value=normalized):
            first = apply(self.player_id)
            self.assertEqual(first["balances"], {"a": 2, "b": 0, "c": 3})
            self.assertTrue(apply(self.player_id)["replayed"])
            with self.assertRaises(ValueError):
                apply(self.player_id, "other")
            with self.assertRaises(ValueError):
                apply(self.player_id, key="new")
            self.assertEqual(service.resources(self.service_id, self.player_id)["balances"], first["balances"])
            other = auth_service.guest_login(self.service_id, display_name="isolated")["player_id"]
            self.assertFalse(apply(other)["replayed"])
        with self.assertRaises(ValueError):
            validate_feature_config("economy", dict(settings, actions={"free": {"grant": {"a": 1}}}), strict=True)

    def test_inventory_grant_and_list(self):
        with get_cursor() as cur:
            granted = inventory_service.grant_item(cur, self.service_id, self.player_id, "sword_001", quantity=1)
        self.assertEqual(granted["item_def_id"], "sword_001")
        bag = inventory_service.list_inventory(self.service_id, self.player_id, item_type="equipment")
        self.assertGreaterEqual(bag["count"], 1)

    def test_iap_wallet_required_for_currency_delivery(self):
        from unittest.mock import patch
        from services.baas import service_crud
        from services.baas.afk import afk_reward_grants

        order = iap_service.create_order(self.service_id, self.player_id, "com.game.diamond60", platform="dev")
        with patch.object(afk_reward_grants, "feature_enabled",
                          side_effect=lambda s, key: key != "economy" and service_crud.feature_enabled(s, key)):
            with self.assertRaises(ValueError):
                iap_service.verify_and_deliver(self.service_id, self.player_id, order["order_id"], receipt=order["order_id"])
        history = iap_service.player_orders(self.service_id, self.player_id)
        self.assertEqual(next(o["status"] for o in history if o["order_id"] == order["order_id"]), "pending")

    def test_iap_dev_verify_still_works(self):
        order = iap_service.create_order(self.service_id, self.player_id, "com.game.diamond60", platform="dev")
        receipt = f"dev-{order['order_id']}"
        out = iap_service.verify_and_deliver(self.service_id, self.player_id, order["order_id"], receipt=receipt)
        self.assertEqual(out.get("status"), "delivered")
        self.assertEqual(out["rewards"]["diamond"], 60)

    def test_project_guild_shop_guard(self):
        from services.baas import resource_service as service
        from services.baas.afk import afk_config_loader
        from unittest.mock import patch
        bundle = {"economy": {"currencies": [{"id": "fee", "initial": 3}, {"id": "reward"}]},
                  "guild": {"guild_shop": [{"id": "gift", "price": 1, "currency_id": "fee", "item_key": "reward"}]}}
        with patch.object(afk_config_loader, "load_afk_bundle", return_value=bundle):
            cfg = afk_config_loader.afk_feature_configs()["economy"]
        player = auth_service.guest_login(self.service_id)["player_id"]
        with patch.object(service, "get_feature_config", return_value=cfg):
            def buy():
                return service.resources(self.service_id, player, action="guild.gift", request_id="request")
            with self.assertRaises(ValueError):
                buy()
            self.assertEqual(service.resources(self.service_id, player)["balances"]["fee"], 3)
            social_services.create_guild(self.service_id, player, "GuardTest")
            self.assertEqual(buy()["awarded"], {"reward": 1})
            self.assertEqual(buy()["balances"], {"fee": 2, "reward": 1})

    def test_guild_war_register_and_submit(self):
        guild = social_services.create_guild(self.service_id, self.player_id, "Phase2Guild")
        reg = guild_war_service.register_guild(self.service_id, self.player_id, guild["guild_id"])
        self.assertEqual(reg["status"], "registered")
        result = guild_war_service.submit_battle_result(
            self.service_id, self.player_id, guild["guild_id"], win=True, score_delta=30,
        )
        self.assertGreater(result.get("total_score", 0), 0)
        season = guild_war_service.get_active_season(self.service_id)
        self.assertTrue(season.get("standings"))


if __name__ == "__main__":
    unittest.main()
