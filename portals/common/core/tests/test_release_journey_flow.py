# -*- coding: utf-8 -*-
"""Release journey: build/release split, phases, quick-build, direct build focus."""

from __future__ import annotations

from html import unescape
import os
import re
from urllib.parse import parse_qs, urlsplit
import sys
import unittest
from unittest import mock
from unittest.mock import patch

_CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

os.environ.setdefault("APK_DEBUG", "false")
os.environ.setdefault("FORCE_LOGIN", "false")

from config import load_dotenv

load_dotenv()

from app_new import app  # noqa: F401
from services.release import order_build_sync as obs
from services.release import order_crud as oc
from services.release import order_diagnostics as diag
from services.release import release_order_service as ros


class ReleaseJourneyNextActionTests(unittest.TestCase):
    def test_artifacts_ready_primary_is_continue_release(self):
        fake_order = {
            "release_order_id": "ro-1",
            "project_id": "p1",
            "version_id": "v1",
            "version_code": "100",
            "version_name": "1.0.0",
            "channel_id": "wechat",
            "channel_name": "WeChat",
            "platform": "android",
            "env_key": "development",
            "status": "artifacts_ready",
            "payload": {},
            "artifacts": [],
        }
        with mock.patch.object(oc, "get_release_order", return_value=fake_order), \
             mock.patch.object(diag, "_build_pipeline_snapshot", return_value={"ready": True}), \
             mock.patch.object(diag, "_pipeline_build_ready", return_value=True):
            action = ros.resolve_release_order_next_action("p1", "ro-1")
        self.assertEqual(action["phases"], ["准备", "构建", "发版"])
        self.assertEqual(action["phase_index"], 1)
        self.assertIn("/admin/projects/p1/versions?", action["primary"]["href"])
        self.assertIn("channel_id=wechat", action["primary"]["href"])
        self.assertIn("version_id=v1", action["primary"]["href"])
        self.assertIn("action=edit_release", action["primary"]["href"])
        self.assertIn("发版", action["primary"]["label"])

    def test_draft_primary_is_trigger_build(self):
        fake_order = {
            "release_order_id": "ro-2",
            "project_id": "p1",
            "version_id": "v1",
            "version_code": "100",
            "version_name": "1.0.0",
            "channel_id": "wechat",
            "channel_name": "WeChat",
            "platform": "android",
            "env_key": "development",
            "status": "draft",
            "payload": {},
            "artifacts": [],
        }
        with mock.patch.object(oc, "get_release_order", return_value=fake_order):
            action = ros.resolve_release_order_next_action("p1", "ro-2")
        self.assertIn("/admin/projects/p1/versions?", action["primary"]["href"])
        self.assertIn("channel_id=wechat", action["primary"]["href"])
        self.assertIn("version_id=v1", action["primary"]["href"])
        self.assertIn("action=focus_build", action["primary"]["href"])
        self.assertIn("构建", action["primary"]["label"])

    def test_ready_phase_index_is_release(self):
        fake_order = {
            "release_order_id": "ro-3",
            "project_id": "p1",
            "version_id": "v1",
            "version_code": "100",
            "version_name": "1.0.0",
            "channel_id": "wechat",
            "channel_name": "WeChat",
            "platform": "android",
            "env_key": "development",
            "status": "ready",
            "payload": {},
            "artifacts": [],
        }
        with mock.patch.object(oc, "get_release_order", return_value=fake_order):
            action = ros.resolve_release_order_next_action("p1", "ro-3")
        self.assertEqual(action["phase_index"], 2)


class QuickBuildVersionTests(unittest.TestCase):
    def test_first_build_ignores_generated_paths_but_reuses_submitted_job(self):
        draft = {"release_order_id": "ro-1", "status": "artifacts_ready", "env_key": "development",
                 "payload": {"build_job_id": ""}}
        building = {**draft, "status": "building", "payload": {"build_job_id": "42"}}
        with mock.patch.object(oc, "ensure_draft_release_order", return_value=draft), \
             mock.patch.object(oc, "find_release_order_for_version", side_effect=[draft, building]), \
             mock.patch("services.release.release_policy_service.get_env_release_policy", return_value={"form_depth": "minimal"}), \
             mock.patch.object(obs, "request_build", return_value=building) as trigger:
            for _ in range(2):
                self.assertEqual(ros.quick_build_version("p1", "v1", "tester", first_build=True), building)
        trigger.assert_called_once_with("p1", "ro-1", "tester")

    def test_quick_build_returns_existing_artifacts_ready(self):
        draft = {"release_order_id": "ro-q1", "status": "artifacts_ready", "env_key": "development"}
        with mock.patch.object(oc, "ensure_draft_release_order", return_value=draft):
            out = ros.quick_build_version("p1", "v1", "tester")
        self.assertEqual(out["status"], "artifacts_ready")

    def test_quick_build_triggers_request_build_for_draft(self):
        draft = {"release_order_id": "ro-q2", "status": "draft", "env_key": "development", "payload": {}, "reason": "x", "created_by": "tester"}
        built = {**draft, "status": "building"}
        with mock.patch.object(oc, "ensure_draft_release_order", return_value=draft), \
             mock.patch("services.release.release_policy_service.get_env_release_policy", return_value={"form_depth": "minimal"}), \
             mock.patch.object(obs, "request_build", return_value=built) as rb:
            out = ros.quick_build_version("p1", "v1", "tester")
        rb.assert_called_once_with("p1", "ro-q2", "tester")
        self.assertEqual(out["status"], "building")


class BuildFocusTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()

    @patch("routes.admin.pages_project_workspace.can_view_project", return_value=True)
    @patch.dict("models.data.project_versions_db", {
        "GomeKu": [{
            "id": "vc-test-1",
            "channel": "2002",
            "platform": "ios",
            "env_key": "production",
            "version_name": "1 & 2",
            "version_code": "42",
        }],
    }, clear=False)
    @patch.dict("models.data.projects_db", {"GomeKu": {"name": "GomeKu"}}, clear=False)
    def test_config_and_history_direct_build_focus(self, _mock_view):
        with self.client.session_transaction() as sess:
            sess["user"] = "admin"
        base = "/admin/projects/GomeKu/"
        for source in ("versions/vc-test-1/build-config?from=version-group",
                       "build-history?scoped=1&version_id=vc-test-1&version_name=1+%26+2&version_code=42"):
            response = self.client.get(base + source)
            self.assertEqual(response.status_code, 200)
            hrefs = [unescape(link) for link in re.findall('href="([^"]+)"', response.text) if "action=focus_build" in link]
            self.assertEqual(len(hrefs), 1)
            url = urlsplit(hrefs[0])
            self.assertEqual(url.path, base + "versions")
            args = parse_qs(url.query)
            for key, value in dict(action="focus_build", version_id="GomeKu::vc-test-1", platform="ios",
                                   env_key="production", channel_id="2002").items():
                self.assertEqual(args[key], [value])
            if source.startswith("build-history"):
                self.assertEqual(args["version_name"], ["1 & 2"])
                self.assertEqual(args["version_code"], ["42"])
            self.assertEqual(self.client.get(hrefs[0]).status_code, 200)
        for invalid in ("missing", "other::vc-test-1"):
            self.assertEqual(self.client.get(base + f"versions/{invalid}/build-config?from=version-group").status_code, 404)
            self.assertEqual(self.client.get(base + "build-history?scoped=1&version_id=" + invalid).status_code, 404)


if __name__ == "__main__":
    unittest.main()