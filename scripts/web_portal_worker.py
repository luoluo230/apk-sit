"""Local supervisor and WSGI worker. A deliberate stop never triggers crash recovery."""
import importlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from threading import Thread
import time

import psutil
from waitress import create_server

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_web import MARKER, exclusive
from web_network import APPS, origin, private_app


def serve(home, mode, token, config):
    supervisor = psutil.Process(int(os.environ.pop("PORTAL_SUPERVISOR")))
    ports, host = config['ports'], config['host']
    port = ports[mode]
    state = home / (mode + ".json")
    request = home / (mode + ".stop")
    if not (home / MARKER).is_file():
        raise RuntimeError("Missing installation marker")
    os.environ.update(APP_ENV="development", APP_PORTAL_MODE=mode, APK_PORT=str(port), APK_HOST=host,
                      DATABASE_URL="sqlite://", USE_SQLITE="true", ENABLE_DOWNLOAD_FILE_SERVICE="false",
                      ENABLE_BACKGROUND_SCHEDULER="false", BACKUP_SCHEDULED="false")
    for name, number in ports.items():
        os.environ[name.upper() + "_PORT"] = str(number)
        os.environ[name.upper() + "_PUBLIC_URL"] = origin(config, number)
    os.environ["PUBLIC_URL"] = origin(config, port)
    password = home / "initial-admin.txt"
    first = not (home / "data/apk_site.db").exists()
    if first and not password.exists():
        with open(os.open(password, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(20))
    if first:
        os.environ["PORTAL_DEV_ADMIN_PASSWORD"] = password.read_text(encoding="utf8").strip()
    sys.path.insert(0, str(home))
    app = importlib.import_module(f"portals.{APPS[mode][0]}.wsgi").app
    if app.config["APP_PORTAL_MODE"] != mode:
        raise RuntimeError("Unexpected portal mode")
    if first:
        from repositories.admin import users_repo
        users_repo.save()
        if not users_repo.verify_password("admin", os.environ["PORTAL_DEV_ADMIN_PASSWORD"]):
            raise RuntimeError("Administrator initialization failed")
    os.environ.pop("PORTAL_DEV_ADMIN_PASSWORD", None)
    if config["access"] != "local":
        app = private_app(app, config)
    if config["cert"]:
        from cheroot.ssl.builtin import BuiltinSSLAdapter
        from cheroot.wsgi import Server
        server = Server((host, port), app)
        server.ssl_adapter = BuiltinSSLAdapter(config["cert"], config["key"])
        server.prepare()
        run = server.serve
    else:
        server = create_server(app, host=host, port=port)
        run = server.run
    tmp = state.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(id=token, mode=mode, port=port, ports=ports, config=config, pid=os.getpid())), encoding="utf8")
    tmp.replace(state)

    # Do not let idle HTTP keep-alives hold the installation lock during a restart.
    listener = Thread(target=run, daemon=True)
    listener.start()
    try:
        while listener.is_alive() and supervisor.is_running():
            if request.is_file() and request.read_text(encoding="ascii") == token:
                break
            time.sleep(0.3)
    finally:
        if config["cert"]:
            server.stop()
        else:
            server.close()
            server.task_dispatcher.shutdown()


def supervise(mode, token):
    stop = Path(mode + ".stop")
    state = Path(mode + ".json")

    def stopping():
        return stop.is_file() and stop.read_text(encoding="ascii") == token

    os.environ["PORTAL_SUPERVISOR"] = str(os.getpid())
    attempts = 0
    try:
        while not stopping():
            started = time.monotonic()
            rc = subprocess.call([sys.executable, "-I", "-X", "utf8", "-u", __file__, *sys.argv[1:], "worker"])
            if stopping() or not state.exists() or json.loads(state.read_text())["id"] != token:
                return rc
            if time.monotonic() - started > 60:
                attempts = 0
            attempts += 1
            if attempts > 4:
                print("Repeated failures, recovery halted")
                return 1
            print(f"{mode} worker exited ({rc}), recovery {attempts}/4")
            for _ in range(10 * 2 ** (attempts - 1)):
                if stopping():
                    return 0
                time.sleep(.1)
    finally:
        state.unlink(missing_ok=True)
        stop.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[-1] == "worker":
        serve(Path.cwd(), sys.argv[1], sys.argv[2], json.loads(sys.argv[3]))
    else:
        with exclusive(Path(sys.argv[1] + ".lock")):
            sys.exit(supervise(sys.argv[1], sys.argv[2]))
