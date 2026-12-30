"""Deploy and manage private portal instances from this checkout. Standard library only."""
import argparse
from contextlib import contextmanager, nullcontext
import hashlib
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

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from web_network import APPS, HOST, configure, healthy, origin

ROOT = SCRIPTS.parent
CORE = ROOT / "portals/common/core"
REQUIREMENTS = [CORE / name for name in ("requirements.txt", "requirements-prod.txt")]
MARKER = ".apk-site-web-v1"


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", nargs="?", choices=["deploy", "check", "stop", "status", "restart", "update", "logs",
                        "autostart", "disable-autostart", "resume"], default="deploy")
    cli.add_argument("--mode", choices=[*APPS, "all"])
    for mode in APPS:
        cli.add_argument(f"--{mode}-port", type=int)
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share")
    key = hashlib.sha256(str(ROOT).encode()).hexdigest()[:10]
    cli.add_argument("--install-dir", type=Path, default=base / "ApkSite" / ("Web-" + key))
    cli.add_argument("--wheelhouse", type=Path)
    cli.add_argument("--access", choices=["local", "lan", "remote"])
    cli.add_argument("--ip", help="local IPv4 interface (mandatory for remote/VPN)")
    names = cli.add_mutually_exclusive_group()
    names.add_argument("--domain", help="DNS name for all three ports")
    names.add_argument("--clear-domain", dest="domain", action="store_const", const="", help="use the interface IP again")
    cli.add_argument("--cert", type=Path, help="TLS certificate chain PEM")
    cli.add_argument("--key", type=Path, help="TLS private key PEM")
    cli.add_argument("--http", action="store_true", help="explicitly disable TLS")
    cli.add_argument("--at-boot", action="store_true", help="use system startup instead of user login")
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


def preflight(home, config, modes, running, restart):
    ports = config["ports"]
    for info in running.values():
        if not restart and (info["ports"] != ports or info.get("config", config) != config
                            or ("config" not in info and config["access"] != "local")):
            raise RuntimeError("运行配置不同，请使用 Restart")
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
        if mode in running and running[mode]["port"] == port and running[mode].get("config", {}).get("host", HOST) == config["host"]:
            if restart or healthy(mode, port, config):
                continue
            raise RuntimeError(f"{mode} 已运行但健康检查失败，请查看日志后执行 Restart")
        try:
            with socket.socket() as sock:
                if os.name == "nt":
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((config["host"], port))
                sock.listen(1)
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
              "cryptography, psutil, requests, oss2, mistune, waitress, websocket, cheroot.wsgi, cheroot.ssl.builtin"]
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
        print("[安装] Web 依赖、Waitress 和 Cheroot")
        subprocess.run(args, check=True)
        subprocess.run([*pip, "check"], check=True)
        subprocess.run(verify, check=True)
        stamp.write_text(version, encoding="ascii")
    print("[检查] Python 依赖正常")
    return python


@contextmanager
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
        # Keep immutable BaaS catalogs inside the versioned tree, away from player data.
        for relative in ("packages/baas_shared/error_codes.json", "data/afk_shared/baas_bundle.json",
                         "data/afk_shared/afk_home_economy.json"):
            dest = portals / "shared" / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, dest)
        live = home / "portals"
        old = Path(tmp) / "previous"
        if live.exists():
            live.rename(old)
        try:
            portals.rename(live)
            print("[安装] 已更新站点代码，保留独立数据目录")
            yield
        except BaseException:
            if live.exists():
                live.rename(portals)
            if old.exists():
                old.rename(live)
            raise


def launch(home, python, mode, config):
    ports = config["ports"]
    token = secrets.token_hex(16)
    port = ports[mode]
    log = home / (mode + ".log")
    args = [str(python), "-I", "-u", "-X", "utf8", str(ROOT / "scripts/web_portal_worker.py"),
            mode, token, json.dumps(config)]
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
                if healthy(mode, port, config) and process.poll() is None:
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
    marker = home / MARKER
    if home.is_relative_to(ROOT) or ROOT.is_relative_to(home):
        raise RuntimeError("请将安装目录选在源码目录之外")
    if home.exists() and not marker.is_file() and any(home.iterdir()):
        raise RuntimeError("不能在非空、非本工具创建的目录中部署")
    profile = home / "deployment.json"
    saved = json.loads(profile.read_text(encoding="utf8")) if profile.exists() else {}
    modes = (list(APPS) if options.mode == "all" else [options.mode]) if options.mode else saved.get("modes", ["admin"])
    if action in ("stop", "status", "logs", "autostart", "disable-autostart", "resume") and not marker.is_file():
        raise RuntimeError("尚未部署")
    if action == "logs":
        for mode in modes:
            log = home / (mode + ".log")
            print(f"--- {log} ---")
            if log.is_file():
                with log.open("rb") as stream:
                    stream.seek(max(0, log.stat().st_size - 65536))
                    print("\n".join(stream.read().decode("utf8", "replace").splitlines()[-50:]))
        return
    if action in ("autostart", "disable-autostart"):
        from web_startup import register
        if not saved:
            raise RuntimeError("请先部署")
        register(home, action == "autostart", options.at_boot)
        return
    if action not in ("stop", "status"):
        if options.wheelhouse and not options.wheelhouse.is_dir():
            raise RuntimeError(f"找不到离线依赖目录 {options.wheelhouse}")
        previous = saved.get("config", {})
        config = configure(options, previous)
        config["ports"] = {m: getattr(options, m + "_port") if getattr(options, m + "_port") is not None
                           else previous.get("ports", {}).get(m, 5003+i) for i, m in enumerate(APPS)}
        print(f"[访问] {config['access']}  {config['host']}")
        if action == "check":
            running = {m: info for m in APPS if (info := active(home, m))}
            preflight(home, config, modes, running, False)
            environment(home, None, True)
            return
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
            for mode in modes:
                info = running.get(mode)
                if not info or not healthy(mode, info["port"], info.get("config")):
                    raise RuntimeError(f"{mode} 未运行或健康检查失败")
                show_address(mode, info.get("config", {"ports": info["ports"]}))
            return
        deploy(home, modes, config, running, options)
    if action == "resume":
        # Stay attached to the OS service until all managed processes have stopped.
        while any(active(home, mode) for mode in modes):
            time.sleep(3)


def show_address(mode, config):
    print(f"[正常] {mode} {origin(config, config['ports'][mode])}{APPS[mode][1]}")


def deploy(home, modes, config, running, options):
    profile = home / "deployment.json"
    restart = options.action in ("restart", "update")
    resume = options.action == "resume"
    if restart and set(running) - set(modes):
        raise RuntimeError("其他门户正在使用共享代码，请执行 Restart -Mode all")
    preflight(home, config, modes, running, restart)
    if resume and not (profile.exists() and (home / "portals").is_dir()):
        raise RuntimeError("没有可恢复的部署")
    if restart:
        for mode in reversed(modes):
            stop(home, mode)
        running.clear()
    python = environment(home, options.wheelhouse, bool(running) or resume)
    with nullcontext() if running or resume else stage(home):
        started = []
        try:
            for mode in modes:
                if mode not in running:
                    launch(home, python, mode, config)
                    started.append(mode)
                show_address(mode, config)
            selected = [mode for mode in APPS if mode in modes or mode in running]
            tmp = profile.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(modes=selected, config=config), indent=2), encoding="utf8")
            tmp.replace(profile)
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
