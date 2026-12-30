"""Private Waitress worker, invoked by deploy_web.py from its dedicated venv."""
import importlib
import json
import os
from pathlib import Path
import secrets
import sys
from threading import Thread
import time

from waitress import create_server

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_web import APPS, HOST, MARKER, exclusive


def serve(home, mode, token, ports):
    port = ports[mode]
    state = home / (mode + ".json")
    request = home / (mode + ".stop")
    if not (home / MARKER).is_file():
        raise RuntimeError("Missing installation marker")
    os.environ.update(APP_ENV="development", APP_PORTAL_MODE=mode, APK_PORT=str(port), APK_HOST=HOST,
                      DATABASE_URL="sqlite://", USE_SQLITE="true", ENABLE_DOWNLOAD_FILE_SERVICE="false",
                      ENABLE_BACKGROUND_SCHEDULER="false", BACKUP_SCHEDULED="false")
    for name, number in ports.items():
        os.environ[name.upper() + "_PORT"] = str(number)
        os.environ[name.upper() + "_PUBLIC_URL"] = f"http://{HOST}:{number}"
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
    server = create_server(app, host=HOST, port=port)
    tmp = state.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(id=token, mode=mode, port=port, ports=ports, pid=os.getpid())), encoding="utf8")
    tmp.replace(state)

    # Do not let idle HTTP keep-alives hold the installation lock during a restart.
    listener = Thread(target=server.run, daemon=True)
    listener.start()
    try:
        while listener.is_alive():
            if request.is_file() and request.read_text(encoding="ascii") == token:
                break
            time.sleep(0.3)
    finally:
        server.close()
        server.task_dispatcher.shutdown()
        state.unlink(missing_ok=True)
        request.unlink(missing_ok=True)


if __name__ == "__main__":
    os.umask(0o077)
    with exclusive(Path(sys.argv[1] + ".lock")):
        serve(Path.cwd(), sys.argv[1], sys.argv[2], json.loads(sys.argv[3]))
