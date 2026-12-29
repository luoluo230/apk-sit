# -*- coding: utf-8 -*-
"""Build status sync: Jenkins SUCCESS/FAILURE → release order transitions."""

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

from services.release import order_build_sync as obs
from services.release import order_crud as oc
from services.release import release_order_service as ros


def _building_row(order_id: str = "ro-b1", project_id: str = "p1") -> dict:
    return {
        "release_order_id": order_id,
        "project_id": project_id,
        "version_id": "v1",
        "version_code": "100",
        "status": "building",
        "payload": '{"build_job_id":"117","jenkins_instance_id":"8082"}',
    }


class JenkinsProgressPctTests(unittest.TestCase):
    def test_no_guessed_progress(self):
        for status in ("BUILDING", "QUEUED", "UNKNOWN"):
            self.assertIsNone(ros._jenkins_progress_pct({"building": True, "status": status}))
        self.assertIsNone(ros._jenkins_progress_pct({"status": "UNKNOWN"}))

    def test_success_returns_100(self):
        self.assertEqual(ros._jenkins_progress_pct({"building": False, "result": "SUCCESS"}), 100)

    def test_failure_returns_100_bar_complete(self):
        self.assertEqual(ros._jenkins_progress_pct({"building": False, "result": "FAILURE"}), 100)


