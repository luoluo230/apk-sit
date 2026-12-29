# -*- coding: utf-8 -*-
"""Field ownership: VC must not write pipeline / bootstrap; version_group is the single source."""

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

from app_new import app  # noqa: F401 — bootstrap imports
from repositories.admin import projects_repo, versions_repo
from services.admin import version_service
from services.release import release_policy_service as rps


PROJECT_ID = "test_field_ownership_proj"
ACTOR = "field_ownership_tester"


def _seed_project():
    projects_repo.upsert_project(
        PROJECT_ID,
        {
            "id": PROJECT_ID,
            "name": PROJECT_ID,
            "channels": ["wechat", "douyin", "dev"],
            "platforms": ["android"],
            "viewers": [ACTOR],
            "editors": [ACTOR],
            "release_environments": [
                {"env_key": "development", "label": "开发", "enabled": True},
            ],
            "version_groups": [
                {
                    "version_name": "1.0.0",
                    "env_key": "development",
                    "platform": "android",
                    "version_mode": "general",
                    "status": "active",
                    "jenkins_instance_id": "inst-grp",
                    "jenkins_job_id": "Android",
                    "pipeline_template": {
                        "apk_build": {"enabled": True, "git_branch": "main"},
                        "config_export": {"enabled": True, "remote_prefix": "MyGame"},
                    },
                    "resource_server_url": "https://cdn.example.com",
                    "catalog_file_name": "catalog_1.0.0.bin",
                    "rollout_percentage": 100,
                }
            ],
        },
    )
    versions_repo.save_versions(
        PROJECT_ID,
        [
            {
                "id": "vc-aa",
                "version_name": "1.0.0",
                "version_code": "100",
                "channel": "wechat",
                "stage": "dev",
                "env_key": "development",
                "platform": "android",
                "version_mode": "general",
                "version_status": "active",
                "pipeline": {"apk_build": {"enabled": False}},
            }
        ],
    )


class FieldOwnershipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _seed_project()

    def test_reject_even_empty_snapshot_fields_before_single_or_bulk_writes(self):
        before = versions_repo.list_versions(PROJECT_ID)
        with app.test_request_context():
            for key, value in (("pipeline", {}), ("pipeline_template", None), ("resource_server_url", ""),
                               ("rollout_percentage", 0), ("force_update", False), ("jenkins_job_id", None)):
                for bulk in (False, True):
                    body, status = version_service.create_version(
                        PROJECT_ID, ACTOR, {"apply_all_channels": bulk, key: value})
                    self.assertEqual((status, body.get("blocked_fields")), (400, [key]))
                body, status = version_service.update_version(
                    PROJECT_ID, ACTOR, {"id": "vc-aa", "edit_scope": "version_code", key: value})
                self.assertEqual((status, body.get("blocked_fields")), (400, [key]))
        self.assertEqual(before, versions_repo.list_versions(PROJECT_ID))

    def test_stale_group_input_never_moves_version_or_rewrites_template(self):
        before = versions_repo.list_versions(PROJECT_ID)
        with app.test_request_context():
            for key, value in (("edit_scope", "version_cod"), ("edit_scope", None), ("edit_scope", {}),
                               ("version_name", "9.0.0"), ("version_code", "101"), ("channel_id", "douyin"),
                               ("stage", "test"), ("env_key", "retired"), ("platform", "ios"), ("id", "other::vc-aa")):
                payload = {"id": "vc-aa", "edit_scope": "version_group", "pipeline": {}, key: value}
                body, status = version_service.update_version(PROJECT_ID, ACTOR, payload)
                self.assertEqual(status, 404 if key == "id" else 400, (key, body))
        self.assertEqual(before, versions_repo.list_versions(PROJECT_ID))

    def test_create_inherits_group_bootstrap_and_retains_changelog(self):
        data = dict(version_name="1.0.0", version_code="202", platform="android", env_key="development",
                    channel_id="dev", changelog="继承模板", changelog_recommended=True)
        with app.test_request_context():
            body, status = version_service.create_version(PROJECT_ID, ACTOR, data)
            self.assertEqual(status, 200, body)
            new = body["version"]
            self.assertEqual(new["resource_server_url"], "https://cdn.example.com")
            self.assertEqual(new["jenkins_instance_id"], "inst-grp")
            self.assertTrue(new["pipeline"]["apk_build"]["enabled"])
            result, status = version_service.update_version(
                PROJECT_ID, ACTOR, {"id": new["id"], "edit_scope": "version_code", "version_status": "testing"})
            self.assertEqual(status, 200, result)
            self.assertTrue(result["version"]["changelog_recommended"])
            self.assertEqual(result["version"]["changelog_text"], "继承模板")

    def test_update_vc_with_pipeline_blocked(self):
        payload = {
            "id": "vc-aa",
            "edit_scope": "version_code",
            "pipeline": {"apk_build": {"enabled": True}},
            "version_name": "1.0.0",
            "version_code": "100",
            "platform": "android",
            "stage": "dev",
        }
        with app.test_request_context():
            body, status = version_service.update_version(PROJECT_ID, ACTOR, payload)
        self.assertEqual(status, 400)
        self.assertIn("blocked_fields", body)
        self.assertIn("pipeline", body["blocked_fields"])

    def test_update_vc_with_bootstrap_blocked(self):
        payload = {
            "id": "vc-aa",
            "edit_scope": "version_code",
            "resource_server_url": "https://other.example.com",
            "version_name": "1.0.0",
            "version_code": "100",
            "platform": "android",
            "stage": "dev",
        }
        with app.test_request_context():
            body, status = version_service.update_version(PROJECT_ID, ACTOR, payload)
        self.assertEqual(status, 400)
        self.assertIn("resource_server_url", body["blocked_fields"])

    def test_resolve_effective_pipeline_uses_group_template(self):
        versions = versions_repo.list_versions(PROJECT_ID)
        vc = next(v for v in versions if v["id"] == f"{PROJECT_ID}::vc-aa")
        eff = version_service.resolve_effective_pipeline(PROJECT_ID, vc)
        self.assertTrue(eff.get("apk_build", {}).get("enabled"))
        self.assertEqual(eff.get("config_export", {}).get("remote_prefix"), "MyGame")

    def test_resolve_effective_bootstrap_prefers_group(self):
        versions = versions_repo.list_versions(PROJECT_ID)
        vc = next(v for v in versions if v["id"] == f"{PROJECT_ID}::vc-aa")
        boot = version_service.resolve_effective_bootstrap_fields(PROJECT_ID, vc)
        self.assertEqual(boot.get("resource_server_url"), "https://cdn.example.com")
        self.assertEqual(boot.get("catalog_file_name"), "catalog_1.0.0.bin")
        self.assertEqual(int(boot.get("rollout_percentage") or 0), 100)

    def test_resolve_effective_bootstrap_uses_default_resource_server(self):
        row = {"version_name": "9.9.9", "stage": "dev", "platform": "android"}
        boot = version_service.resolve_effective_bootstrap_fields(PROJECT_ID, row)
        from services.commercial_release_plan import DEFAULT_RESOURCE_SERVER

        self.assertEqual(boot.get("resource_server_url"), DEFAULT_RESOURCE_SERVER)
        self.assertEqual(boot.get("catalog_file_name"), "catalog_9.9.9.bin")
        self.assertEqual(boot.get("min_client_version"), "9.9.9")

    def test_resolve_jenkins_uses_group_meta_first(self):
        versions = versions_repo.list_versions(PROJECT_ID)
        vc = next(v for v in versions if v["id"] == f"{PROJECT_ID}::vc-aa")
        jenkins = version_service.resolve_effective_jenkins(PROJECT_ID, vc)
        self.assertEqual(jenkins.get("jenkins_instance_id"), "inst-grp")

    def test_channel_binding_overrides_default_job(self):
        meta = version_service._get_group_meta(PROJECT_ID, "1.0.0", "development", "android") or {}
        projects_repo.upsert_project(
            PROJECT_ID,
            {
                **(projects_repo.get_project(PROJECT_ID) or {}),
                "channel_bindings": [
                    {"channel_id": "wechat", "jenkins_job": "Android_Wechat"},
                ],
            },
        )
        job = rps.resolve_jenkins_job(
            {"channel": "wechat"},
            meta,
            channel_id="wechat",
            project_id=PROJECT_ID,
        )
        self.assertEqual(job, "Android_Wechat")
        meta_with_override = dict(meta)
        meta_with_override["jenkins_job_overrides"] = {"wechat": "Android_Wechat_Group"}
        job2 = rps.resolve_jenkins_job(
            {"channel": "wechat"},
            meta_with_override,
            channel_id="wechat",
            project_id=PROJECT_ID,
        )
        self.assertEqual(job2, "Android_Wechat_Group")

    def test_update_vc_status_alone_does_not_trip_block(self):
        payload = {
            "id": "vc-aa",
            "edit_scope": "version_code",
            "version_name": "1.0.0",
            "version_code": "100",
            "platform": "android",
            "stage": "dev",
            "version_status": "testing",
        }
        with app.test_request_context():
            body, status = version_service.update_version(PROJECT_ID, ACTOR, payload)
        self.assertEqual(status, 200)
        self.assertEqual(body.get("version", {}).get("version_status"), "testing")


if __name__ == "__main__":
    unittest.main()
