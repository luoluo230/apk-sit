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


def exercise(root, opts, stack):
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
    parser.add_argument("--routes", action="store_true")
    parser.add_argument("--provider-fixture", action="store_true")
    parser.add_argument("--probe", type=Path)
    parser.add_argument("--mongo", type=Path, default=Path("C:/Program Files/MongoDB/Server/6.0/bin/mongod.exe"))
    parser.add_argument("--redis", type=Path, default=Path("C:/Program Files/Memurai/memurai.exe"))
    opts = parser.parse_args()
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
