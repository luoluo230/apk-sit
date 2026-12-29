# -*- coding: utf-8 -*-
"""Verify the 3 historical build entry points converge on release_order_service.request_build."""

from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

_CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

os.environ.setdefault("APK_DEBUG", "false")
os.environ.setdefault("FORCE_LOGIN", "false")

from config import load_dotenv

load_dotenv()

from app_new import app  # noqa: F401 — bootstrap imports
from services.release import order_build_sync as obs
from services.release import order_crud as oc
from services.release import release_order_service as ros


class BuildTriggerUnifiedTests(unittest.TestCase):
    """Both /admin/build/trigger and /commercial-release/trigger route through request_build."""

    def test_request_build_pulls_pipeline_from_group(self):
        """request_build must read the pipeline from version_group, not version row."""
        fake_order = {
            "release_order_id": "ro-test-1",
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
        }
        fake_version = {
            "id": "v1",
            "version_name": "1.0.0",
            "version_code": "100",
            "channel": "wechat",
            "platform": "android",
            "env_key": "development",
            "pipeline": {},
        }
        effective_pipeline = {
            "apk_build": {"enabled": True, "git_branch": "main"},
            "config_export": {"enabled": True},
        }
        jenkins_binding = {"jenkins_instance_id": "inst-1", "jenkins_job_id": "Android"}

        with mock.patch.object(oc, "get_release_order", return_value=fake_order), \
             mock.patch.object(obs, "_find_version", return_value=fake_version), \
             mock.patch("services.build.build_node_service.assert_build_ready"), \
             mock.patch("services.admin.version_service.resolve_effective_pipeline", return_value=effective_pipeline) as eff_p, \
             mock.patch("services.admin.version_service.resolve_effective_jenkins", return_value=jenkins_binding) as eff_j, \
             mock.patch("services.commercial_release_plan.plan_defaults_from_pipeline", return_value={"appName": "X"}) as defaults, \
             mock.patch("services.commercial_release_plan.plan_to_jenkins_params", return_value=({"VERSION_NAME": "0", "APK_BUILD_ENABLED": "true"}, "/tmp")) as params, \
             mock.patch("services.commercial_release_plan.normalize_release_channel", return_value="wechat"), \
             mock.patch("services.jenkins_manager.prepare_instance_for_project_build", return_value=(True, None)), \
             mock.patch("services.jenkins_manager.get_jenkins_url_for_instance", return_value="http://j"), \
             mock.patch("services.jenkins_manager.get_builds_dir_for_instance", return_value="/tmp/builds"), \
             mock.patch("services.jenkins.trigger_build", return_value=(True, 42, None)) as trigger, \
             mock.patch("models.data.record_build_version") as recorded, \
             mock.patch.object(obs, "get_cursor") as cursor_cm:
            cursor_cm.return_value.__enter__.return_value = mock.MagicMock()
            cursor_cm.return_value.__exit__.return_value = False
            with mock.patch.object(obs, "_event"):
                ros.request_build("p1", "ro-test-1", "tester")

        eff_p.assert_called_once_with("p1", fake_version)
        eff_j.assert_called_once()
        defaults.assert_called_once()
        passed_version = defaults.call_args.args[0]
        self.assertEqual(passed_version.get("pipeline"), effective_pipeline)
        params.assert_called_once()
        built = params.return_value[0]
        self.assertEqual(built["CHANNEL"], "wechat")
        self.assertEqual(built["VERSION_CHANNEL_ID"], "wechat")
        self.assertEqual(built["RELEASE_CHANNEL"], "wechat")
        self.assertEqual(built["VERSION_NAME"], "1.0.0")
        self.assertEqual(built["RELEASE_VERSION"], "1.0.0")
        self.assertEqual(built["APK_BUILD_ENABLED"], "true")
        self.assertEqual(trigger.call_args.kwargs.get("job_name"), "Android")
        self.assertEqual(recorded.call_args.kwargs["snapshot"], {
            "version_name": "1.0.0", "version_code": "100", "env_key": "development",
            "channel_id": "wechat", "platform": "android", "triggered_by": "tester", "release_order_id": "ro-test-1",
        })

    def test_request_build_fails_when_group_pipeline_missing(self):
        fake_order = {
            "release_order_id": "ro-test-2",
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
        }
        fake_version = {"id": "v1", "version_name": "1.0.0", "version_code": "100"}
        with mock.patch.object(oc, "get_release_order", return_value=fake_order), \
             mock.patch.object(obs, "_find_version", return_value=fake_version), \
             mock.patch("services.build.build_node_service.assert_build_ready"), \
             mock.patch("services.admin.version_service.resolve_effective_pipeline", return_value={}):
            with self.assertRaises(ValueError) as ctx:
                ros.request_build("p1", "ro-test-2", "tester")
            self.assertIn("版本组管线模板", str(ctx.exception))

    def test_ensure_draft_release_order_returns_existing(self):
        existing = {"release_order_id": "ro-existing", "status": "draft"}
        with mock.patch.object(oc, "find_draft_release_order", return_value=existing):
            out = ros.ensure_draft_release_order("p1", "v1", "tester")
        self.assertEqual(out, existing)


if __name__ == "__main__":
    unittest.main()
