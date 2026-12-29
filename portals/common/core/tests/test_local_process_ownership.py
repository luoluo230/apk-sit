"""No existing host process is targeted. All children are disposable subprocesses."""
import subprocess
import sys

import pytest

from services.ops import local_processes as owned


NODE = {"project_id": "test", "env": "testing", "topology_id": "first"}
COMMAND = [sys.executable, "-c", "import time; time.sleep(90)"]


def test_service_handle_is_scoped(monkeypatch):
    from services.ops import topology_registry as ops

    sid = "gateway-cn-1"
    monkeypatch.setattr(ops, "_gameserver_tcp_probe_port", lambda *args: 0)
    monkeypatch.setattr(ops, "_set_daemon_state", lambda *args: None)
    monkeypatch.setattr(ops, "_clear_gameserver_session_marker", lambda **kwargs: None)
    child = owned.spawn(sid, NODE, COMMAND)
    try:
        for key in NODE:
            foreign = {**NODE, key: "other"}
            assert not ops._stop_gameserver_service(sid, foreign)["success"]
            assert not owned.owned_pid(sid, foreign)
            assert child.poll() is None
        with pytest.raises(ValueError):
            owned.spawn(sid, NODE, COMMAND)
        assert ops._stop_gameserver_service(sid, NODE)["success"]
        assert child.poll() is not None
        newer = owned.spawn(sid, NODE, COMMAND)
        with pytest.raises(ValueError):
            owned.stop(sid, NODE, child=child)
        assert newer.poll() is None
    finally:
        owned.stop(sid, NODE)


def test_unknown_listener_survives_stop(monkeypatch, tmp_path):
    from services.ops import topology_registry as ops

    with subprocess.Popen([sys.executable, "-u", "-c",
                           "import socket,time; s=socket.socket(); s.bind(('127.0.0.1',0)); "
                           "s.listen(); print(s.getsockname()[1]); time.sleep(90)"], stdout=subprocess.PIPE) as other:
        try:
            port = int(other.stdout.readline())
            monkeypatch.setattr(ops, "_gameserver_tcp_probe_port", lambda *args: port)
            monkeypatch.setattr(ops, "_daemon_log_path", lambda _: str(tmp_path / "log"))
            monkeypatch.setattr(ops, "_daemon_node_port", lambda _: port)
            node = dict(NODE, id="unknown", port=port)
            assert not ops._stop_gameserver_service("gateway-cn-1", node)["success"]
            assert not ops._stop_external_daemon_node(node)["success"]
            assert other.poll() is None
        finally:
            other.terminate()


def test_cluster_stop_matches_only_its_own_child():
    child = owned.spawn(owned.UNIFIED, NODE, COMMAND)
    try:
        owned.stop_unified("test", "testing", "other")
        assert child.poll() is None
        owned.stop_unified("test", "testing", "first")
        assert child.poll() is not None
    finally:
        owned.stop(owned.UNIFIED, NODE)


def test_dispatch_separates_shared_node_ids(monkeypatch):
    from services.ops import topology_registry as ops

    target = dict(NODE, id="app")
    monkeypatch.setattr(ops, "_load_nodes", lambda: [
        dict(target, project_id="other"), dict(target, env="production"), target,
    ])
    assert ops._resolve_ops_dispatch_node("test", "app", "testing") == target
