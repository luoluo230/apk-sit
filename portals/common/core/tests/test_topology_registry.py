# -*- coding: utf-8 -*-
"""Topology registry IO mocks. Plan P1-01 Step 3."""

from __future__ import annotations

import unittest
from unittest.mock import patch


class TopologyRegistryTests(unittest.TestCase):
    def test_agent_polling_shares_only_fresh_matching_handshakes(self):
        from services.ops import gateway_samples
        from unittest.mock import Mock
        handshake = Mock(side_effect=[(True, ""), (False, ""), (False, "")])
        with patch.object(gateway_samples, "_observations", {}), \
             patch.object(gateway_samples, "monotonic", return_value=10) as clock:
            read = lambda port: gateway_samples.sample("local", port, "/ws/", 1, handshake)
            self.assertTrue(read(8101))
            self.assertTrue(read(8101))
            self.assertFalse(read(8102))
            clock.return_value = 12
            self.assertFalse(read(8101))
        self.assertEqual(handshake.call_count, 3)

    def test_remote_process_state_survives_failed_probe(self):
        from services.ops.topology_registry import _refresh_services_live_state

        for reported in ("RUNNING", "UNKNOWN", "FAILED", "STOPPED"):
            with self.subTest(reported=reported):
                original = dict(service_id="queue-test", service_port=0, run_state=reported)
                observed, = _refresh_services_live_state([original], agent={"agent_id": "remote"},
                                                         fast_probe=True)
                self.assertEqual(observed["probe_status"], "FAIL")
                self.assertEqual(observed["run_state"], reported)
                self.assertEqual(observed["status"], "STOPPED" if reported == "STOPPED" else "OFFLINE")
                self.assertNotIn("probe_status", original)

    def test_gateway_and_relay_probe_their_own_endpoints(self):
        from services.ops import runtime_orchestrator as ops
        from services.ops import gateway_samples

        with patch.object(gateway_samples, "_observations", {}), \
             patch.object(ops, "_ws_handshake_probe", return_value=(False, "refused")) as ws, \
             patch.object(ops, "_probe_tcp_open", return_value=False) as tcp:
            status = ops._resolve_service_runtime_state
            gateway = dict(service_id="gateway-cn-1", service_port=42003, ws_path="/edge/")
            self.assertEqual(status(gateway, host="localhost", fast_probe=True)["probe_status"], "FAIL")
            ws.assert_called_once_with("localhost", 42003, path="/edge/", timeout_sec=0.8)
            tcp.assert_not_called()
            auth = dict(service_id="auth-cn-1", cluster_relay_port=42102)
            self.assertEqual(status(auth, cluster_status={"auth-cn-1": "ONLINE"})["probe_status"], "FAIL")
            tcp.assert_called_once_with("127.0.0.1", 42102, timeout=0.8)
            self.assertEqual(status(dict(auth, cluster_relay_port="invalid"))["probe_status"], "FAIL")
            self.assertEqual(tcp.call_count, 1)

    def test_preset_uses_free_ports_only(self):
        from services.ops import topology_graph as graph

        source = {"id": "gateway", "ui": {"ports": {"out": [{"id": "busy"}, {"id": "free"}]}}}
        target = {"id": "game", "ui": {"ports": {"in": [{"id": "in-2"}]}}}
        edges = [{"from": "gateway", "from_port": "busy", "to": "other"}]
        with patch.object(graph.topo, "_can_link_nodes", return_value=True):
            graph._link_preset([source], edges, target)
            graph._link_preset([source], edges, dict(target, id="game2"))
        self.assertEqual(len(edges), 2)
        self.assertEqual((edges[1]["from_port"], edges[1]["to_port"]), ("free", "in-2"))

    def test_foreign_agent_cannot_be_claimed_or_updated(self):
        from services.ops import agent_registry as agents, topology_registry as registry

        svc = dict(service_id="gateway", status="STOPPED")
        rows = {agents.CANONICAL_LOCAL_AGENT_ID: dict(project_id="owner", services=[svc])}
        with patch.object(agents, "_load_agent_registry_v2", return_value=rows), \
             patch.object(registry, "_load_agent_registry_v2", return_value=rows), \
             patch.object(registry, "_save_agent_registry_v2") as save:
            self.assertFalse(agents._ensure_canonical_local_agent("foreign", [svc]))
            self.assertFalse(agents._ensure_canonical_local_agent("owner", [dict(svc, env_key="testing")]))
            registry._update_canonical_service_runtime("gateway", project_id="foreign", status="RUNNING")
            self.assertEqual(svc["status"], "STOPPED")
            save.assert_not_called()
            registry._update_canonical_service_runtime("gateway", project_id="owner", status="RUNNING")
            save.assert_called_once()
            self.assertEqual(svc["status"], "RUNNING")

    def test_import_refuses_mixed_and_ambiguous_scopes_before_write(self):
        from services.ops import cluster_importer as importer, cross_bind
        cross_bind.wire_all()
        first = dict(ServerId="gateway", Metadata={"ProjectId": "p", "EnvKey": "dev"})
        for other, error in [
            (first, "invalid_cluster_server_id"),
            (dict(ServerId="other", Metadata={"ProjectId": "q"}), "cluster_project_mismatch"),
            (dict(ServerId="ops", Metadata={"EnvKey": "production"}), "cluster_scope_mismatch"),
        ]:
            with self.assertRaisesRegex(ValueError, error):
                importer._cluster_scope([first, other], "p")
        with patch.object(importer, "_load_cluster_json", return_value=[first]), \
             patch.object(importer, "_project_has_cluster_json", return_value=True), \
             patch.object(importer, "_load_nodes", return_value=[dict(id="gateway", project_id="q")]), \
             patch.object(importer, "_save_nodes") as save:
            self.assertEqual(importer._sync_cluster_to_agents("p")["error"], "cluster_node_scope_conflict")
            save.assert_not_called()

    def test_reading_local_graph_preserves_manual_bindings_and_content(self):
        from services.ops import topology_registry as registry
        graph = {"nodes": [{"id": "gateway-cn-1"}], "meta": {"runtime_topology": True}}
        row = dict(project_id="p", topology_id="manual", env_key="testing")
        with patch.object(registry, "_migrate_topology_storage_if_needed"), \
             patch.object(registry, "_list_topologies", return_value=[row]), \
             patch.object(registry, "_load_topology_contents", return_value={"manual": graph}), \
             patch.object(registry, "_project_has_cluster_json", return_value=True), \
             patch.object(registry, "_load_node_agent_bindings", return_value={"manual::gateway-cn-1": "remote"}), \
             patch.object(registry, "_load_node_service_bindings", return_value={"manual::gateway-cn-1": "custom"}), \
             patch.object(registry, "_save_node_agent_bindings") as agents, \
             patch.object(registry, "_save_node_service_bindings") as services:
            result = registry._resolve_topology_context("p", "testing", "manual")
            self.assertEqual(result["topology"], graph)
            agents.assert_not_called()
            services.assert_not_called()

    def test_heartbeat_cannot_replay_persisted_or_expired_values(self):
        from services.ops import heartbeat_samples as samples

        agent = dict(project_id="p", env_key="dev", agent_id="device", status="ONLINE",
                     last_seen="now", metrics={"cpu_percent": 80})
        with patch.object(samples, "monotonic", return_value=10) as clock:
            samples.record_heartbeat(agent, {"metrics": {"qps": 0, "rtt_ms": None}})
            live = samples.current_heartbeat("p", "development", "device")
            self.assertEqual(live["qps"], 0)
            self.assertNotIn("cpu_percent", live)
            self.assertNotIn("rtt_ms", live)
            self.assertIsNone(samples.current_heartbeat("p", "prod", "device"))
            self.assertIsNone(samples.current_heartbeat("other", "dev", "device"))
            clock.return_value = 26
            self.assertIsNone(samples.current_heartbeat("p", "dev", "device"))

    def test_sample_time_is_independent_of_host_timezone(self):
        from services.ops import sample_time
        from services.ops.agent_registry import _parse_iso_ts

        stamp = 1704067200.0
        for value in ("2024-01-01T00:00:00Z", "2024-01-01T08:00:00+08:00",
                      "2024-01-01T00:00:00", "2023-12-31T19:00:00-05:00"):
            self.assertEqual(_parse_iso_ts(value), stamp)
            with patch.object(sample_time, "time", return_value=stamp + 5):
                self.assertEqual(sample_time.elapsed_seconds(value), 5)
            with patch.object(sample_time, "time", return_value=stamp - 5):
                self.assertIsNone(sample_time.elapsed_seconds(value))
        self.assertIsNone(sample_time.elapsed_seconds("invalid"))

    def test_scoped_sample_history_excludes_stale_future_invalid_and_duplicate_reads(self):
        from collections import OrderedDict
        from services.ops import heartbeat_samples as samples
        from services.ops.agent_registry import _overlay_live_metrics

        agent = dict(project_id="qa", env_key="dev", agent_id="one", status="ONLINE",
                     metrics=dict(cpu_percent=90), services=[dict(service_id="web", metrics=dict(cpu_percent=90))])
        with patch.object(samples, "_samples", OrderedDict()), patch.object(samples, "_history", OrderedDict()):
            samples.record_heartbeat(agent, {"metrics": dict(cpu_percent=False, mem_percent=120,
                                                            disk_percent=float("nan"), qps=-1)})
            self.assertFalse(samples.history_points([agent]))
            samples.record_heartbeat(agent, {"metrics": {"control": dict(cpu_percent=0), "business": dict(conn=7)},
                                             "services": [dict(service_id="web", metrics=dict(service_memory_mb=10))]})
            samples.record_heartbeat(dict(agent, project_id="other"), {"metrics": dict(cpu_percent=33)})
            samples.record_heartbeat(dict(agent, env_key="production"), {"metrics": dict(cpu_percent=44)})
            for _ in range(3):
                _overlay_live_metrics(agent, ["one"])
                self.assertEqual(agent["metrics"]["control"]["cpu_percent"], 0)
                self.assertEqual(agent["metrics"]["business"]["conn"], 7)
                self.assertEqual(agent["services"][0]["metrics"]["service_memory_mb"], 10)
            points = samples.history_points([agent, dict(agent, env_key="development", member_agent_ids=["one"])])
            self.assertEqual(len(points), 1)
            for shift in (-1, 3601):
                with patch.object(samples, "time", return_value=points[0]["_ts"] + shift):
                    self.assertFalse(samples.history_points([agent]))
            samples.record_heartbeat(agent, {"metrics": {"rtt_ms": 7}})
            _overlay_live_metrics(agent, [])
            self.assertNotIn("cpu_percent", agent["metrics"])
            self.assertFalse(agent["services"][0]["metrics"])
            samples.record_heartbeat(dict(agent, status="OFFLINE"), {"metrics": {"cpu_percent": 8}})
            _overlay_live_metrics(agent, [])
            self.assertFalse(agent["metrics_live"])
            self.assertEqual(len(samples.history_points([agent])), 2)

    def test_empty_binding_does_not_borrow_a_different_graph(self):
        from services.ops import topology_registry as registry

        with patch.object(registry, "_runtime_default_topology_id", return_value="default"), \
             patch.object(registry, "_load_scope_agent_bindings", side_effect=lambda tid: {} if tid == "new" else {"x": "wrong"}):
            self.assertEqual(registry._resolve_scope_agent_bindings_for_scope("new", "p", "testing"), {})

    def test_gateway_must_be_unambiguous_and_scoped(self):
        from services.ops import topology_registry as registry

        gateway = dict(enabled=True, project_id="p", env="dev", topology_id="a", ops_base_url="http://localhost:1")
        rows = [dict(gateway, **diff) for diff in (
            {"project_id": "q"}, {"env": "production"}, {"topology_id": "b"}, {"enabled": False}, {"env": ""}
        )]
        with patch.object(registry, "_load_nodes", return_value=rows):
            resolve = lambda: registry._topology_gateway_node("p", "development", "a")
            self.assertEqual(resolve(), {})
            rows.append(gateway)
            self.assertEqual(resolve(), gateway)
            rows.append(dict(gateway, ops_base_url="http://localhost:2"))
            self.assertEqual(resolve(), {})

    def test_parallel_edges_keep_one_link_per_peer(self):
        from services.ops.topology_contracts import _index_topology_graph

        ids, incoming, outgoing = _index_topology_graph({
            "nodes": [{"id": "a", "server_id": "gateway"}, {"id": "b", "server_id": "auth"}],
            "edges": [{"from": "a", "to": "b", "id": name} for name in ("login", "logout")],
        })
        self.assertEqual(ids["a"], "gateway")
        self.assertEqual(list(incoming["b"]), ["gateway"])
        self.assertEqual(list(outgoing["a"]), ["auth"])

    def test_stale_release_binding_has_no_default_network_profile(self):
        from services.release.scope_resolver import resolve_network_profile
        from services.ops import topology_registry as registry

        scope = {"project_id": "canvasqa", "env_key": "development", "override": {"topology_id": "deleted"}}
        with patch.object(registry, "_migrate_topology_storage_if_needed"), \
             patch.object(registry, "_list_topologies", return_value=[{"topology_id": "other"}]), \
             patch.object(registry, "_runtime_default_topology_id") as fallback:
            self.assertEqual(resolve_network_profile(scope), ({}, "topology"))
            fallback.assert_not_called()

    @patch("services.ops.topology_registry._migrate_topology_storage_if_needed")
    @patch("services.ops.topology_registry._load_topology_registry", return_value=[])
    @patch("services.ops.topology_registry._load_topology_contents", return_value={})
    def test_list_topologies_empty(self, _mock_contents, _mock_registry, _mock_migrate):
        from services.ops.topology_registry import _list_topologies

        rows = _list_topologies("DemoProj", "production")
        self.assertEqual(rows, [])

    @patch("services.ops.topology_registry._purge_design_demo_topology_registry")
    @patch("services.ops.topology_registry._migrate_topology_storage_if_needed")
    @patch("services.ops.topology_registry._load_topology_registry")
    @patch("services.ops.topology_registry._load_topology_contents", return_value={})
    def test_list_topologies_filters_env(self, _mock_contents, mock_registry, *_patches):
        mock_registry.return_value = [
            {"topology_id": "t1", "project_id": "DemoProj", "env_key": "production", "name": "Prod"},
            {"topology_id": "t2", "project_id": "DemoProj", "env_key": "development", "name": "Dev"},
        ]
        from services.ops.topology_registry import _list_topologies

        rows = _list_topologies("DemoProj", "production")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["topology_id"], "t1")


if __name__ == "__main__":
    unittest.main()
