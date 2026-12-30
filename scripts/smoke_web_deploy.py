"""End-to-end one-click installation in a disposable, non-repository directory."""
import argparse
from contextlib import ExitStack
from http.cookiejar import CookieJar
from pathlib import Path
import os
import plistlib
import re
import signal
import time
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler

from deploy_web import APPS, HOST, ROOT, active, healthy
from web_network import http_get
from web_startup import WINDOWS, command, linux_job, mac_job, task_id


def login(port, password):
    client = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
    base = f"http://{HOST}:{port}"
    with client.open(base + "/login", timeout=10) as page:
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.read().decode()).group(1)
    form = urlencode(dict(username="admin", password=password, csrf_token=token)).encode()
    with client.open(base + "/login", data=form, timeout=10) as page:
        assert "/login" not in page.url and page.status == 200
    with client.open(base + "/admin/projects", timeout=10) as projects:
        assert "项目列表" in projects.read().decode() and "/login" not in projects.url


def smoke(home, wheels):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in APPS]
        for sock in sockets:
            sock.bind((HOST, 0))
        ports = dict(zip(APPS, [s.getsockname()[1] for s in sockets]))
    print("Test ports", ports, flush=True)

    def invoke(action, mode="all", fail=False, extra=()):
        if os.name == "nt":
            args = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    str(ROOT / "scripts/Deploy-WebOneClick.ps1"), "-Action", action, "-Mode", mode,
                    "-InstallDir", str(home)]
            for role, port in ports.items():
                args.extend([f"-{role}Port", str(port)])
            if wheels:
                args.extend(["-Wheelhouse", str(wheels)])
            extra = [arg[1:] if arg.startswith("--") else arg for arg in extra]
        else:
            script = "Deploy-WebOneClick.command" if sys.platform == "darwin" else "Deploy-WebOneClick.sh"
            args = [str(ROOT / script), action, "--mode", mode, "--install-dir", str(home)]
            for role, port in ports.items():
                args.extend([f"--{role}-port", str(port)])
            if wheels:
                args.extend(["--wheelhouse", str(wheels)])
        rc = subprocess.call([*args, *extra], timeout=400)
        assert (rc != 0) == fail, (action, rc)

    invoke("check", fail=True)
    assert not home.exists()
    with socket.socket() as other:
        other.bind((HOST, ports["admin"]))
        other.listen()
        invoke("deploy", fail=True)
        assert not (home / "venv").exists() and other.getsockname()[1] == ports["admin"]
    try:
        invoke("deploy", "admin")
        initial = active(home, "admin")
        assert initial and not active(home, "player")
        invoke("check")
        invoke("deploy")
        assert initial == active(home, "admin")
        invoke("status")
        assert all(healthy(m, port) for m, port in ports.items())
        assert not (home / ".env").exists()
        for name in ("packages/baas_shared/error_codes.json", "data/afk_shared/baas_bundle.json",
                     "data/afk_shared/afk_home_economy.json"):
            assert (home / "portals/shared" / name).read_bytes() == (ROOT / name).read_bytes()
        assert not (home / "portals/common/core/config/settings.json").exists()
        assert not (home / "data/jenkins_instances/8082").exists()
        invoke("restart", fail=True, extra=("--access", "remote", "--ip", "0.0.0.0"))
        assert active(home, "admin") == initial
        key = (home / "data/secret.key").read_bytes()
        note = home / "initial-admin.txt"
        password = note.read_text(encoding="utf8")
        login(ports["admin"], password)
        note.unlink()
        with socket.create_connection((HOST, ports["admin"]), timeout=5) as idle:
            idle.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\nConnection: keep-alive\r\n\r\n")
            assert b"200 OK" in idle.recv(4096)
            invoke("restart")
        assert key == (home / "data/secret.key").read_bytes() and not note.exists()
        assert initial["id"] != active(home, "admin")["id"]
        login(ports["admin"], password)
        invoke("status")
        # Terminate only the worker of this disposable installation. Its supervisor must recover it.
        pid = active(home, "admin")["pid"]
        os.kill(pid, signal.SIGTERM)
        for _ in range(120):
            time.sleep(.25)
            info = active(home, "admin")
            if info and info["pid"] != pid and healthy("admin", ports["admin"]):
                break
        else:
            raise AssertionError("worker was not restarted")
        login(ports["admin"], password)
        invoke("logs", "admin")
        if os.name != "nt":
            check_tls(home, invoke, ports)
    finally:
        invoke("stop")
    assert not any(active(home, m) for m in APPS)
    invoke("status", fail=True)
    check_startup(home, invoke, ports)
    print("PASS: install, conflicts, idempotency, 3 portals, login, crash recovery, restart, persistence, stop and resume")


def check_startup(home, invoke, ports):
    for boot in (False, True):
        plist = mac_job(home, "portal", boot)
        assert plistlib.loads(plist)["ProgramArguments"] == command(home)
        assert ("UserName" in plistlib.loads(plist)) == boot
        unit = linux_job(home, 1000, boot)
        assert (b"User=1000" in unit) == boot and b"resume" in unit
        if sys.platform == "darwin":
            subprocess.run(["plutil", "-lint", "-"], input=plist, check=True)
        elif sys.platform.startswith("linux") and os.environ.get("GITHUB_ACTIONS"):
            path = home / (task_id(home, boot) + ".service")
            path.write_bytes(unit)
            subprocess.run(["systemd-analyze", "verify", "--man=no", str(path)], check=True)
    if os.name == "nt":
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", "[void][scriptblock]::Create($env:JOB)"],
                       env=dict(os.environ, JOB=WINDOWS), check=True)
    resume = subprocess.Popen(command(home, windows=os.name == "nt"))
    try:
        for _ in range(180):
            time.sleep(.25)
            assert resume.poll() is None
            if all((home / (role + ".json")).exists() for role in ports):
                break
        else:
            raise AssertionError("startup did not restore the saved portals")
        time.sleep(.75)
        invoke("status")
    finally:
        invoke("stop")
        assert resume.wait(timeout=20) == 0
    assert not any(active(home, role) for role in ports)


def check_tls(home, invoke, ports):
    cert, key = home / "cert.pem", home / "key.pem"
    openssl = home / "openssl.cnf"
    openssl.write_text("[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=ext\n"
                       "[dn]\nCN=localhost\n[ext]\nsubjectAltName=DNS:localhost\n", encoding="ascii")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-config", str(openssl), "-keyout", str(key), "-out", str(cert)], check=True)
    tls = ("--cert", str(cert), "--key", str(key), "--domain")
    invoke("update", fail=True, extra=(*tls, "wrong.invalid"))
    invoke("update", extra=(*tls, "localhost"))
    invoke("status")
    config = active(home, "admin")["config"]
    assert config["domain"] == "localhost" and config["cert"]
    for role, port in ports.items():
        assert healthy(role, port, config)
    status, html = http_get(ports["player"], "/", config)
    assert status == 200 and b"http://127.0.0.1:" not in html
    invoke("update", extra=("--access", "local", "--clear-domain", "--http"))
    assert all(healthy(role, port) for role, port in ports.items())


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--wheelhouse", type=Path)
    opts = cli.parse_args()
    with TemporaryDirectory(prefix="web-deploy-") as folder:
        smoke(Path(folder) / "portal site", opts.wheelhouse)