class SyncReleaseOrderBuildStatusTests(unittest.TestCase):
    def test_observe_live_job_or_unavailable_instance(self):
        from contextlib import ExitStack
        row = _building_row()
        order = dict(row, payload={"build_job_id": "117", "jenkins_instance_id": "8082",
                                   "jenkins_job": "P7Smoke", "jenkins_params": {"hidden": 1}})
        with ExitStack() as stack:
            patch = lambda obj, attr: stack.enter_context(mock.patch.object(obj, attr))
            patch(obs, "init_db")
            patch(obs, "_get_conn").return_value.execute.return_value.fetchone.return_value = row
            patch(oc, "_order_from_row").return_value = order
            write = patch(obs, "get_cursor")
            url = stack.enter_context(mock.patch("services.jenkins_manager.get_jenkins_url_for_instance"))
            builds = stack.enter_context(mock.patch("services.jenkins_manager.get_builds_dir_for_instance"))
            status = stack.enter_context(mock.patch("services.jenkins.get_build_status"))
            url.return_value = None
            self.assertEqual(obs.build_observation("p1", "ro-b1")["phase"], "unknown")
            status.assert_not_called()
            url.return_value = "http://j"
            for value, phase in (("UNKNOWN", "unknown"), ("BUILDING", "running"), ("QUEUED", "accepted")):
                status.return_value = {"building": value != "UNKNOWN", "status": value}
                sample = obs.build_observation("p1", "ro-b1")
                self.assertEqual(sample["phase"], phase)
                self.assertNotIn("payload", sample)
                self.assertEqual(status.call_args.kwargs["job_name"], "P7Smoke")
                self.assertTrue(status.call_args.kwargs["strict"])
                self.assertEqual(builds.call_args.kwargs["job_name"], "P7Smoke")
            write.assert_not_called()

    def test_history_uses_recorded_job_for_same_number(self):
        from services import build_history_service as history
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(history.jm, "get_instance_by_id", return_value={"jenkins_home": folder, "port": 18753}), \
             mock.patch.object(history.jm, "resolve_jenkins_home", return_value=folder):
            for job, status in (("Android", "SUCCESS"), ("Custom", "FAILURE")):
                work = Path(folder, "jobs", job, "builds", "1")
                work.mkdir(parents=True)
                (work / "build.xml").write_text(f"<build><result>{status}</result></build>")
                (work / "log").write_text(job)
            record = {"instance_id": "test", "jenkins_job": "Custom", "build_number": 1}
            with mock.patch.object(history, "_load_records", return_value=[record]):
                result = history.build_detail_enriched("test", 1)
                self.assertEqual(result["result"], "FAILURE")
                self.assertEqual(result["log"], "Custom")
                self.assertIn("/job/Custom/1/", result["console_url"])

    def test_jenkins_start_and_end_times_match_in_list_and_detail(self):
        from datetime import datetime
        from pathlib import Path
        import tempfile
        from services import build_history_service as history

        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(history.jm, "get_instance_by_id", return_value={"jenkins_home": folder, "port": 18753}), \
             mock.patch.object(history.jm, "resolve_jenkins_home", return_value=folder):
            work = Path(folder, "jobs", "Custom", "builds", "9")
            work.mkdir(parents=True)
            xml = work / "build.xml"
            xml.write_text("<build><timestamp>1798532530000</timestamp><startTime>1798532541967</startTime>"
                           "<duration>40029</duration><result>SUCCESS</result></build>")
            record = {"instance_id": "test", "jenkins_job": "Custom", "build_number": 9}
            for detail in (False, True):
                row = history._resolve_build_status(record, detail_mode=detail)
                self.assertEqual(row["started_at"], str(datetime.fromtimestamp(1798532541)))
                self.assertEqual(row["ended_at"], str(datetime.fromtimestamp(1798532581)))
                self.assertEqual(row["duration_seconds"], 40.029)
            for body in ("<duration>0</duration>", "<result>SUCCESS</result>",
                         "<duration>-1</duration><result>FAILURE</result>"):
                xml.write_text("<build><timestamp>1798532541965</timestamp>" + body + "</build>")
                self.assertNotIn("ended_at", history._load_local_build_meta(str(work.parents[0]), 9))

    def test_strict_status_never_guesses_from_folder(self):
        import tempfile
        from services import jenkins
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(jenkins, "_fetch_build_status_from_api", return_value=None):
            for number in (1, 2):
                if number == 2:
                    os.mkdir(os.path.join(folder, "2"))
                sample = jenkins.get_build_status(number, builds_dir=folder, strict=True)
                self.assertEqual(sample, {"building": False, "status": "UNKNOWN"})

    def test_jenkins_failure_transitions_to_build_failed(self):
        row = _building_row()
        order = {
            "release_order_id": "ro-b1",
            "project_id": "p1",
            "version_id": "v1",
            "version_code": "100",
            "status": "building",
            "payload": {"build_job_id": "117", "jenkins_instance_id": "8082"},
        }
        updated = {**order, "status": "build_failed"}
        with mock.patch.object(obs, "init_db"), \
             mock.patch.object(obs, "_db_lock"), \
             mock.patch.object(obs, "_get_conn") as conn, \
             mock.patch("services.jenkins.get_build_status", return_value={"building": False, "status": "FAILURE", "error": "compile error"}), \
             mock.patch("services.jenkins_manager.get_jenkins_url_for_instance", return_value="http://j"), \
             mock.patch("services.jenkins_manager.get_builds_dir_for_instance", return_value="/tmp/builds"), \
             mock.patch.object(oc, "_order_from_row", side_effect=[order, updated]), \
             mock.patch.object(oc, "get_release_order", return_value=updated), \
             mock.patch.object(obs, "get_cursor") as cursor_cm, \
             mock.patch.object(obs, "_event"):
            conn.return_value.execute.return_value.fetchone.return_value = row
            cursor_cm.return_value.__enter__.return_value = mock.MagicMock()
            cursor_cm.return_value.__exit__.return_value = False
            out = ros.sync_release_order_build_status("p1", "ro-b1", actor="tester")
        self.assertEqual(out["status"], "build_failed")

    def test_jenkins_success_transitions_to_artifacts_ready(self):
        row = _building_row()
        order = {
            "release_order_id": "ro-b1",
            "project_id": "p1",
            "version_id": "v1",
            "version_code": "100",
            "status": "building",
            "payload": {"build_job_id": "118", "jenkins_instance_id": "8082"},
        }
        version = {
            "id": "v1",
            "version_code": "100",
            "apk_url": "https://cdn/a.apk",
            "resource_url": "https://cdn/r",
            "config_url": "https://cdn/c",
        }
        updated = {**order, "status": "artifacts_ready"}
        with mock.patch.object(obs, "init_db"), \
             mock.patch.object(obs, "_db_lock"), \
             mock.patch.object(obs, "_get_conn") as conn, \
             mock.patch("services.jenkins.get_build_status", return_value={"building": False, "status": "SUCCESS"}), \
             mock.patch("services.jenkins_manager.get_jenkins_url_for_instance", return_value="http://j"), \
             mock.patch("services.jenkins_manager.get_builds_dir_for_instance", return_value="/tmp/builds"), \
             mock.patch("services.apk_artifact_service.finalize_apk_from_jenkins_build"), \
             mock.patch.object(obs, "_find_version", return_value=version), \
             mock.patch.object(obs, "_artifact_rows", return_value=[("apk", "u1", "p1"), ("resource", "u2", "p2"), ("config", "u3", "p3")]), \
             mock.patch.object(oc, "_order_from_row", side_effect=[order, updated]), \
             mock.patch.object(oc, "get_release_order", return_value=updated), \
             mock.patch.object(obs, "get_cursor") as cursor_cm, \
             mock.patch.object(obs, "_event"):
            conn.return_value.execute.return_value.fetchone.return_value = row
            cursor_cm.return_value.__enter__.return_value = mock.MagicMock()
            cursor_cm.return_value.__exit__.return_value = False
            out = ros.sync_release_order_build_status("p1", "ro-b1", actor="system")
        self.assertEqual(out["status"], "artifacts_ready")

    def test_sync_building_release_orders_polls_each_row(self):
        with mock.patch.object(obs, "init_db"), \
             mock.patch.object(obs, "_db_lock"), \
             mock.patch.object(obs, "_get_conn") as conn, \
             mock.patch.object(obs, "sync_release_order_build_status", side_effect=[{"status": "artifacts_ready"}, {"status": "build_failed"}]) as sync:
            conn.return_value.execute.return_value.fetchall.return_value = [
                {"project_id": "p1", "release_order_id": "ro-1"},
                {"project_id": "p1", "release_order_id": "ro-2"},
            ]
            rows = ros.sync_building_release_orders("p1")
        self.assertEqual(sync.call_count, 2)
        self.assertEqual(len(rows), 2)


if __name__ == "__main__":
    unittest.main()
