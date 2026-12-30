# -*- coding: utf-8 -*-
"""Tests for ops runtime_service._runtime_active_for_scope."""

from __future__ import annotations

import unittest
from unittest import mock


class RuntimeActiveForScopeTests(unittest.TestCase):
    def test_edits_wait_only_for_matching_transition(self):
        from services.ops.topology_service import require_idle, TopologyInProgress

        scope = dict(project_id="one", env_key="development", topology_id="map-a")
        start = dict(scope, op="start", status="running", run_id="start", created_at="2026-12-30T10:00:00Z")
        stop = dict(scope, op="stop", status="queued", run_id="stop", created_at="2026-12-30T10:00:02Z")
        with mock.patch("services.ops.runtime_service._load_runtime_runs", return_value=[start]) as history:
            for other in (dict(project_id="two"), dict(env_key="testing"), dict(topology_id="map-b")):
                require_idle(dict(scope, **other))
            with self.assertRaises(TopologyInProgress) as active:
                require_idle(scope)
            self.assertEqual(active.exception.run_id, "start")
            require_idle(scope, stopping=True)
            history.return_value = [start, stop]
            with self.assertRaises(TopologyInProgress) as active:
                require_idle(scope, stopping=True)
            self.assertEqual(active.exception.run_id, "stop")
            stop["status"] = "success"
            start["updated_at"] = "2026-12-30T11:00:00Z"
            require_idle(scope)

    def test_no_start_run(self):
        with mock.patch("services.ops.runtime_service._load_runtime_runs", return_value=[]):
            from services.ops.runtime_service import _runtime_active_for_scope

            out = _runtime_active_for_scope("p1", "development", "topo-1")
        self.assertFalse(out["active"])
        self.assertEqual(out["reason"], "no_start_run")

    def test_start_pending(self):
        rows = [
            {
                "project_id": "p1",
                "env_key": "development",
                "topology_id": "topo-1",
                "op": "start",
                "status": "running",
                "run_id": "run-42",
                "updated_at": "2026-07-22T10:00:00Z",
            }
        ]
        with mock.patch("services.ops.runtime_service._load_runtime_runs", return_value=rows):
            from services.ops.runtime_service import _runtime_active_for_scope

            out = _runtime_active_for_scope("p1", "development", "topo-1")
        self.assertFalse(out["active"])
        self.assertEqual(out["run_id"], "run-42")
        self.assertEqual(out["reason"], "start_in_progress")

    def test_stopped_after_start(self):
        rows = [
            {
                "project_id": "p1",
                "env_key": "development",
                "topology_id": "topo-1",
                "op": "start",
                "status": "running",
                "run_id": "run-1",
                "updated_at": "2026-07-22T09:00:00Z",
            },
            {
                "project_id": "p1",
                "env_key": "development",
                "topology_id": "topo-1",
                "op": "stop",
                "status": "success",
                "run_id": "run-stop",
                "updated_at": "2026-07-22T10:00:00Z",
            },
        ]
        with mock.patch("services.ops.runtime_service._load_runtime_runs", return_value=rows):
            from services.ops.runtime_service import _runtime_active_for_scope

            out = _runtime_active_for_scope("p1", "development", "topo-1")
        self.assertFalse(out["active"])
        self.assertEqual(out["reason"], "stopped_after_start")


def test_completed_start_requires_live_listener_and_correct_scope():
    import socket
    from services.ops.runtime_service import _runtime_active_for_scope as active
    from services.ops import runtime_readiness as readiness

    scope = dict(project_id="p1", env_key="testing", topology_id="t1")
    run = dict(scope, run_id="start", op="start", status="success", created_at="2026-01-01T01:00:00Z",
               updated_at="2026-01-01T03:00:00Z", items=[dict(node_id="local", status="SUCCESS")])
    rows = [run]
    with mock.patch("services.ops.runtime_service._load_runtime_runs", return_value=rows), \
         mock.patch.object(readiness, "_load_topology_registry", return_value=[scope]), \
         mock.patch.object(readiness, "_load_topology_contents") as contents:
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            node = dict(id="local", role="custom", daemon_port=server.getsockname()[1],
                        ui={"remote": {"host": "127.0.0.1"}})
            contents.return_value = {"t1": {"nodes": [node]}}
            assert active(**scope)["live_verified"]
            assert not active("p1", "production", "t1")["active"]
            node["id"] = "unexpected"
            assert not active(**scope)["active"]
            node["id"] = "local"
        assert not active(**scope)["active"]
        rows.append(dict(scope, run_id="stop", op="stop", status="success", created_at="2026-01-01T02:00:00Z"))
        assert active(**scope)["reason"] == "stopped_after_start"


def test_ensure_joins_existing_start_and_rejects_stop():
    from services.ops.runtime_ensure_service import ensure_runtime_for_scope as ensure

    running = dict(run_id="current", active=False, reason="start_in_progress")
    with mock.patch("services.ops.runtime_service._runtime_active_for_scope", side_effect=[
        running, dict(running, active=True), dict(running, reason="stop_in_progress"),
        running, dict(running, run_id="other", active=True)
    ]), mock.patch("services.ops.runtime_orchestrator._spawn_runtime_start_orchestration") as spawn:
        result = ensure("p", "dev", "t", "admin")
        assert result["active"] and not result["started"]
        assert not ensure("p", "dev", "t", "admin")["active"]
        assert not ensure("p", "dev", "t", "admin")["active"]
        spawn.assert_not_called()


def test_start_worker_exception_saved():
    from services.ops import runtime_orchestrator as orch

    def fail(run_id):
        raise RuntimeError("private traceback")

    with mock.patch.object(orch, "_runtime_run_patch") as patch:
        orch._run_worker_safely(fail, "run-1")
        assert patch.call_args.kwargs["status"] == "failed"
        assert "private traceback" not in str(patch.call_args.kwargs["logs_append"])


def test_stop_cancels_only_own_start_and_worker_does_not_launch():
    from services.ops import helpers  # noqa: F401
    from services.ops import runtime_orchestrator as orch

    first = dict(project_id="p", env_key="testing", topology_id="top", op="start",
                 status="running", run_id="first", items=[dict(node_id="one")])
    other = dict(first, run_id="other", project_id="elsewhere")
    with mock.patch.object(orch, "_load_runtime_runs", return_value=[first, other]), \
         mock.patch.object(orch, "_upsert_runtime_run") as upsert:
        assert orch._cancel_runtime_start_runs_for_scope("p", "testing", "top") == 1
        upsert.assert_called_once_with(first)
        assert first["status"] == "canceled" and other["status"] == "running"
    with mock.patch.object(orch, "_find_runtime_run", return_value=first), \
         mock.patch.object(orch, "_ensure_runtime_infra_ports") as infra:
        orch._runtime_orchestrate_start_worker("first", "p", "testing", "top", [], [], {}, {}, "tester")
        infra.assert_not_called()


if __name__ == "__main__":
    unittest.main()
