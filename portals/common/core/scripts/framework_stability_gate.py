"""Run Unity against a disposable seven-node server with jitter and a forced restart."""
import argparse
from contextlib import ExitStack, suppress
import json
import os
from pathlib import Path
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace

import isolated_gameserver_gate as g


class DelayLink(socketserver.BaseRequestHandler):
    def relay(self, source, dest):
        try:
            index = 0
            while data := source.recv(65536):
                time.sleep((25, 60, 35)[index % 3] / 1000)
                dest.sendall(data)
                index += 1
        except OSError:
            pass
        finally:
            for conn in (source, dest):
                with suppress(OSError):
                    conn.shutdown(socket.SHUT_RDWR)

    def handle(self):
        try:
            upstream = socket.create_connection(("127.0.0.1", self.server.target), timeout=2)
        except OSError:
            return
        with upstream:
            upstream.settimeout(None)
            thread = threading.Thread(target=self.relay, args=(upstream, self.request), daemon=True)
            thread.start()
            self.relay(self.request, upstream)
            thread.join(2)


def local_provider(stack):
    import secrets
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    key = secrets.token_urlsafe(32)

    class Verifier(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.headers.get("Authorization") != "Bearer " + key:
                self.send_error(403)
                return
            fields = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            op = fields["operation"]
            proof = fields.pop("proof")
            valid = (fields["service"] == "probe" and fields["channel"] == "fixture" and
                     proof == "verified-" + op and op in ("login", "payment", "ad"))
            fields.update(verified=valid, subject="isolated-account", event_id="isolated-" + op)
            data = json.dumps(fields).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Verifier))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)
    catalog = {"products": {"pack": {"alpha": 2, "beta": 1}}, "ads": {"bonus": {"beta": 3}}}
    return dict(MA_PROVIDER_SERVICE="probe", MA_PROVIDER_KEY=key, MA_COMMERCE_CATALOG=json.dumps(catalog),
                MA_PROVIDER_URL=f"http://127.0.0.1:{server.server_port}/verify")


def published_reply(app, bundle, opts, stack):
    """Exercise the same scoped Web delivery route used by Unity."""
    from flask import send_from_directory
    from werkzeug.serving import make_server, WSGIRequestHandler
    from models.data import projects_db
    from repositories.admin.projects_repo import upsert_project
    from services.release.storage import upsert_scope, get_cursor, _upsert_bundle
    from services.release.scope_ids import build_scope_id
    import secrets

    class Silent(WSGIRequestHandler):
        def log_request(self, *args, **kwargs):
            pass

    server = make_server("127.0.0.1", 29659 if opts.player else 0, app, request_handler=Silent)
    stack.callback(server.server_close)
    base = "http://127.0.0.1:" + str(server.server_port)
    cdn = opts.release.resolve()
    scope_id = build_scope_id("test-project", "development", "local", "windows")
    key = secrets.token_hex(16)
    projects_db["test-project"] = dict(name="probe", game_id="probe-game", game_key=key,
                                       status="active", server_mode="topology", created_by="admin")
    upsert_project("test-project", projects_db["test-project"])
    scope = dict(scope_id=scope_id, project_id="test-project", env_key="development",
                 channel_id="local", platform="windows", active_bundle_id="iteration")
    upsert_scope(scope)
    doc = json.loads(json.loads((cdn / "release.json").read_text(encoding="utf8"))["payload"])
    bundle.update(scope, bundle_id="iteration", publish_status="published")
    bundle["client"].update(version_name=doc["version"], catalog_url=base + "/build/catalog.bin",
                            resource_relative_path="build", catalog_file_name="catalog.bin")
    with get_cursor() as cur:
        _upsert_bundle(cur, bundle)

    @app.get("/build/release.json")
    def index():
        return send_from_directory(cdn, "release.json")

    @app.get("/build/objects/<digest>")
    def obj(digest):
        return send_from_directory(cdn / "objects", digest)

    def serve():
        from models.db import reset_db_connection
        try:
            server.serve_forever()
        finally:
            reset_db_connection()

    worker = threading.Thread(target=serve, daemon=True)
    worker.start()
    stack.callback(worker.join)
    stack.callback(server.shutdown)
    params = dict(game_id="probe-game", game_key=key, env_key="development", channel="local", platform="windows")
    with app.test_client() as client:
        path = "/api/public/runtime-bootstrap"
        assert client.get(path, query_string=dict(params, channel="missing")).status_code == 404
        result = client.get(path, query_string=params)
        assert result.status_code == 200, result.status_code
        response = result.get_json()
        assert response["bootstrap"]["release_index_url"] == base + "/build/release.json"
        print("PASS runtime-bootstrap published scope, wrong channel rejected", flush=True)
    return dict(AUDIT_WEB=base, AUDIT_GAME_KEY=key, AUDIT_PUBLIC_KEY=str(opts.public_key.resolve()),
                AUDIT_CLIENT=doc["client"], AUDIT_RELEASE=doc["version"])


