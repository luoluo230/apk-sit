"""Install a private, local portal instance from this checkout. Standard library only."""
import argparse
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "portals/common/core"
APPS = {"admin": ("intranet", "/login"), "player": ("extranet", "/"), "forum": ("forum", "/forum")}
REQUIREMENTS = [CORE / name for name in ("requirements.txt", "requirements-prod.txt")]
HOST = "127.0.0.1"
MARKER = ".apk-site-web-v1"


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", nargs="?", choices=["deploy", "check", "stop", "status", "restart"], default="deploy")
    cli.add_argument("--mode", choices=[*APPS, "all"], default="admin")
    for index, mode in enumerate(APPS):
        cli.add_argument(f"--{mode}-port", type=int, default=5003 + index)
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share")
    key = hashlib.sha256(str(ROOT).encode()).hexdigest()[:10]
    cli.add_argument("--install-dir", type=Path, default=base / "ApkSite" / ("Web-" + key))
    cli.add_argument("--wheelhouse", type=Path)
    return cli


@contextmanager
def exclusive(path):
    """OS releases the lock even after a process crash."""
    with path.open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise BlockingIOError(f"任务正在运行，请勿重复操作。{path.name}") from exc
        yield


def active(home, mode):
    path = home / (mode + ".lock")
    if not path.exists():
        return None
    try:
        with exclusive(path):
            return None
    except BlockingIOError:
        info = json.loads((home / (mode + ".json")).read_text(encoding="utf8"))
        if info.get("mode") != mode or not isinstance(info.get("port"), int):
            raise RuntimeError(f"{mode} 实例信息损坏")
        return info


def stop(home, mode):
    info = active(home, mode)
    if info:
        (home / (mode + ".stop")).write_text(info["id"], encoding="ascii")
        for _ in range(100):
            time.sleep(0.15)
            try:
                with exclusive(home / (mode + ".lock")):
                    print(f"[停止] {mode}")
                    return
            except BlockingIOError:
                continue
        raise RuntimeError(f"{mode} 停止超时，请检查日志")


def http_get(port, path):
    conn = HTTPConnection(HOST, port, timeout=2)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read(65536)
    finally:
        conn.close()


def healthy(mode, port):
    try:
        status, data = http_get(port, "/health")
        if status != 200 or json.loads(data) != {"status": "ok", "service": "apk-site"}:
            return False
        status, body = http_get(port, APPS[mode][1])
        return status == 200 and b"<html" in body.lower()
    except (OSError, HTTPException, ValueError):
        return False


def preflight(home, ports, modes, running, restart):
    if not restart and any(info["ports"] != ports for info in running.values()):
        raise RuntimeError("运行中的端口配置不同，改端口请执行 Restart")
    files = [*REQUIREMENTS, ROOT / "scripts/web_portal_worker.py", CORE / "config.py",
             CORE / "static/project_ui/platform.css", CORE / "templates/ops_shell.html"]
    files.extend(ROOT / "portals" / folder / "wsgi.py" for folder, _ in APPS.values())
    for file in files:
        if not file.is_file():
            raise RuntimeError(f"缺少文件 {file}")
    if any(not 1 <= port <= 65535 for port in ports.values()) or len(set(ports.values())) != len(ports):
        raise ValueError("三个门户端口必须互不相同，范围为 1 到 65535")
    parent = next(p for p in (home, *home.parents) if p.is_dir())
    if not os.access(parent, os.W_OK) or shutil.disk_usage(parent).free < 512 * 1024**2:
        raise RuntimeError(f"请检查写权限并至少预留 512 MB 可用空间。{parent}")
    for mode in modes:
        port = ports[mode]
        if mode in running and running[mode]["port"] == port:
            if restart or healthy(mode, port):
                continue
            raise RuntimeError(f"{mode} 已运行但健康检查失败，请查看日志后执行 Restart")
        try:
            with socket.socket() as sock:
                if os.name == "nt":
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind((HOST, port))
        except OSError as exc:
            raise RuntimeError(f"{mode} 端口 {port} 不可用，请改用其他端口。未终止现有服务。") from exc
    print("[检查] 入口、目录、磁盘、端口正常")


def environment(home, wheelhouse, check):
    venv = home / "venv"
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    stamp = venv / ".requirements"
    version = hashlib.sha256(b"".join(f.read_bytes() for f in REQUIREMENTS)).hexdigest()
    ready = python.is_file() and stamp.is_file() and stamp.read_text().strip() == version
    verify = [str(python), "-I", "-c", "import flask, flask_wtf, flask_session, redis, PIL, qrcode, "
              "cryptography, psutil, requests, oss2, mistune, waitress, websocket"]
    pip = [str(python), "-I", "-m", "pip"]
    usable = python.is_file() and subprocess.call(
        [str(python), "-I", "-c", "import pip"], stderr=subprocess.DEVNULL) == 0
    if ready:
        ready = (usable and subprocess.call(verify, stderr=subprocess.DEVNULL) == 0
                 and subprocess.call([*pip, "check"]) == 0)
    if not ready:
        if check:
            raise RuntimeError("虚拟环境或依赖尚未就绪，请执行 Deploy")
        if not usable:
            print("[安装] 创建独立 Python 环境")
            subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], check=True)
        args = [*pip, "install", "--disable-pip-version-check", "--no-input"]
        if wheelhouse:
            args.extend(["--no-index", "--find-links", str(wheelhouse.resolve())])
        for req in REQUIREMENTS:
            args.extend(["-r", str(req)])
        print("[安装] Web 依赖和 Waitress")
        subprocess.run(args, check=True)
        subprocess.run([*pip, "check"], check=True)
        subprocess.run(verify, check=True)
        stamp.write_text(version, encoding="ascii")
    print("[检查] Python 依赖正常")
    return python


