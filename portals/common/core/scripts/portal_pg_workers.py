"""Two independent HTTP workers against disposable SQLite or loopback PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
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

    sqlite = "--sqlite" in sys.argv
    assert db.__name__ == ("models.db_sqlite" if sqlite else "models.db_postgres") and db_module() is db
    if sqlite:
        assert Path(db.DB_PATH).parent.resolve() == Path(root).resolve()
    db.init_db()
    from app_new import app
    from repositories.admin.users_repo import upsert_user
    from repositories.admin.projects_repo import upsert_project
    from repositories import release_orders

    upsert_user(project, {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
    if seed:
        editors = [project + "-a", project + "-b"]
        for user in editors:
            upsert_user(user, {"role": "user", "allowed_modules": ["projects", "notifications"],
                               "password": hashlib.sha256(secrets.token_bytes(24)).hexdigest()})
        upsert_project(project, {"name": "双进程测试", "created_by": project,
                                 "server_mode": "topology", "editors": editors})
        if "--topology" in sys.argv:
            from server_frameworks.topology_plane import open_topology
            from services.ops import topology_registry as registry
            for suffix in ("a", "b"):
                tid = project + "-" + suffix
                open_topology(project, "development", tid, "并发拓扑" + suffix, project)
                registry._save_topology_scoped(project, "development", tid,
                                               registry._core_minimal_topology_content(project, "development"))
        release_orders.insert(order_id=order, project_id=project, env_key="development", channel_id="1001",
                              platform="android", version={"id": "v1"}, scope={"scope_id": "scope-" + project},
                              binding={}, status="draft", reason="CI", record_payload={}, actor=project,
                              now="2026-12-29T12:00:00")
    with make_server("127.0.0.1", 0, app) as server:
        server.timeout = 0.2
        pipe.send(server.server_port)
        while True:
            if pipe.poll():
                message = pipe.recv()
                if message == "stop":
                    break
                from data._store import APPROVAL_RECORDS_FILE, NOTIFICATIONS_FILE
                from repositories.admin.shared_documents import read
                records = read(APPROVAL_RECORDS_FILE, dict).get(message, [])
                updates = [n["title"] for n in read(NOTIFICATIONS_FILE)
                           if n.get("related_id") == message and n.get("user") == project]
                pipe.send(([r["action"] for r in records], updates))
            server.handle_request()
    db.reset_db_connection(close_all=True)


def check_approvals(sessions, workers, project):
    sites = [(client, url.split("/api/projects/")[0]) for client, url in sessions]
    writer, base = sites[0]
    target = "approval-" + project
    response = writer.post(base + "/admin/approval/create", timeout=15, json={
        "submission_id": secrets.token_hex(16), "type": "version_publish", "project_id": project, "target_id": target})
    assert response.status_code == 200, response.status_code
    aid = response.json()["id"]
    reader, other = sites[1]
    assert target in reader.get(other + "/admin/approval", timeout=15).text
    barrier = Barrier(2)

    def submit(index):
        client, url = sites[index]
        action = ("approve", "reject")[index]
        barrier.wait(timeout=10)
        reply = client.post(url + f"/admin/approval/{aid}/{action}", json={}, timeout=25)
        return reply.status_code, action

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(submit, (0, 1)))
    assert [code for code, _ in results] == [200, 409], results
    winner = results[0][1]
    label = "通过" if winner == "approve" else "驳回"
    for (client, url), (_, pipe) in zip(sites, workers):
        pipe.send(aid)
        assert pipe.poll(10)
        assert pipe.recv() == ([winner], ["审批已提交", "审批已" + label])
        page = client.get(url + "/admin/approval", timeout=15)
        expected_status = "已通过" if winner == "approve" else "已拒绝"
        matching = [row for row in re.findall(r"<tr>.*?</tr>", page.text, re.S) if target in row]
        assert page.text.count(target) == 1 and len(matching) == 1 and expected_status in matching[0], (winner, matching)
        detail = client.get(url + "/admin/approval", params={"approval_id": aid}, timeout=15)
        assert detail.ok and expected_status in detail.text.split('id="approvalDetail"', 1)[1].split("</section>", 1)[0]
        export = client.get(url + "/admin/audit-log/export", params={"keyword": aid}, timeout=15)
        assert export.content.count(aid.encode()) == 1 and ("approval_" + winner).encode() in export.content
    print("Approval race PASS", results, "one record, one decision notice and one audit visible to both workers")


def check_handoff(sessions, project):
    sites = [(client, url.split("/api/projects/")[0]) for client, url in sessions]
    writer, base = sites[0]
    path = f"/admin/projects/{project}/tasks"
    result = writer.post(base + path + "/create", timeout=15,
                         json={"title": "并发流转", "assign_to_user": project})
    assert result.status_code == 200, result.status_code
    tid = result.json()["task_id"]
    tasks = writer.get(base + path + "/list", timeout=15).json()["tasks"]
    revision = next(task["revision"] for task in tasks if task["id"] == tid)
    barrier = Barrier(2)

    def handoff(index):
        client, url = sites[index]
        user = project + ("-a", "-b")[index]
        barrier.wait(timeout=10)
        response = client.post(url + path + "/" + tid + "/handoff", timeout=20,
                               json={"passed_to_user": user, "expected_revision": revision})
        return response.status_code, user

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(handoff, (0, 1)))
    assert [status for status, _ in results] == [200, 403], results
    owner = results[0][1]
    for client, url in sites:
        tasks = client.get(url + path + "/list", timeout=15).json()["tasks"]
        row, = [task for task in tasks if task["id"] == tid]
        assert row["current_assignee"] == owner and len(row["flow_log"]) == 2
        export = client.get(url + "/admin/audit-log/export", params={"keyword": tid}, timeout=15)
        assert export.content.count(b"task_handoff") == 1 and owner.encode() in export.content
    print("Task handoff race PASS", results, "one transfer, one audit and identical assignee in both workers")


def check_settings(sessions):
    sites = [(client, url.split("/api/projects/")[0]) for client, url in sessions]
    barrier = Barrier(2)
    changes = [("LOGIN_ATTEMPTS_LIMIT", "7"), ("LOGIN_LOCKOUT_MINUTES", "13")]

    def update(index):
        client, url = sites[index]
        barrier.wait(timeout=10)
        return client.post(url + "/admin/settings/save", json=dict([changes[index]]), timeout=15).status_code

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(update, (0, 1))) == [200, 200]
    for client, url in sites:
        result = client.get(url + "/admin/settings", timeout=15)
        assert result.ok and all(f'name="{key}" required value="{value}"' in result.text for key, value in changes)
        backend = "SQLite" if "--sqlite" in sys.argv else "PostgreSQL"
        assert f"主库　{backend}（部署时指定）" in result.text
        if backend == "SQLite":
            rejected = client.post(url + "/admin/settings/save", timeout=15,
                                   json={"USE_SQLITE": False, "LOGIN_ATTEMPTS_LIMIT": 99})
            assert rejected.status_code == 409
            after = client.get(url + "/admin/settings", timeout=15)
            assert 'name="LOGIN_ATTEMPTS_LIMIT" required value="7"' in after.text
    print("Two workers saved separate settings, both see both values PASS", backend)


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
    if "--topology" in sys.argv:
        from topology_concurrency_cases import check_workers
        check_workers(sessions, project)
        for session, _ in sessions:
            session.close()
        return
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
    check_settings(sessions)
    check_approvals(sessions, workers, project)
    check_handoff(sessions, project)
    for session, _ in sessions:
        session.close()
    print("Portal workers PASS: draft, cancel, cross-process read, duplicate rejection")


def main():
    url = urlsplit(os.environ.get("DATABASE_URL", ""))
    if "--sqlite" in sys.argv:
        os.environ.update(DATABASE_URL="sqlite://", USE_SQLITE="true", P7_TEST_POSTGRES="0")
    elif (os.getenv("P7_TEST_POSTGRES") != "1" or url.scheme != "postgresql" or url.hostname != "127.0.0.1"
            or url.path not in {"/restored_db", "/apk_site"} or not url.port):
        raise RuntimeError("Use the PostgreSQL rehearsal or compose test runner")
    project, password = "pg" + secrets.token_hex(6), secrets.token_urlsafe()
    order = "ro-" + project
    context = multiprocessing.get_context("spawn")
    workers = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        try:
            for i in range(2):
                directory = root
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