def exercise(root, opts, stack):
    if opts.release:
        from workstation_browser_gate import isolated_site
        import secrets
        site = root / "portal"
        site.mkdir()
        app, db = isolated_site(site, secrets.token_hex(16))
        import gc
        stack.callback(gc.collect)
        stack.callback(db.reset_db_connection, close_all=True)
    args = SimpleNamespace(repo=opts.repo, mongo=opts.mongo, redis=opts.redis, server_bin=opts.server_bin,
                           agent_bin=None, lifecycle=False, canvas=False, telemetry=False, broadcast=False, unity=None)
    args.provider = local_provider(stack) if opts.provider_fixture else None
    modules = ["Mail", "Shop", "Task", "Achievement", "Campaign", "Equipment", "Formation", "Hero", "Idle", "Tower", "Battle", "BattleSync",
               "Bag", "Chat", "Dungeon", "GuildActivity", "Team", "WorldBoss", "Friend", "Guild", "Arena", "Event", "Gacha"] if opts.routes else []
    config = {"modules": modules, "currencies": [{"id": "alpha", "initial": 27}, {"id": "beta", "initial": 1}],
              "actions": {"exchange": {"cost": {"alpha": 3}, "grant": {"beta": 6}, "limit": 1}}}
    config["currencies"].extend([{"id": "permit.x", "initial": 9}, {"id": "meter", "initial": 5},
                                 {"id": "result.A"}, {"id": "result.B"}])
    config["actions"].update({
        "supply": {"shop": "local.vendor", "cost": {"permit.x": 2, "meter": 1}, "limit": 1,
                   "grant": {"result.A": 2, "result.B": 1, "module.part": 3}},
        "choose": {"pool": "local.pool", "cost": {"permit.x": 1, "meter": 2}, "limit": 1,
                   "outcomes": [{"weight": 1, "grant": {"result.A": 1}}, {"weight": 2, "grant": {"result.B": 2}}]},
        "locked": {"shop": "local.vendor", "guard": "missing", "limit": 1, "grant": {"result.A": 1}},
        "unfunded": {"shop": "local.vendor", "cost": {"permit.x": 1, "meter": 99}, "grant": {"result.B": 3}},
    })
    config["boards"] = {"probe-ranking": "power"}
    if opts.routes:
        config.update(outputs=["module.part"], outputItems={"module.part": 712},
                      items={"712": {"category": "custom.slot", "bound": True}},
                      ids={"UseItem": {"module.part": 712}},
                      policies={"use.712": {"rewards": [{"RewardType": "currency", "ItemName": "beta", "Quantity": 1}]}},
                      guild={"MemberLimit": 6}, scene="probe.scene",
                      tasks=[dict(TaskId=71, Type="daily", Event="shop_purchase", Target=3)],
                      heroes=[dict(HeroId=782, TemplateId="probe-unit")],
                      stages=[dict(StageId="probe-zone", Index=23, IsUnlocked=True)],
                      battles={"probe-zone": {}})
    args.provider = dict(args.provider or {}, MA_GAME_RULES=json.dumps(config))
    handles = {}
    cluster = g.run(root, args, stack, handles=handles)
    port, path = cluster["gateway"]
    proxy = stack.enter_context(socketserver.ThreadingTCPServer(("127.0.0.1", 0), DelayLink))
    proxy.target = port
    proxy.daemon_threads = True
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    stack.callback(proxy.shutdown)
    url = f"ws://127.0.0.1:{proxy.server_address[1]}/{path.strip('/')}/"
    from services.release.bootstrap_response import bootstrap_response
    bundle = {"client": {"version_name": "1.0", "version_code": "1", "platform": "windows"},
              "server": {"topology_id": "test-topology", "runtime_run_id": "test-run",
                         "network_profile_snapshot": {"gateway_ws": url}}}
    reply = bootstrap_response("test-project", "local", bundle, {}, env_key="development")
    (root / "reply.json").write_text(json.dumps(reply), encoding="utf8")
    marker = root / "restart"
    env = dict(os.environ, AUDIT_URL=url, AUDIT_REPLY=str(root / "reply.json"), AUDIT_RESTART=str(marker),
               UNITY_E2E_DISABLE_AUTO_CONNECT="1", NO_PROXY="127.0.0.1,localhost")
    if opts.release:
        env.update(published_reply(app, bundle, opts, stack))
    if opts.player:
        player_log = opts.logs / "native.log"
        result = subprocess.run([opts.player, "-batchmode", "-nographics", "-logFile", player_log],
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=100,
            env=dict(env, MA_TEST_PORTAL=env["AUDIT_WEB"], CLIENT_ACCEPTANCE_GAME_ID="probe-game",
                     CLIENT_ACCEPTANCE_GAME_KEY=env["AUDIT_GAME_KEY"]))
        lines = player_log.read_text(encoding="utf8", errors="replace").splitlines()
        if (result.returncode or "PLAYER portal scope, version and gateway PASS" not in lines or
                lines.count("PLAYER init") != 1 or "PLAYER verified=True version=" + env["AUDIT_RELEASE"] not in lines):
            raise RuntimeError(f"Portal player failed. See {player_log}")
        print("PASS native IL2CPP player entered signed Web release with selected gateway", flush=True)
    if opts.routes:
        env["AUDIT_ROUTES"] = "1"
    if opts.provider_fixture:
        env["AUDIT_PROVIDER"] = "1"
    log = opts.logs / "unity.log"
    cmd = [opts.unity, "-batchmode", "-nographics", "-projectPath", opts.project,
           "-executeMethod", "TopologyServicesProbe.Run", "-logFile", log]
    with subprocess.Popen(cmd, env=env, creationflags=subprocess.CREATE_NO_WINDOW) as unity:
        try:
            deadline = time.monotonic() + 240
            while not marker.exists() and unity.poll() is None and time.monotonic() < deadline:
                time.sleep(.1)
            if not marker.exists():
                raise RuntimeError(f"Probe did not reach restart. See {log}")
            handles["server"].kill()
            handles["server"].wait(timeout=10)
            time.sleep(1)
            exe = handles["exe"]
            server = g.spawn(stack, exe.parent, [exe, "--servers=" + handles["selection"], "--headless-seconds=180"],
                             provider=args.provider)
            g.wait_port(port, server)
            code = unity.wait(timeout=170 if opts.routes else 85)
            if code or "AUDIT done" not in log.read_text(encoding="utf8", errors="replace") or not all(g.probe(cluster).values()):
                raise RuntimeError(f"Recovery failed. See {log}")
        finally:
            if unity.poll() is None:
                unity.kill()
    return cluster


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "project", "unity", "logs"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--server-bin", type=Path)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--public-key", type=Path)
    parser.add_argument("--player", type=Path)
    parser.add_argument("--routes", action="store_true")
    parser.add_argument("--provider-fixture", action="store_true")
    parser.add_argument("--probe", type=Path)
    parser.add_argument("--mongo", type=Path, default=Path("C:/Program Files/MongoDB/Server/6.0/bin/mongod.exe"))
    parser.add_argument("--redis", type=Path, default=Path("C:/Program Files/Memurai/memurai.exe"))
    opts = parser.parse_args()
    if opts.player and not opts.release:
        parser.error("--player requires --release")
    if bool(opts.release) != bool(opts.public_key):
        parser.error("--release and --public-key must be supplied together")
    opts.logs.mkdir(parents=True, exist_ok=False)
    source = opts.probe or opts.repo.parent / "tools/framework/TopologyServicesProbe.cs"
    target = opts.project / "Assets/Editor/TopologyServicesProbe.cs"
    meta = target.with_suffix(".cs.meta")
    if not (opts.project / "ProjectSettings/MAFramework.lock.json").is_file() or (opts.project / ".git").exists():
        raise ValueError("Pass a disposable exported networked project")
    if target.exists() or meta.exists():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        target.write_text(source.read_text(encoding="utf-8-sig") +
                          source.with_name("ResourceProbe.cs").read_text(encoding="utf-8"), encoding="utf-8")
        stack.callback(target.unlink, missing_ok=True)
        stack.callback(meta.unlink, missing_ok=True)
        cluster = exercise(Path(directory), opts, stack)
    if any(g.probe(cluster).values()):
        raise RuntimeError("Cluster still listening")
    print("PASS delayed link, concurrent writes, crash, authenticated resume, persistence and cleanup")


if __name__ == "__main__":
    main()