def stage(home):
    """Only ship program files. Never import checkout credentials, databases or build instances."""
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        portals = Path(tmp) / "portals"
        target = portals / "common/core"
        target.mkdir(parents=True)
        for folder, _ in APPS.values():
            (portals / folder).mkdir()
            for name in ("__init__.py", "wsgi.py"):
                shutil.copyfile(ROOT / "portals" / folder / name, portals / folder / name)
        for name in ("app_new.py", "config.py", "utils.py"):
            shutil.copyfile(CORE / name, target / name)
        for name in ("config", "data", "models", "repositories", "routes", "services",
                     "server_frameworks", "utils", "scripts", "templates", "static", "translations"):
            for file in (CORE / name).rglob("*"):
                if not file.is_file() or file.is_symlink() or file.name.startswith("."):
                    continue
                relative = file.relative_to(CORE)
                if any(part in ("node_modules", "__pycache__", ".venv", ".git") for part in relative.parts):
                    continue
                if name not in ("templates", "static", "translations") and file.suffix != ".py":
                    continue
                dest = target / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, dest)
        live = home / "portals"
        old = Path(tmp) / "previous"
        if live.exists():
            live.rename(old)
        try:
            portals.rename(live)
        except OSError:
            if old.exists():
                old.rename(live)
            raise
    print("[安装] 已更新站点代码，保留独立数据目录")


def launch(home, python, mode, ports):
    token = secrets.token_hex(16)
    port = ports[mode]
    log = home / (mode + ".log")
    args = [str(python), "-I", "-u", "-X", "utf8", str(ROOT / "scripts/web_portal_worker.py"),
            mode, token, json.dumps(ports)]
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE",
               "APPDATA", "LOCALAPPDATA", "COMSPEC", "PATHEXT", "LANG", "SYSTEMDRIVE", "PROGRAMDATA"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    with log.open("ab") as stream:
        process = subprocess.Popen(args, cwd=home, env=env, stdin=subprocess.DEVNULL, stdout=stream,
                                   stderr=subprocess.STDOUT, **options)
    try:
        for _ in range(180):
            if process.poll() is not None:
                break
            state = home / (mode + ".json")
            if state.is_file() and json.loads(state.read_text(encoding="utf8"))["id"] == token:
                if healthy(mode, port) and process.poll() is None:
                    return
            time.sleep(0.25)
        raise RuntimeError(f"{mode} 启动或页面检查失败，日志 {log}")
    except BaseException:
        (home / (mode + ".stop")).write_text(token, encoding="ascii")
        if process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
        raise


def run(options):
    if not (3, 11) <= sys.version_info[:2] <= (3, 14):
        raise RuntimeError("需要 Python 3.11 到 3.14")
    home = options.install_dir.expanduser().resolve()
    print(f"[环境] Python {sys.version.split()[0]}  {home}")
    action = options.action
    modes = list(APPS) if options.mode == "all" else [options.mode]
    ports = {m: getattr(options, m + "_port") for m in APPS}
    marker = home / MARKER
    if home.is_relative_to(ROOT) or ROOT.is_relative_to(home):
        raise RuntimeError("请将安装目录选在源码目录之外")
    if home.exists() and not marker.is_file() and any(home.iterdir()):
        raise RuntimeError("不能在非空、非本工具创建的目录中部署")
    if action in ("check", "deploy", "restart") and options.wheelhouse and not options.wheelhouse.is_dir():
        raise RuntimeError(f"找不到离线依赖目录 {options.wheelhouse}")
    if action == "check":
        running = {m: info for m in APPS if (info := active(home, m))}
        preflight(home, ports, modes, running, False)
        environment(home, None, True)
        return
    if action in ("stop", "status") and not marker.is_file():
        raise RuntimeError("尚未部署")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not marker.exists():
        marker.touch(exist_ok=False)
    with exclusive(home / "deploy.lock"):
        running = {m: info for m in APPS if (info := active(home, m))}
        if action == "stop":
            for mode in reversed(modes):
                stop(home, mode)
            return
        if action == "status":
            failed = []
            for mode in modes:
                port = running.get(mode, {}).get("port")
                if port and healthy(mode, port):
                    print(f"[正常] {mode} http://{HOST}:{port}{APPS[mode][1]}")
                else:
                    failed.append(mode)
            if failed:
                raise RuntimeError("未运行或异常 " + ", ".join(failed))
            return
        restart = action == "restart"
        if restart and set(running) - set(modes):
            raise RuntimeError("其他门户正在使用共享代码，请执行 Restart -Mode all")
        preflight(home, ports, modes, running, restart)
        if restart:
            for mode in reversed(modes):
                stop(home, mode)
            running.clear()
        python = environment(home, options.wheelhouse, bool(running))
        if not running:
            stage(home)
        else:
            print("[复用] 已启动的站点保持运行。更新代码请执行 Restart")
        started = []
        try:
            for mode in modes:
                if mode not in running:
                    launch(home, python, mode, ports)
                    started.append(mode)
                print(f"[正常] {mode} http://{HOST}:{ports[mode]}{APPS[mode][1]}")
        except BaseException:
            for mode in reversed(started):
                stop(home, mode)
            raise
        if "admin" in modes and (home / "initial-admin.txt").exists():
            print(f"[登录] admin 初始密码见 {home / 'initial-admin.txt'}，修改密码后请删除该文件。")


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    try:
        run(parser().parse_args())
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"[失败] {exc}")
