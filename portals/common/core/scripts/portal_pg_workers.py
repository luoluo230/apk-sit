"""Two independently initialized HTTP workers against a disposable loopback PostgreSQL database."""
import hashlib
import logging
import multiprocessing
import os
import re
from pathlib import Path
import secrets
import sys
import tempfile
from urllib.parse import urlsplit

import requests

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))


def serve(pipe, root, password, seed, project, order):
    from werkzeug.serving import make_server

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    os.environ.update(APP_PORTAL_MODE="admin", ENABLE_BACKGROUND_SCHEDULER="false",
                      ENABLE_DOWNLOAD_FILE_SERVICE="false", APK_DEBUG="false",
                      COMMERCIAL_RESOURCE_SERVER_URL="http://127.0.0.1:1", RELEASE_FEISHU_NOTIFY="0",
                      BAAS_STANDALONE="0", PORTAL_SERVER_FRAMEWORKS="all")
    import config

    config.DATA_DIR = root
    config.Config.APK_DIR = str(Path(root) / "apk")
    config.Config.JENKINS_INSTANCES_DIR = str(Path(root) / "jenkins")
    config.load_dotenv = lambda *args, **kwargs: None
    from models import db
    from repositories.registry._db import db_module

    assert db.__name__ == "models.db_postgres" and db_module() is db
    db.init_db()
    from app_new import app
    from repositories.admin.users_repo import upsert_user
    from repositories.admin.projects_repo import upsert_project
    from repositories import release_orders

    upsert_user(project, {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
    if seed:
        upsert_project(project, {"name": "双进程测试", "created_by": project, "server_mode": "topology"})
        release_orders.insert(order_id=order, project_id=project, env_key="development", channel_id="1001",
                              platform="android", version={"id": "v1"}, scope={"scope_id": "scope-" + project},
                              binding={}, status="draft", reason="CI", record_payload={}, actor=project,
                              now="2026-12-29T12:00:00")
    with make_server("127.0.0.1", 0, app) as server:
        server.timeout = 0.2
        pipe.send(server.server_port)
        while not pipe.poll():
            server.handle_request()
    db.reset_db_connection(close_all=True)


def check(workers, project, password, order):
    sessions = []
    for process, pipe in workers:
        assert pipe.poll(45), "Worker failed to start"
        base = "http://127.0.0.1:" + str(pipe.recv())
        client = requests.Session()
        client.trust_env = False
        assert client.get(base + "/health", timeout=10).ok
        form = client.get(base + "/login", timeout=10)
        token = re.search(r'name="csrf_token"\s+value="([^"]+)"', form.text).group(1)
        login = client.post(base + "/login", data={"username": project, "password": password, "csrf_token": token},
                            allow_redirects=False, timeout=10)
        assert login.status_code in (302, 303), login.status_code
        home = client.get(base + "/admin", timeout=15)
        client.headers["X-CSRFToken"] = re.search(r'name="csrf-token" content="([^"]+)"', home.text).group(1)
        sessions.append((client, base + "/api/projects/" + project + "/release-orders/" + order))
        print("Portal HTTP worker ready", process.pid, flush=True)
    reader, url = sessions[1]
    assert reader.get(url, timeout=20).json()["data"]["status"] == "draft"
    writer, source = sessions[0]
    result = writer.post(source + "/cancel", json={}, timeout=20)
    assert result.status_code == 200, result.text[:120]
    row = reader.get(url, timeout=20).json()["data"]
    assert row["status"] == "cancelled"
    assert sum(e["event_type"] == "cancelled" for e in row["events"]) == 1
    assert reader.post(url + "/cancel", json={}, timeout=20).status_code == 400
    assert writer.get(source, timeout=20).json()["data"]["status"] == "cancelled"
    for session, _ in sessions:
        session.close()
    print("PostgreSQL portal workers PASS: draft, cancel, cross-process read, duplicate rejection")


def main():
    url = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (os.getenv("P7_TEST_POSTGRES") != "1" or url.scheme != "postgresql" or url.hostname != "127.0.0.1"
            or url.path not in {"/restored_db", "/apk_site"} or not url.port):
        raise RuntimeError("Use the PostgreSQL rehearsal or compose test runner")
    project, password = "pg" + secrets.token_hex(6), secrets.token_urlsafe()
    order = "ro-" + project
    context = multiprocessing.get_context("spawn")
    workers = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        try:
            for i in range(2):
                directory = tempfile.mkdtemp(dir=root)
                parent, child = context.Pipe()
                process = context.Process(target=serve, args=(child, directory, password, i == 0, project, order))
                process.start()
                child.close()
                workers.append((process, parent))
                assert parent.poll(45) and process.is_alive(), "Portal failed to initialize"
            check(workers, project, password, order)
        finally:
            for process, pipe in workers:
                if process.is_alive():
                    try:
                        pipe.send("stop")
                    except (BrokenPipeError, OSError):
                        pass
                process.join(5)
                pipe.close()
                if process.is_alive():
                    process.terminate()
                    process.join(5)


if __name__ == "__main__":
    main()
