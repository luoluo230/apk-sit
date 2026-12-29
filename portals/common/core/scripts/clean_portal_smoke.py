"""Start the four local WSGI entries twice with isolated storage and check restart reads."""
import importlib
import json
import logging
import multiprocessing
import os
from pathlib import Path
import secrets
import sys
import tempfile

import requests

CORE = Path(__file__).resolve().parents[1]
PORTALS = (("admin_wsgi", "/login"), ("app_baas", "/login"), ("player_wsgi", "/"), ("forum_wsgi", "/forum"))


def worker(pipe, entry, root, secret, first):
    sys.path.insert(0, str(CORE))
    os.chdir(root)
    os.environ.update(DATABASE_URL="sqlite://", USE_SQLITE="true", APK_SECRET=secret,
                      APP_PORTAL_MODE="admin" if entry == "app_baas" else entry.split("_")[0],
                      BAAS_STANDALONE="1" if entry == "app_baas" else "0",
                      PORTAL_SERVER_FRAMEWORKS="all", APK_DEBUG="false", RELEASE_FEISHU_NOTIFY="0",
                      ENABLE_DOWNLOAD_FILE_SERVICE="false", ENABLE_BACKGROUND_SCHEDULER="false",
                      COMMERCIAL_RESOURCE_SERVER_URL="http://127.0.0.1:1")
    from werkzeug.serving import make_server
    import config

    config.DATA_DIR = root
    config.Config.APK_DIR = str(Path(root) / "apk")
    config.Config.JENKINS_INSTANCES_DIR = str(Path(root) / "jenkins")
    config.load_dotenv = lambda *args, **kwargs: None
    from models import db
    assert db.__name__.endswith("db_sqlite") and Path(db.DB_PATH).resolve().is_relative_to(root)
    app = importlib.import_module(entry).app
    from repositories.registry.project_repo import get_project_repository
    repo = get_project_repository()
    if first:
        repo.save("restart-smoke", {"name": entry})
    assert repo.get("restart-smoke")["name"] == entry
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with make_server("127.0.0.1", 0, app) as server:
        server.timeout = .25
        pipe.send(server.server_port)
        while not pipe.poll():
            server.handle_request()
    db.reset_db_connection(close_all=True)


def probe(entry, path, root, secret, first):
    parent, child = multiprocessing.Pipe()
    proc = multiprocessing.Process(target=worker, args=(child, entry, root, secret, first))
    proc.start()
    child.close()
    try:
        assert parent.poll(60), entry
        base = "http://127.0.0.1:" + str(parent.recv())
        with requests.Session() as client:
            client.trust_env = False
            for url in ("/health", path):
                response = client.get(base + url, timeout=20, allow_redirects=False)
                print(json.dumps(dict(entry=entry, restart=not first, url=url, status=response.status_code)), flush=True)
                assert response.status_code == 200, (entry, url, response.status_code)
                if url == "/health":
                    assert isinstance(response.json(), dict)
    finally:
        if proc.is_alive():
            parent.send("stop")
        proc.join(5)
        if proc.is_alive():
            proc.terminate()
            proc.join()
        parent.close()
    assert proc.exitcode == 0


if __name__ == "__main__":
    for module, route in PORTALS:
        with tempfile.TemporaryDirectory(prefix="portal-restart-") as directory:
            key = secrets.token_hex(32)
            for initial in (True, False):
                probe(module, route, directory, key, initial)
