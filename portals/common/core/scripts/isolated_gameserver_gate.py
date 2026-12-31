"""Exercise an existing Windows MA build with fresh loopback dependencies and ephemeral config."""

import argparse
from copy import deepcopy
import hashlib
import sys
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time

from gameserver_cluster_gate import endpoints, probe, resolve_config

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


_allocated = set()


def allocate():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    if port in _allocated:
        return allocate()
    _allocated.add(port)
    return port


def spawn(stack, directory, args, *, provider=None):
    def cleanup():
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=10)

    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"PATH", "TEMP", "TMP", "SYSTEMROOT", "WINDIR", "COMSPEC", "PROGRAMFILES"}}
    if provider:
        env.update(provider)
    env["CLUSTER_RELAY_TOKEN"] = secrets.token_urlsafe(32)
    stream = stack.enter_context((directory / (Path(args[0]).stem + ".log")).open("wb"))
    child = subprocess.Popen(args, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                             stdout=stream, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    stack.callback(cleanup)
    return child


def wait_port(port, child):
    for _ in range(100):
        if child.poll() is not None:
            raise RuntimeError(f"{Path(child.args[0]).name} exited {child.returncode}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.25):
                return
        except OSError:
            time.sleep(.1)
    raise TimeoutError(f"Port {port} did not open")


def configure(repo, temp, mongo, redis, ops_key, build):
    source = build or repo / "game-server/bin/Debug"
    if not build and not (source / "GameServer.GameServerApp.exe").is_file():
        source = repo / "game-server/bin/Release"
    exe = "GameServer.GameServerApp.exe"
    if not (source / exe).is_file():
        raise FileNotFoundError("Build GameServerApp first")
    dest = temp / "game-server/bin/Debug"
    dest.mkdir(parents=True)
    for path in source.iterdir():
        if path.is_file() and (path.suffix.lower() == ".dll" or path.name in
                               (exe, exe + ".config", "protocol-catalog.json", "GameServer.Dao.dll.config")):
            shutil.copyfile(path, dest / path.name)
    cluster = json.loads((repo / "config/cluster.json").read_text(encoding="utf-8-sig"))
    settings = {"Cluster": {"ConfigFile": "cluster.json", "EnableHotReload": False},
                "Mongo": {"ConnectionString": f"mongodb://127.0.0.1:{mongo}", "Database": "isolated",
                          "AllowInMemoryFallback": False, "EnsureIndexesOnStart": True},
                "Redis": {"Enabled": True, "Host": "127.0.0.1", "Port": redis, "KeyPrefix": "isolated"},
                "Realms": [{"ServerId": "r1", "Name": "Local", "Status": "Online", "IsRecommended": True},
                           {"ServerId": "r2", "Name": "Second", "Status": "Busy"},
                           {"ServerId": "r3", "Name": "Paused", "Status": "Maintenance"}],
                "Governance": {"EnvironmentName": "development"},
                "Security": {"EnforceChecks": True, "RequireMongoAvailable": True, "RequireRedisWhenEnabled": True},
                "Debug": {}, "Stability": {}}
    nodes = []
    for original in cluster["Servers"]:
        node = {key: original.get(key) for key in ("ServerId", "Type", "Role", "Category")}
        node["DownstreamServerIds"] = original.get("DownstreamServerIds") or []
        port = allocate()
        meta = {}
        kind = node["Type"]
        if kind in ("Auth", "Game"):
            meta["ClusterRelayPort"] = str(allocate())
        if kind == "Gateway":
            meta["WebSocketPath"] = (original.get("Metadata") or {}).get("WebSocketPath", "ws")
        node.update(Host="127.0.0.1", ProbeHost="127.0.0.1", Port=port, State="Online", Metadata=meta)
        nodes.append(node)
        settings[kind] = {"Host": "127.0.0.1", "Port": port, **meta}
    settings["Auth"].update(TokenIssuer="isolated", TokenExpireMinutes=10)
    settings["Ops"].update(WriteKeySha256=hashlib.sha256(ops_key.encode()).hexdigest())
    for cfg in (temp / "config", dest / "config"):
        cfg.mkdir()
        (cfg / "cluster.json").write_text(json.dumps({"Servers": nodes, "EnableHotReload": False}), encoding="utf-8")
        (cfg / "appsettings.json").write_text(json.dumps(settings), encoding="utf-8")
        content = source / "config/afk_authority_content.json"
        if content.is_file():
            shutil.copyfile(content, cfg / content.name)
    return dest / exe, nodes


def exercise_topology(cluster, nodes, key, directory):
    from services.ops_platform_gateway import OpsPlatformGateway

    gateway = OpsPlatformGateway()
    target = {"ops_base_url": "http://127.0.0.1:" + str(cluster["ops"][0]),
              "ops_write_key": key, "ops_read_key": key}
    actor = dict(actor="isolated", ticket_id="test-apply", reason="disposable local test")
    body = dict(project_id="test-project", env_key="development", topology_id="test-topology",
                cluster={"Servers": nodes, "EnableHotReload": False})
    result = gateway.apply_topology(target, payload=body, **actor)
    assert result["success"], (result["status"], result["message"][:160])
    assert result["data"]["server_count"] == len(nodes)
    path = directory / "config/cluster.json"
    baseline = path.read_bytes()
    assert all(s["Metadata"]["TopologyId"] == body["topology_id"] for s in json.loads(baseline)["Servers"])
    live = gateway.cluster(target, **actor)
    assert live["success"] and len(live["data"]["Servers"]) == len(nodes)
    assert all(s["Metadata"]["TopologyId"] == body["topology_id"] for s in live["data"]["Servers"])
    for case in ("environment", "project", "missing", "dangling", "duplicate", "move", "self"):
        bad = deepcopy(body)
        servers = bad["cluster"]["Servers"]
        if case == "environment":
            bad["env_key"] = "production"
        elif case == "project":
            bad["project_id"] = "different"
        elif case == "missing":
            bad.pop("topology_id")
        elif case == "dangling":
            servers[0]["DownstreamServerIds"] = ["unknown"]
        elif case == "duplicate":
            servers[1]["ServerId"] = servers[0]["ServerId"].upper()
        elif case == "move":
            next(s for s in servers if s["Type"] == "Ops")["Port"] = allocate()
        else:
            servers[0]["DownstreamServerIds"] = [servers[0]["ServerId"]]
        response = gateway.apply_topology(target, payload=bad, **actor)
        assert response["status"] == 400 and not response["success"], (case, response["status"])
        assert baseline == path.read_bytes()
    assert all(probe(cluster).values())
    print("Portal Ops apply PASS: live readback and seven rejected changes preserved the running cluster", flush=True)


def exercise_canvas(root, nodes, key, cluster, dependencies=None, agent_bin=None, telemetry=None):
    import logging
    from threading import Thread
    from playwright.sync_api import sync_playwright
    from werkzeug.serving import make_server
    from topology_browser_gate import isolated_site, login

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    password = secrets.token_urlsafe()
    os.environ["GAME_SERVER_REPO"] = str(root)
    site = root / ("control" if dependencies else "portal")
    site.mkdir()
    if dependencies:
        os.environ.update(GAME_SERVER_PROJECT_ID="test-project",
                          GAME_SERVER_MONGO_PORT=str(dependencies[0]), GAME_SERVER_REDIS_PORT=str(dependencies[1]),
                          CLUSTER_RELAY_TOKEN=secrets.token_urlsafe(32))
    app, db = isolated_site(site, password)
    from repositories.admin.projects_repo import upsert_project
    from server_frameworks.topology_plane import open_topology
    from services.ops import cluster_importer, topology_registry as registry
    from services.ops_platform_gateway import OpsPlatformGateway

    pid, env, tid = "test-project", "development", "test-topology"
    if dependencies:
        nodes = [n for n in nodes if n["Type"] == "Gateway"]
        assert len(nodes) == 1 and nodes[0]["Host"] == "127.0.0.1"
        assert Path(cluster_importer._resolve_game_server_repo()).resolve() == root.resolve()
        if Path(cluster_importer.CLUSTER_JSON_PATH).resolve() != (root / "config/cluster.json").resolve():
            raise RuntimeError("Cluster import must use the disposable configuration")
    upsert_project(pid, dict(name=pid, game_id=pid, server_mode="topology", created_by="林遥", status="active"))
    open_topology(pid, env, tid, "隔离联调", "林遥")
    graph = cluster_importer._build_cluster_topology_content(nodes, pid)
    for row in graph["nodes"]:
        row["env"] = env
    graph["meta"]["replace_all"] = True
    registry._save_topology_scoped(pid, env, tid, graph)
    if dependencies:
        assert registry._project_uses_runtime_topology(pid)
    if dependencies and not agent_bin:
        from services.ops.agent_registry import _upsert_agents_from_topology
        assert _upsert_agents_from_topology(pid, graph["nodes"])["updated"] == 1
    target = dict(id="isolated", project_id=pid, env=env, topology_id=tid, role="ops", enabled=True,
                  ops_base_url="http://127.0.0.1:" + str(cluster["ops"][0]), ops_read_key=key, ops_write_key=key)
    if agent_bin:
        target.update(id=nodes[0]["ServerId"], role="gateway", server_id=nodes[0]["ServerId"])
    registry._save_nodes([target])
    server = make_server("127.0.0.1", 0, app, threaded=True)
    base = f"http://127.0.0.1:{server.server_port}"
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with ExitStack() as stack, sync_playwright() as pw:
            agent = None
            if agent_bin:
                from online_agent_gate import register
                agent = register(stack, agent_bin, root, base, nodes[0], key, pid, env, tid)
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
            page.set_default_timeout(9000)
            page.set_default_navigation_timeout(25000)
            login(page, base, password)
            page.goto(f"{base}/admin/projects/{pid}/topologies/canvas?env_key={env}&topology_id={tid}", wait_until="domcontentloaded")
            page.locator("#nodeLayer > *").first.wait_for()
            if dependencies:
                from isolated_gateway_lifecycle import check_lifecycle
                check_lifecycle(page, base, pid, env, tid, nodes[0], cluster, agent)
                browser.close()
                return
            if page.locator("#toolSave").is_disabled():
                page.locator('[data-topology-left-tab="mode"]').click()
                page.locator('[data-mode-value="edit"]').click()
            with page.expect_response(lambda r: r.url.endswith("/topology/save")) as saved:
                page.locator("#toolSave").click()
            result = saved.value.json()
            assert saved.value.ok, (saved.value.status, result.get("error"))
            sync = result["sync"]
            assert sync["ok"], (sync.get("status"), sync.get("message"))
            assert "cluster" not in sync["data"] and key not in saved.value.text()
            page.locator("#modeLog").get_by_text("拓扑已保存并同步", exact=False).first.wait_for()
            if telemetry:
                from ops_telemetry_cases import check_telemetry
                check_telemetry(page, base, pid, env, cluster, telemetry)
            browser.close()
        read = OpsPlatformGateway().cluster(target, actor="isolated", reason="readback", ticket_id="verify")
        current = {s["ServerId"]: s for s in read["data"]["Servers"]}
        assert len(current) == len(nodes)
        for original in nodes:
            active = current[original["ServerId"]]
            for field in ("Host", "Port", "Type"):
                assert original[field] == active[field], (original["ServerId"], field, active[field])
            assert active["Metadata"]["TopologyName"] == "隔离联调"
        assert all(probe(cluster).values())
        print("Chrome canvas -> Portal save -> Ops apply -> live seven-node readback PASS", flush=True)
    finally:
        server.shutdown()
        server.server_close()
        db.reset_db_connection(close_all=True)


def exercise_unity(root, args, cluster):
    from services.release.bootstrap_response import bootstrap_response

    port, path = cluster["gateway"]
    profile = {"gateway_ws": f"ws://127.0.0.1:{port}/{path.strip('/')}/"}
    bundle = {"client": {"version_name": "1.0", "version_code": "1", "platform": "windows"},
              "server": {"topology_id": "test-topology", "runtime_run_id": "test-run",
                         "network_profile_snapshot": profile}}
    response = bootstrap_response("test-project", "local", bundle, {}, env_key="development")
    fixture = root / "bootstrap.json"
    fixture.write_text(json.dumps(response), encoding="utf-8")
    script = args.repo.parent / "tools/ci/Verify-TopologyBootstrap.ps1"
    subprocess.run(["powershell.exe", "-NoProfile", "-File", script, "-Unity", args.unity,
                    "-Bootstrap", fixture, "-Work", root], check=True)


def run_browser(root, nodes, key, cluster, dependencies=None, agent_bin=None, telemetry=None):
    from multiprocessing import get_context
    worker = get_context("spawn").Process(target=exercise_canvas, args=(root, nodes, key, cluster, dependencies, agent_bin, telemetry))
    worker.start()
    worker.join(420 if dependencies else (150 if telemetry else 75))
    if worker.is_alive():
        worker.terminate()
        worker.join()
        raise TimeoutError("Canvas test timeout")
    if worker.exitcode:
        raise RuntimeError(f"Canvas test exited {worker.exitcode}")


def run(root, args, stack, *, handles=None):
    mongo, redis = allocate(), allocate()
    data = root / "db"
    data.mkdir()
    database = spawn(stack, root, [args.mongo, "--bind_ip", "127.0.0.1", "--port", str(mongo),
                                   "--dbpath", data, "--quiet"])
    cache = spawn(stack, root, [args.redis, "--bind", "127.0.0.1", "--port", str(redis),
                               "--dir", root, "--appendonly", "no"])
    wait_port(mongo, database)
    wait_port(redis, cache)
    print("Isolated MongoDB and Redis listeners ready", flush=True)
    key = secrets.token_urlsafe(32)
    exe, nodes = configure(args.repo, root, mongo, redis, key, args.server_bin)
    selection = ",".join(n["ServerId"] for n in nodes)
    print("Selected nodes", selection, flush=True)
    cluster = endpoints(root / "config/cluster.json")
    if args.lifecycle or args.agent_bin:
        run_browser(root, nodes, key, cluster, (mongo, redis), args.agent_bin)
        assert not any(probe(cluster).values()), "Gateway did not stop"
    server = spawn(stack, exe.parent, [exe, "--servers=" + selection, "--headless-seconds=300"],
                   provider=getattr(args, "provider", None))
    wait_port(cluster["gateway"][0], server)
    wait_port(cluster["ops"][0], server)
    for _ in range(12):
        checks = probe(cluster)
        if all(checks.values()):
            print(json.dumps(checks), flush=True)
            break
        time.sleep(.5)
    else:
        raise RuntimeError(checks)
    exercise_topology(cluster, nodes, key, exe.parent)
    if args.canvas or args.telemetry:
        # Let Windows release all portal database handles before deleting the test directory.
        run_browser(root, nodes, key, cluster, telemetry=args.telemetry)
    if args.broadcast:
        from gateway_notice_gate import run_notice_checks
        gateway_id = next(n["ServerId"] for n in nodes if n["Type"] == "Gateway")
        run_notice_checks(cluster, key, gateway_id, args.broadcast)
        assert all(probe(cluster).values())
    if args.unity:
        exercise_unity(root, args, cluster)
        assert all(probe(cluster).values())
    if handles is not None:
        handles.update(server=server, exe=exe, selection=selection)
    return cluster


def main():
    parser = argparse.ArgumentParser()
    cfg = resolve_config()
    parser.add_argument("--repo", type=Path, default=cfg.parent.parent if cfg else None)
    parser.add_argument("--server-bin", type=Path)
    parser.add_argument("--unity", type=Path, help="Run the companion maclient Unity Editor test")
    parser.add_argument("--agent-bin", type=Path, help="Use the actual local ServerAgent executable to control Gateway")
    parser.add_argument("--broadcast", type=Path, help="Verify signed-in notice delivery from both GM portals")
    parser.add_argument("--telemetry", type=Path, help="Compare live request counts and portal readback")
    parser.add_argument("--canvas", action="store_true", help="Save to the isolated cluster in Chrome")
    parser.add_argument("--lifecycle", action="store_true", help="Also start and stop the isolated gateway from Chrome")
    parser.add_argument("--mongo", type=Path, default=Path("C:/Program Files/MongoDB/Server/6.0/bin/mongod.exe"))
    parser.add_argument("--redis", type=Path, default=Path("C:/Program Files/Memurai/memurai.exe"))
    args = parser.parse_args()
    if os.name != "nt" or not args.repo:
        parser.error("Provide a Windows MA server root via --repo")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        with ExitStack() as stack:
            cluster = run(root, args, stack)
        assert not any(probe(cluster).values()), "A test listener is still responding"
        print("Isolated processes stopped", flush=True)


if __name__ == "__main__":
    main()
