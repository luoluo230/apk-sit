# -*- coding: utf-8 -*-
"""P3-03 Wave B: Jenkins channel triple contract."""

from __future__ import annotations

import unittest
from unittest import mock

from services.release.jenkins_channel_params import apply_jenkins_channel_params, resolve_jenkins_channel_params


class JenkinsChannelParamsTests(unittest.TestCase):
    def test_numeric_channel_keeps_id_and_slug(self):
        with mock.patch(
            "services.commercial_release_plan.get_channel_by_id",
            return_value={"id": "1001", "apk_subdir": "wechat", "build_param": "CHANNEL=wechat"},
        ):
            triple = resolve_jenkins_channel_params("1001")
        self.assertEqual(triple["VERSION_CHANNEL_ID"], "1001")
        self.assertEqual(triple["CHANNEL"], "1001")
        self.assertEqual(triple["RELEASE_CHANNEL"], "wechat")

    def test_apply_overwrites_params(self):
        with mock.patch(
            "services.commercial_release_plan.get_channel_by_id",
            return_value={"id": "1001", "apk_subdir": "wechat", "build_param": ""},
        ):
            params = apply_jenkins_channel_params({"RELEASE_CHANNEL": "stale", "CHANNEL": "x"}, "1001")
        self.assertEqual(params["CHANNEL"], "1001")
        self.assertEqual(params["VERSION_CHANNEL_ID"], "1001")
        self.assertEqual(params["RELEASE_CHANNEL"], "wechat")

    def test_generated_commercial_job_retains_bootstrap_parameters(self):
        from xml.etree import ElementTree
        from services.jenkins_manager import _generate_job_config_xml

        xml = _generate_job_config_xml("isolated", {"unity_versions": ["6000.3.29f1"]}, "commercial")
        job = ElementTree.fromstring(xml)
        definitions = job.findall(".//parameterDefinitions/*")
        for name in ("PROJECT_ID", "GAME_ID", "GAME_KEY", "PORTAL_BASE_URL", "CLIENT_SERVER_MODE"):
            matches = [node for node in definitions if node.findtext("name") == name]
            self.assertEqual(len(matches), 1, name)
            if name == "GAME_KEY":
                self.assertEqual(matches[0].tag, "hudson.model.PasswordParameterDefinition")
                self.assertFalse(matches[0].findtext("defaultValue"))
        self.assertIn("commercial_android_pipeline.sh", xml)

    def test_empty_channel_rejected(self):
        with self.assertRaises(ValueError):
            resolve_jenkins_channel_params("")


if __name__ == "__main__":
    unittest.main()
