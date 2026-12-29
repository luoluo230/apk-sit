# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from services.release.jenkins_step_detection import parse_detection_steps, skeleton_detection_steps


class JenkinsStepDetectionTests(unittest.TestCase):
    def test_skeleton_steps_are_pending(self):
        steps = skeleton_detection_steps("android")
        self.assertGreaterEqual(len(steps), 4)
        self.assertTrue(all(s["status"] == "pending" for s in steps))
        self.assertIn("apk_build", [s["id"] for s in steps])
        ios = skeleton_detection_steps("ios")
        self.assertIn("ios_testflight", [s["id"] for s in ios])

    def test_selected_steps_follow_params(self):
        steps = parse_detection_steps(
            "",
            parameters={
                "CONFIG_EXPORT_ENABLED": "false",
                "RESOURCE_BUILD_ENABLED": "true",
                "HOT_RELEASE_ENABLED": "false",
                "APK_BUILD_ENABLED": "true",
            },
            building=True,
        )
        ids = [s["id"] for s in steps]
        self.assertEqual(ids, ["env_prep", "resource_build", "apk_build"])
        self.assertTrue(all(s["status"] == "pending" for s in steps))

    def test_custom_job_has_no_implied_steps_or_percent(self):
        from services.release.jenkins_step_detection import attach_detection_to_build

        running = attach_detection_to_build({"building": True})
        self.assertIsNone(running["detection_progress_pct"])
        self.assertFalse(running["detection_current_step"])
        success = attach_detection_to_build(
            {"result": "SUCCESS"}, log_text="APK 文件: builds/Job-9.apk"+chr(10)+"Finished: SUCCESS")
        self.assertIsNone(success["detection_progress_pct"])
        steps = {s["id"]: s for s in success["detection_steps"]}
        self.assertEqual(steps["apk_build"]["status"], "success")
        self.assertEqual(steps["config_export"]["status_label"], "未上报")
        self.assertEqual(steps["resource_build"]["status"], "unknown")
        self.assertIsNone(steps["resource_build"]["progress_pct"])

    def test_apk_line_read_from_windows_and_utf8_logs(self):
        from services.jenkins import _decode_text_best_encoding

        line = "APK 文件: builds/job-8.apk"
        for encoding in ("gbk", "utf-8", "utf-8-sig"):
            self.assertEqual(_decode_text_best_encoding(line.encode(encoding)), line)
        self.assertEqual(_decode_text_best_encoding((line + "末").encode()[:-1]), line)

    def test_progress_marks_completed_and_running(self):
        log = """
[阶段 0] 环境准备
======= 可插拔版本构建流水线 =======
[阶段 1] 配置导出发布
=== Step 1: 配置导出发布 (ConfigRemotePublish) ===
Step 1 完成
[阶段 2] 资源打包
=== Step 2: 资源打包 ===
"""
        steps = parse_detection_steps(
            log,
            parameters={
                "CONFIG_EXPORT_ENABLED": "true",
                "RESOURCE_BUILD_ENABLED": "true",
                "HOT_RELEASE_ENABLED": "true",
                "APK_BUILD_ENABLED": "false",
            },
            building=True,
        )
        by_id = {s["id"]: s for s in steps}
        self.assertEqual(by_id["env_prep"]["status"], "success")
        self.assertEqual(by_id["config_export"]["status"], "success")
        self.assertEqual(by_id["resource_build"]["status"], "running")
        self.assertEqual(by_id["hot_release"]["status"], "pending")
        self.assertNotIn("apk_build", by_id)

    def test_aborted_marks_stopped(self):
        log = """
[阶段 0] 环境准备
======= 可插拔版本构建流水线 =======
[阶段 1] 配置导出发布
=== Step 1: 配置导出发布 ===
"""
        steps = parse_detection_steps(
            log,
            parameters={"CONFIG_EXPORT_ENABLED": "true", "RESOURCE_BUILD_ENABLED": "true"},
            building=False,
            result="ABORTED",
            stopped=True,
        )
        by_id = {s["id"]: s for s in steps}
        self.assertEqual(by_id["env_prep"]["status"], "success")
        self.assertEqual(by_id["config_export"]["status"], "stopped")
        self.assertEqual(by_id["resource_build"]["status"], "pending")

    def test_failure_marks_red(self):
        log = """
[阶段 1] 配置导出发布
=== Step 1: 配置导出发布 ===
FAIL: Step1 ConfigRemotePublish 退出
"""
        steps = parse_detection_steps(
            log,
            parameters={"CONFIG_EXPORT_ENABLED": "true"},
            building=False,
            result="FAILURE",
        )
        by_id = {s["id"]: s for s in steps}
        self.assertEqual(by_id["config_export"]["status"], "failed")

    def test_ios_catalog_includes_ipa_steps(self):
        steps = parse_detection_steps(
            "",
            parameters={
                "CONFIG_EXPORT_ENABLED": "true",
                "RESOURCE_BUILD_ENABLED": "true",
                "HOT_RELEASE_ENABLED": "true",
                "APK_BUILD_ENABLED": "false",
                "IOS_BUILD_ENABLED": "true",
                "EXTERNAL_UPLOAD_TESTFLIGHT": "true",
                "RELEASE_PLATFORM": "iOS",
            },
            building=True,
            platform="ios",
        )
        ids = [s["id"] for s in steps]
        self.assertIn("ios_xcode_export", ids)
        self.assertIn("ios_ipa_archive", ids)
        self.assertIn("ios_testflight", ids)
        self.assertNotIn("apk_build", ids)

    def test_push_overrides_log(self):
        steps = parse_detection_steps(
            "",
            parameters={"CONFIG_EXPORT_ENABLED": "true", "RESOURCE_BUILD_ENABLED": "true"},
            building=True,
            platform="android",
            pushed_steps={
                "env_prep": {"status": "success"},
                "config_export": {"status": "running"},
            },
        )
        by_id = {s["id"]: s for s in steps}
        self.assertEqual(by_id["env_prep"]["status"], "success")
        self.assertEqual(by_id["config_export"]["status"], "running")
        self.assertEqual(by_id["config_export"]["source"], "jenkins_push")


if __name__ == "__main__":
    unittest.main()
