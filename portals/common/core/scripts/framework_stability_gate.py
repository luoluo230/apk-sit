"""Run Unity against a disposable seven-node server with jitter and a forced restart."""
import argparse
from contextlib import ExitStack, suppress
import json
import os
from pathlib import Path
import shutil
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


def exercise(root, opts, stack):
    args = SimpleNamespace(repo=opts.repo, mongo=opts.mongo, redis=opts.redis, server_bin=opts.server_bin,
                           agent_bin=None, lifecycle=False, canvas=False, telemetry=False, broadcast=False, unity=None)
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
            server = g.spawn(stack, exe.parent, [exe, "--servers=" + handles["selection"], "--headless-seconds=180"])
            g.wait_port(port, server)
            code = unity.wait(timeout=85)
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
        shutil.copyfile(source, target)
        stack.callback(target.unlink, missing_ok=True)
        stack.callback(meta.unlink, missing_ok=True)
        cluster = exercise(Path(directory), opts, stack)
    if any(g.probe(cluster).values()):
        raise RuntimeError("Cluster still listening")
    print("PASS delayed link, concurrent writes, crash, authenticated resume, persistence and cleanup")


if __name__ == "__main__":
    main()
