# -*- coding: utf-8 -*-
"""P7-01B: exercise registered Flask routes with real project ACLs and isolated SQLite."""

import pytest


@pytest.fixture(scope="module")
def portal(tmp_path_factory):
    import config

    root = tmp_path_factory.mktemp("p7_scope")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(config, "DATA_DIR", str(root))
        patch.setattr(config, "load_dotenv", lambda *a, **k: None)
        patch.setenv("DATABASE_URL", "sqlite://")
        patch.setenv("APP_PORTAL_MODE", "admin")
        patch.setenv("PORTAL_SERVER_FRAMEWORKS", "all")
        patch.setenv("BAAS_STANDALONE", "0")
        patch.delenv("GAME_OPS_SERVICE_ID", raising=False)
        from models import db
        from repositories.registry import _db

        assert db.__name__ == "models.db_sqlite"
        patch.setattr(db, "DB_PATH", str(root / "scope.db"))
        patch.setattr(db, "DATA_DIR", str(root))
        patch.setattr(_db, "_db_mod", db)
        db.reset_db_connection(close_all=True)
        db.init_db()
        from app_new import app
        from data.repositories.user_repository import get_user_repository
        from repositories.admin.projects_repo import upsert_project
        from services.baas.service_crud import create_service

        patch.setitem(app.config, "WTF_CSRF_ENABLED", False)
        patch.setitem(app.config, "TESTING", True)
        users = get_user_repository().data
        for name, modules in {
            "manager": [], "editor": ["projects"], "reader": ["projects"], "ops": ["gm_ops"],
            "outside": ["projects", "gm_ops"], "other": ["docs"],
        }.items():
            patch.setitem(users, name, {"role": "admin" if name == "manager" else "user", "allowed_modules": modules})
        for pid in ("topo", "baas", "private", "empty"):
            upsert_project(pid, {
                "name": pid, "server_mode": "topology" if pid == "topo" else "casual_baas",
                "created_by": "manager", "editors": [] if pid == "private" else ["editor", "ops"],
                "viewers": ["reader", "other"], "baas_service_id": "svc_dev" if pid == "baas" else "",
                "release_environments": [{"env_key": "testing", "enabled": False}],
            })
        for sid, pid, env in (
            ("svc_dev", "baas", "development"), ("svc_prod", "baas", "production"),
            ("svc_off", "baas", "testing"), ("svc_else", "private", "production"),
        ):
            create_service({"service_id": sid, "name": sid, "project_id": pid, "env_key": env})
        yield app
        db.reset_db_connection(close_all=True)


@pytest.fixture
def login(portal):
    def client_for(username):
        client = portal.test_client()
        with client.session_transaction() as sess:
            sess["user"] = username
        return client

    return client_for


@pytest.mark.parametrize("pid", ["baas", "topo"])
@pytest.mark.parametrize("env", ["development", "production"])
@pytest.mark.parametrize("role", ["manager", "editor", "reader", "ops"])
def test_landing_and_project_navigation(login, pid, env, role):
    client = login(role)
    base = f"/admin/projects/{pid}"
    landing = "server-management" if role == "ops" else "versions"
    response = client.get(f"{base}?env_key={env}")
    assert response.status_code == 302
    assert response.location == f"{base}/{landing}?env_key={env}"
    page = client.get(response.location)
    assert page.status_code == 200 and f'data-env-key="{env}"' in page.text
    hub = client.get(f"{base}/server-management?env_key={env}")
    has_ops = role in ("manager", "ops")
    assert hub.status_code == (200 if has_ops else 403)
    if has_ops:
        assert f'data-filter-env="{env}"' in hub.text
        assert (f"{base}/versions?" in hub.text) == (role == "manager")
        assert (f"{base}/agents?" in hub.text) == (pid == "topo")
        assert (f"{base}/baas-gm?" in hub.text) == (pid == "baas" and role == "manager")
    if role == "ops":
        for path in ("versions", "casual-services", "baas-gm", "overview"):
            assert client.get(f"{base}/{path}?env_key={env}").status_code == 403


@pytest.mark.parametrize("page", ["casual-services", "baas-gm"])
def test_console_environment_and_mode_guards(login, page):
    client = login("reader")
    url = f"/admin/projects/baas/{page}"
    for suffix, env, sid in (
        ("?env_key=dev", "development", "svc_dev"), ("?env_key=prod", "production", "svc_prod"),
        ("/svc_prod", "production", "svc_prod"), ("?service_id=svc_dev", "development", "svc_dev"),
    ):
        response = client.get(url + suffix)
        assert response.status_code == 200
        assert f'data-service-id="{sid}"' in response.text and f'data-env-key="{env}"' in response.text
        assert 'data-can-edit="false"' in response.text and "/baas/server-management?" not in response.text
    for suffix in ("/svc_dev?env_key=prod", "?service_id=svc_prod&env_key=dev",
                   "/svc_prod?service_id=svc_dev", "?env_key=unknown", "/svc_off", "?env_key=dev&env_key=prod"):
        assert client.get(url + suffix).status_code == 400
    for suffix in ("/svc_else", "/absent", "?env_key=staging"):
        assert client.get(url + suffix).status_code == 404
    blocked = client.get(f"/admin/projects/topo/{page}?env_key=prod")
    assert blocked.status_code == 302 and "/topo/overview?env_key=production" in blocked.location
    assert client.get(f"/admin/projects/empty/{page}").status_code == 404
    from services.baas.service_crud import list_services

    assert not list_services("empty")


def test_deep_links_recheck_permissions_and_scope(login):
    for path in ("", "/versions", "/server-management", "/agents", "/baas-gm"):
        assert login("outside").get("/admin/projects/baas" + path).status_code == 403
        assert login("manager").get(f"/admin/projects/baas{path}?env_key=testing").status_code == 400
    assert login("other").get("/admin/projects/baas").status_code == 403
    blocked = login("ops").get("/admin/projects/baas/actions?env_key=production")
    assert blocked.status_code == 302 and "/baas/server-management?env_key=production" in blocked.location
    assert login("ops").get("/api/projects/baas/baas/services/svc_dev/gm/dashboard").status_code == 403
    assert login("outside").get("/api/projects/baas/baas/services").status_code == 403


def _stored_state():
    from models.db import get_cursor

    with get_cursor() as cur:
        tables = cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'baas_%'").fetchall()
        assert tables
        return {name: [tuple(r) for r in cur.execute(f'SELECT * FROM "{name}"')] for name, in tables}


def test_refused_writes_have_no_side_effects(login):
    before = _stored_state()
    base = "/api/projects/baas/baas/services"
    data = {"player_id": "p1", "delta": 17, "description": "不应写入"}
    for role in ("reader", "ops", "outside"):
        client = login(role)
        assert client.post(base + "/svc_dev/gm/wallet", json=data).status_code == 403
        assert client.patch(base + "/svc_dev", json=data).status_code == 403
    client = login("editor")
    for method, path in (
        ("PATCH", ""), ("POST", "/announcements"), ("POST", "/rotate-secret"), ("POST", "/mail"),
        ("POST", "/realms"), ("POST", "/gm/wallet"), ("POST", "/gm/mail/broadcast"),
        ("POST", "/gm/grant-items"), ("POST", "/gm/afk/set-stamina"), ("PUT", "/gm/remote-config"),
        ("DELETE", "/gm/bans"), ("POST", "/gm/rooms/1/close"), ("POST", "/qualify/contract"),
    ):
        for sid, status in (("svc_else", 404), ("svc_off", 400), ("svc_prod", 400)):
            response = client.open(f"{base}/{sid}{path}?env_key=dev", method=method, json=data)
            assert response.status_code == status and not response.json["ok"], path
    assert client.post(base + "/svc_else/gm/wallet", json=data).status_code == 404
    assert client.post(base + "/svc_prod/gm/gameserver/stop", json={}).status_code == 409
    assert client.post(base + "?env_key=staging", json={"env_key": "prod"}).status_code == 400
    assert client.post("/api/projects/topo/baas/services", json={}).status_code == 404
    for conflict in ({"project_id": "private"}, {"service_id": "svc_dev"}, {"env_key": "dev"}):
        assert client.patch(base + "/svc_prod", json={**data, **conflict}).status_code == 400
        assert client.delete("/api/server-management/baas-services/svc_prod", json=conflict).status_code == 400
    assert _stored_state() == before


def test_explicit_id_legacy_and_scoped_writes(login):
    from services.baas.service_crud import get_service
    from services.baas.gm_service import inspect_cloudsave

    client = login("editor")
    base = "/api/projects/baas/baas/services/svc_prod"
    assert client.patch(base, json={"description": "生产服务"}).status_code == 200
    assert get_service("svc_prod")["description"] == "生产服务" and not get_service("svc_dev")["description"]
    for query in ("", "?env_key=prod"):
        result = client.put(base + "/gm/cloudsave/p1/state" + query, json={"value": {"level": 7}})
        assert result.status_code == 200
    assert inspect_cloudsave("svc_prod", "p1", "state")["value"] == {"level": 7}
    assert inspect_cloudsave("svc_dev", "p1", "state") == {"key": "state", "value": None, "version": 0}


def test_unscoped_hub_and_node_writes(login):
    client = login("editor")
    url = "/api/projects/baas/baas/nodes"
    node = {"node_id": "test-node", "host": "localhost"}
    assert client.post(url, json=node).status_code == 400
    assert client.post(url + "?env_key=prod", json=node).status_code == 200
    before = _stored_state()
    assert client.post(url + "?env_key=dev", json=node).status_code == 400
    assert _stored_state() == before
    source = "http://localhost/admin/projects/baas/server-management?env_key=production"
    selected = client.get(url, headers={"Referer": source})
    assert selected.json["data"]["items"][0]["service_id"] == "svc_prod"
    assert not client.get(url + "?env_key=dev").json["data"]["items"]


@pytest.mark.parametrize("path,field", [("announcements", "announcement_id"), ("gm/activities", "activity_id")])
def test_resource_id_cannot_reassign_another_service(login, path, field):
    client = login("editor")
    base = "/api/projects/baas/baas/services"
    body = {field: "same-id", "title": "原内容"}
    assert client.post(f"{base}/svc_prod/{path}", json=body).status_code == 200
    before = _stored_state()
    assert client.post(f"{base}/svc_dev/{path}", json={**body, "title": "拒绝"}).status_code == 400
    assert _stored_state() == before


@pytest.mark.parametrize("actor", ["reader", "outside"])
@pytest.mark.parametrize("method,path", [
    ("POST", "release-orders"),
    ("PATCH", "release-orders/sample"),
    ("POST", "release-orders/sample/build"),
    ("POST", "versions/sample/quick-build"),
    ("POST", "versions/sample/ensure-release-order"),
    ("POST", "versions/sample/client-acceptance"),
])
def test_delivery_write_requires_project_edit(login, actor, method, path):
    response = login(actor).open(f"/api/projects/topo/{path}", method=method, json={})
    assert response.status_code == 403


def test_delivery_read_and_build_scopes(login):
    url = "/api/projects/topo/release-orders"
    assert login("reader").get(url).status_code == 200
    assert login("outside").get(url).status_code == 403
    assert login("outside").get(url + "/sample?view=build").status_code == 403
    assert login("reader").get(url + "/sample?view=build").status_code == 404
    editor = login("editor")
    assert editor.post(url + "/sample/build", json={}).status_code == 403
    assert editor.post("/api/projects/topo/versions/sample/quick-build", json={}).status_code == 403


def test_acceptance_persistence_and_stale_write(login, tmp_path, monkeypatch):
    from config import Config
    from repositories.admin import versions_repo
    from repositories.registry.version_row_repo import get_version_row_repository

    monkeypatch.setattr(Config, "APK_DIR", str(tmp_path))
    versions_repo.save_versions("topo", [{"id": "vc1", "apk_path": "fixture.apk"}, {"id": "vc2"}])
    client = login("editor")
    url = "/api/projects/topo/versions/vc1/client-acceptance"
    assert client.post(url, json={"status": "passed"}).status_code == 400
    (tmp_path / "fixture.apk").write_bytes(b"isolated test fixture")
    repo = get_version_row_repository()
    before = repo.get("topo::vc1")
    assert client.post(url, json={"status": "failed", "note": "测试"}).status_code == 200
    assert repo.get("topo::vc1")["client_acceptance"]["note"] == "测试"
    assert not repo.update_if_unchanged("topo", before, {"client_acceptance": {}})
    assert client.post(url, json={"status": "passed"}).status_code == 200
    assert repo.get("topo::vc1")["client_acceptance"]["status"] == "passed"
    assert "client_acceptance" not in repo.get("topo::vc2")


def test_version_deep_link_keeps_target_when_environment_is_missing(login):
    from urllib.parse import parse_qs, urlsplit

    response = login("manager").get("/admin/projects/topo/versions?version_id=vc1&channel_id=wechat&platform=android")
    assert response.status_code == 302
    assert parse_qs(urlsplit(response.location).query) == {
        "env_key": ["development"], "version_id": ["vc1"], "channel_id": ["wechat"], "platform": ["android"]
    }


def test_project_icon_upload_roundtrip(login, tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image
    from services.admin import project_misc_service

    monkeypatch.setattr(project_misc_service, "PROJECT_ICONS_DIR", str(tmp_path))
    raw = BytesIO()
    Image.new("RGB", (12, 12), "blue").save(raw, "PNG")
    content = raw.getvalue()

    def upload(role, name, data):
        return login(role).post("/admin/projects/upload-icon", data={"icon": (BytesIO(data), name)})

    assert upload("ops", "a.png", content).status_code == 403
    assert upload("manager", "a.png", b"broken").status_code == 400
    assert upload("manager", "a.jpg", content).status_code == 400
    assert not list(tmp_path.iterdir())
    response = upload("manager", "a.png", content)
    assert response.status_code == 200
    url = response.get_json()["url"]
    assert url.endswith(".png") and url.count(".png") == 1
    with login("manager").get(url) as saved:
        assert saved.status_code == 200
        assert saved.data == content


def test_channel_crud_roundtrip(login):
    client = login("manager")
    base = "/admin/channels"
    payload = {"id": "review_x", "name": "Review", "order": 11}

    def read():
        return {row["id"]: row for row in client.get(base).get_json()["channels"]}

    original = read()
    assert client.post(base + "/create", json={**payload, "order": "0.5"}).status_code == 400
    assert client.post(base + "/create", json=payload).status_code == 200
    assert read()["review_x"]["name"] == "Review"
    assert client.post(base + "/create", json=payload).status_code == 409
    assert client.post(base + "/update", json={**payload, "name": "Updated"}).status_code == 200
    assert read()["review_x"]["name"] == "Updated"
    from repositories.registry.version_row_repo import VersionRowRepository

    versions = VersionRowRepository()
    try:
        for field in ("channel", "channel_id"):
            versions.save("topo::review", "topo", {field: "review_x"})
            assert client.delete(base + "/delete/review_x").status_code == 409
            assert read()["review_x"]["name"] == "Updated"
    finally:
        versions.delete("topo::review")
    assert client.delete(base + "/delete/review_x").status_code == 200
    assert client.delete(base + "/delete/review_x").status_code == 404
    assert read() == original


def test_delivery_context_and_scope_ownership(login):
    from services.release.scope_resolver import resolve_scope

    outsider = login("outside")
    for path in ("context-options", "release-order-form-context", "overview", "activities", "environments",
                 "environments/production", "environments/production/runtime-overview",
                 "environments/production/delivery-scope"):
        assert outsider.get("/api/projects/topo/" + path).status_code == 403, path
    owner = login("manager")
    scope = resolve_scope("private", "development", "1001", platform="android")
    base = "/api/projects/topo/scopes/" + scope["scope_id"]
    assert owner.get(base + "/publishable-bundles").status_code == 404
    for action in ("publish-bundle", "rollback", "unpublish"):
        path = f"{base}/{action}"
        assert login("reader").post(path, json={}).status_code == 403
        response = owner.post(path, json={"bundle_id": "missing"})
        assert response.status_code == 400 and "不属于当前项目" in response.json["error"]


def test_build_identity_survives_version_change_and_job_renumbering(monkeypatch):
    from services import build_history_service as history
    from routes.delivery.build_snapshot import _etag_for_payload

    old = dict(project_id="topo", version_id="old", instance_id="gate", build_number=98, jenkins_job="Old",
               version_name="1.1", version_code="41", env_key="staging", channel_id="test", platform="ios",
               created_at="2026-12-24T03:00:00")
    recent = {**old, "jenkins_job": "New", "build_number": 1, "created_at": "2026-12-25T03:00:00"}
    monkeypatch.setattr(history, "_load_records", lambda: [old, recent])
    monkeypatch.setattr(history, "_version_meta", lambda *_: {"version_name": "2.0", "version_code": "52",
                        "env_key": "production", "channel": "public", "platform": "android"})
    monkeypatch.setattr(history.jm, "get_jenkins_url_for_instance", lambda **kw: None)
    monkeypatch.setattr(history.jm, "get_builds_dir_for_instance", lambda **kw: None)
    from repositories.admin import versions_repo
    monkeypatch.setattr(versions_repo, "has_apk", lambda *_: False)
    rows = history.builds_for_version_enriched("old", project_id="topo")
    assert [row["build_number"] for row in rows] == [1, 98]
    for key in ("env_key", "channel_id", "platform", "version_code", "version_name", "jenkins_job"):
        assert rows[0][key] == recent[key]
    lookup = dict(project_id="topo", version_id="old", platform="ios", channel_id="test")
    assert history.latest_build_for_delivery_line(**lookup, env_key="staging")["jenkins_job"] == "New"
    assert history.latest_build_for_delivery_line(**lookup, env_key="production") == {}
    tag = _etag_for_payload({"polled_at": 1, "build": old})
    assert tag == _etag_for_payload({"polled_at": 2, "build": old})
    assert tag != _etag_for_payload({"polled_at": 2, "build": recent})


def test_project_build_history_scope(login, tmp_path, monkeypatch):
    from services import build_history_service as history

    records = [
        dict(instance_id="gate", project_id=pid, version_id=vid, build_number=bn)
        for pid, vid, bn in (("topo", "same", 11), ("private", "same", 12), ("topo", "legacy", 13))
    ]
    monkeypatch.setattr(history, "_load_records", lambda: records)
    monkeypatch.setattr(history.jm, "get_instance_by_id", lambda iid: {"name": "test"})
    monkeypatch.setattr(history.jm, "get_jenkins_url_for_instance", lambda **kw: None)
    monkeypatch.setattr(history.jm, "get_builds_dir_for_instance", lambda **kw: str(tmp_path))
    for record in records:
        folder = tmp_path / str(record["build_number"])
        folder.mkdir()
        (folder / "build.xml").write_text("<build><result>FAILURE</result></build>")
        (folder / "log").write_text(record["project_id"])
    project = "/api/build/history-by-project?project_id="
    version = "/api/build/history-by-version?version_id="
    detail = "/api/build/11/detail?instance_id=gate"
    from data.repositories.user_repository import get_user_repository

    users = get_user_repository().data
    monkeypatch.setitem(users, "outside", {**users["outside"], "allowed_scopes": ["build.view", "build.trigger"]})
    outside = login("outside")
    for path in (project + "topo", version + "same&project_id=topo", version + "legacy", detail):
        assert outside.get(path).status_code == 403, path
    reader = login("reader")
    assert reader.get(project + "topo").status_code == 200
    assert reader.get(project + "absent").status_code == 404
    assert reader.get(version + "same").status_code == 400
    assert reader.get(version + "legacy").json["latest"]["build_number"] == 13
    selected = reader.get(version + "same&project_id=topo").json["builds"]
    assert [row["build_number"] for row in selected] == [11]
    manager = login("manager")
    # Offline archives are readable by the owner. Live actions must not fall back to defaults.
    assert manager.get("/api/jenkins/status?instance_id=gate").status_code == 404
    assert manager.get("/api/build/11/status?instance_id=gate").status_code == 404
    assert manager.get(detail + "&project_id=private&version_id=same").status_code == 404
    assert manager.get(detail + "&project_id=topo&version_id=other").status_code == 404
    assert manager.get(detail + "&project_id=topo&version_id=same").json["build"]["log"] == "topo"
    assert history.build_detail_enriched("gate", 11, "same", "private") is None
    for path in ("log/11", "11/status"):
        assert outside.get(f"/api/build/{path}?instance_id=gate").status_code == 403
    data = {"instance_id": "gate", "build_number": 11, "project_id": "topo"}
    for path in ("11/stop", "11/finalize-apk", "records/batch-delete"):
        assert outside.post("/api/build/" + path, json={**data, "items": [data]}).status_code == 403
    assert outside.delete("/api/build/11?instance_id=gate").status_code == 403
    assert reader.delete("/api/build/11?instance_id=gate&project_id=topo").status_code == 403
    assert not history.delete_build("gate", 11, "same", "private")[0]
    assert (tmp_path / "11" / "log").read_text() == "topo"


def test_gray_expansion_requires_a_valid_target(login, monkeypatch):
    from routes.delivery import release_orders_api

    calls = []

    def expand(pid, oid, actor, *, target_ratio):
        calls.append((pid, oid, actor, target_ratio))
        return {"release_order_id": oid}

    monkeypatch.setattr(release_orders_api, "expand_gray_rollout", expand)
    client = login("editor")
    url = "/api/projects/topo/release-orders/sample/expand-gray"
    for invalid in (0, -1, 101, 1.2, None, False, "10x", "", [], {}):
        response = client.post(url, json={"target_ratio": invalid})
        assert response.status_code == 400, (invalid, calls)
    assert client.post(url, json={}).status_code == 400
    assert client.post(url, json={"target_ratio": 30, "rollout_percentage": 100}).status_code == 400
    assert login("reader").post(url, json={"target_ratio": 50}).status_code == 403
    assert not calls
    for field, n in (("rollout_percentage", 30), ("target_ratio", 100)):
        assert client.post(url, json={field: n}).status_code == 200
        assert calls[-1] == ("topo", "sample", "editor", n)


def test_batch_boundaries_and_persistence(login, monkeypatch):
    from repositories.admin import versions_repo
    from services.release import order_crud

    root = "/api/projects/topo"
    batches = root + "/release-batches"
    page = "/admin/projects/topo/release"
    console = root + "/release-console?env_key="
    reader, editor, outside = login("reader"), login("editor"), login("outside")
    assert outside.get(page).status_code == 403
    assert outside.get(batches).status_code == 403
    assert outside.get(console + "development").status_code == 403
    assert reader.post(batches, json={}).status_code == 403
    for suffix in ("unknown", "testing", "development&env_key=production"):
        assert editor.get(console + suffix).status_code == 400
        assert editor.get(page + "?env_key=" + suffix).status_code == 400
    assert editor.get(page + "?env=production&env_key=development").status_code == 400
    versions_repo.save_versions("topo", [{
        "id": "topo::qagroup", "channel": "1001", "platform": "android", "env_key": "development",
        "version_name": "3.0", "version_code": "300",
    }])
    line = {"channel_id": "1001", "platform": "android", "version_id": "topo::qagroup"}
    payload = {"env_key": "development", "line_targets": [line], "shared_plan": {"owner": "qa"}}
    before = editor.get(batches).json["data"]
    for bad in (None, line, {**line, "version_id": "other::qagroup"}, {**line, "channel_id": "x"}):
        rejected = editor.post(batches, json={**payload, "line_targets": [line, bad]})
        assert rejected.status_code == 400, rejected.json
        assert editor.get(batches).json["data"] == before
    from services.release import order_projection

    def no_diagnostics(*args, **kwargs):
        raise AssertionError("批次创建和保存时不得在事务内执行远程探测")

    diagnostics = order_projection.summarize_order_diagnostic_issues
    monkeypatch.setattr(order_projection, "summarize_order_diagnostic_issues", no_diagnostics)
    created = editor.post(batches, json=payload)
    assert created.status_code == 201, created.json
    batch = created.json["data"]
    bid = batch["batch_id"]
    target = batches + "/" + bid
    assert len(batch["orders"]) == 1
    current = reader.get(console + "development")
    assert current.status_code == 200, current.json
    assert current.json["data"]["active_batch"]["batch_id"] == bid
    prod = reader.get(console + "production").json["data"]
    assert not prod["active_batch"] and not prod["recent_batches"]
    assert editor.get(console + "production&batch_id=" + bid).status_code == 400
    assert editor.get(page + "?env_key=production&batch_id=" + bid).status_code == 400
    assert editor.get(page + "?batch_id=" + bid).status_code == 200
    for action in ("build", "precheck", "publish", "verify", "cancel", "rollback"):
        assert reader.post(target + "/" + action, json={}).status_code == 403
    assert editor.post(target + "/build", json={}).status_code == 403
    assert editor.post(target + "/publish", json={"confirm_production": "false"}).status_code == 400
    assert editor.post(target + "/cancel", json={"env_key": "production"}).status_code == 400
    patch = {"shared_plan": {"owner": "ops"}, "updated_at": batch["updated_at"]}
    with monkeypatch.context() as local:
        def reject(*args, **kwargs):
            raise ValueError("模拟子单保存失败")

        local.setattr(order_crud, "update_release_order", reject)
        assert editor.patch(target, json=patch).status_code == 400
    assert editor.get(target).json["data"]["shared_plan"]["owner"] == "qa"
    assert editor.patch(target, json=patch).status_code == 200
    assert editor.patch(target, json=patch).status_code == 400
    saved = editor.get(target).json["data"]
    assert saved["shared_plan"]["owner"] == saved["orders"][0]["payload"]["owner"] == "ops"
    assert [e["event_type"] for e in saved["events"]] == ["plan_updated", "created"]

    assert editor.post(root + "/release-orders", json={**line, "env_key": "development", "batch_id": bid}).status_code == 400
    assert len(editor.get(target).json["data"]["orders"]) == 1
    assert editor.get(batches + "?env=production").json["data"] == []
    assert editor.get(console + "development&env=production").status_code == 400
    assert editor.post(target + "/cancel", json={"updated_at": batch["updated_at"]}).status_code == 400
    assert editor.patch(target + "?env=production", json={"env_key": "development"}).status_code == 400
    for invalid in (["test"], {"announcement": "abc"}, {"shared_plan": ["bad"]}):
        assert editor.patch(target, json=invalid).status_code == 400
        assert editor.post(batches, json=invalid).status_code == 400
    monkeypatch.setattr(order_projection, "summarize_order_diagnostic_issues", diagnostics)
    with monkeypatch.context() as local:
        from services.release import release_order_service

        local.setattr(release_order_service, "cancel_release_order", reject)
        result = editor.post(target + "/cancel", json={}).json["data"]
        assert not result["results"][0]["ok"] and result["status"] == "draft"
        assert editor.get(target).json["data"]["status"] == "draft"
    result = editor.post(target + "/cancel", json={}).json["data"]
    assert result["results"][0]["ok"] and result["status"] == "cancelled"
    assert editor.get(target + "/next-action").json["data"]["primary"]["disabled"]


def test_gm_targeted_mail_wallet_and_audit_are_service_scoped(login):
    from services.baas.auth_service import guest_login
    from services.baas.gm_service import get_player_detail, list_gm_audit

    client = login("editor")
    base = "/api/projects/baas/baas/services/svc_dev/gm"
    pid = guest_login("svc_dev", display_name="收件人")["player_id"]
    foreign = guest_login("svc_prod", display_name="其他服务")["player_id"]
    initial = get_player_detail("svc_dev", pid)
    other = list_gm_audit("svc_prod")
    wallet = dict(player_id=pid, reason="svc_prod", delta=7)
    for override in ({"player_id": foreign}, {"reason": ""}, {"delta": False}, {"delta": 1.5}):
        assert 400 <= client.post(base + "/wallet", json={**wallet, **override}).status_code < 500
    for selected in ([], [pid, foreign], None, [" "]):
        body = dict(title="定向", player_ids=selected)
        assert 400 <= client.post(base + "/mail/broadcast", json=body).status_code < 500
    assert client.post(base + "/mail/broadcast", json=dict(title="指定", player_id=pid)).status_code == 400
    assert initial == get_player_detail("svc_dev", pid)
    sent = client.post(base + "/mail/broadcast", json=dict(title="指定", player_ids=[pid, pid]))
    assert sent.get_json()["data"]["sent_count"] == 1
    balance = client.post(base + "/wallet", json=wallet).get_json()["data"]["balance"]
    detail = client.get(base + "/players/" + pid).get_json()["data"]
    assert detail["unread_mail_count"] == initial["unread_mail_count"] + 1
    assert any(w["currency_id"] == "gold" and w["balance"] == balance for w in detail["wallets"])
    assert list_gm_audit("svc_prod") == other


@pytest.mark.parametrize("role", ["outside", "ops"])
def test_project_delivery_pages_reject_before_redirect(login, role):
    client = login(role)
    for path in ("settings?tab=members", "overview?tab=channels", "audit-log", "activities", "settings", "test-devices", "tasks",
                 "docs", "overview", "download-center", "release-hub",
                 "environments/production/runtime", "environments/production"):
        join = "&" if "?" in path else "?"
        response = client.get(f"/admin/projects/topo/{path}{join}env_key=production")
        assert response.status_code == 403 and not response.location, path


def test_project_delivery_links_require_consistent_environment(login):
    client = login("reader")
    base = "/admin/projects/topo/"
    for suffix in ("settings?tab=members&env_key=testing", "overview?tab=channels&env_key=production&env_key=development",
                   "settings?project_id=baas", "environments/production/runtime?env_key=development"):
        assert client.get(base + suffix).status_code == 400, suffix
    assert client.get(base + "audit-log").status_code == 403
    for path in ("settings?tab=members&env_key=production", "overview?tab=channels&env_key=production",
                 "environments/production/runtime?channel_id=a%26b&platform=android"):
        response = client.get(base + path)
        assert response.status_code == 200 and not response.location, path


def test_removed_portal_routes_are_absent(portal, login):
    import json
    from pathlib import Path
    from werkzeug.exceptions import NotFound

    client = login("manager")
    assert client.get("/admin/users").status_code == 200
    assert client.get("/api/admin/infra-nodes").status_code == 200
    assert client.get("/api/projects/topo/topology-bindings?env_key=production").status_code == 200
    paths = json.loads((Path(portal.static_folder) / "openapi.json").read_text(encoding="utf8"))["paths"]
    assert "/api/admin/infra-nodes" in paths
    project = "/admin/projects/{project_id}/"
    channel = "environments/{env_key}/channels/{channel_id}/"
    pages = ["/admin/build", "/admin/build-nodes", "/admin/build/commercial-release",
             "/admin/members", "/admin/unity-versions", "/admin/versions"]
    pages += [project + suffix for suffix in (
        "members", "channels", "build", "builds", "overview/runtime", "topology-bindings",
        "versions/{version_id}/workflow", "channels/{channel_id}/stages/{stage_id}/build",
        channel + "release", "release-orders/new",
    )]
    apis = {
        "GET": ["/api/admin/build-nodes", "/api/admin/build-nodes/summary", "/api/ops-platform/summary",
                "/api/build/last-successful-params", "/api/build/recent", "/admin/versions/changelog/{filename}",
                "/api/projects/{project_id}/" + channel + "release-journey"],
        "DELETE": ["/api/admin/build-nodes/{node_id}"],
        "POST": ["/admin/build/trigger", "/admin/build/commercial-release/activate",
                 "/admin/build/commercial-release/plan-preview", "/admin/build/commercial-release/trigger",
                 "/api/admin/build/commercial-release/trigger", "/admin/versions/changelog/{filename}",
                 "/admin/versions/delete/{filename}", "/api/build/record/delete",
                 "/api/gm-ops/release/precheck", "/api/gm-ops/release/publish",
                 "/api/gm-ops/release/rollback", "/api/gm-ops/release/versions"],
    }
    samples = dict(project_id="topo", env_key="production", channel_id="1001", stage_id="dev",
                   version_id="v1", filename="sample.apk", node_id="missing")
    router = portal.url_map.bind("localhost")
    for method, retired in [("GET", pages), *apis.items()]:
        for pattern in retired:
            assert pattern not in paths
            path = pattern.format(**samples)
            if pattern.endswith("/release-orders/new"):
                # The generic detail route looks up the order and rejects unknown IDs.
                assert router.match(path)[1]["order_id"] == "new"
            else:
                with pytest.raises(NotFound):
                    router.match(path, method=method)
            response = client.open(path, method=method, follow_redirects=False)
            assert response.status_code == 404 and response.location is None, (method, path)
    build = (project + channel + "build").format(**samples)
    assert client.get(build).status_code == 404
    assert client.get(build + "?detail=1").status_code == 200
    assert login("outside").get(build + "?detail=1").status_code == 403


@pytest.mark.parametrize("role", ["manager", "editor", "reader"])
def test_member_lookup_only_returns_role_fields(login, role):
    client = login(role)
    path = "/admin/projects/get/topo"
    member = client.get(path + "?view=members").get_json()
    assert member["project"] == member["data"]["project"]
    assert set(member["project"]) == {"id", "name", "created_by", "editors", "viewers", "can_edit"}
    assert member["project"]["can_edit"] == (role != "reader")
    detail = client.get(path).get_json()
    for obj in (detail["project"], detail["data"]["project"]):
        for key in ("game_key", "git_ssh_key_path", "build_config"):
            assert (key in obj) == (role != "reader")


@pytest.mark.parametrize("action", ["maintenance", "stop"])
def test_gateway_actions_require_scope_and_confirmed_business_result(login, monkeypatch, action):
    from services.baas import gameserver_bridge_service as bridge

    url = "/api/projects/baas/baas/services/svc_dev/gm/gameserver/" + action + "?env_key=development"
    body = {"message": "仅测试"}
    client = login("editor")
    monkeypatch.setenv("GAME_OPS_SERVICE_ID", "svc_dev")
    monkeypatch.setenv("GAME_OPS_GATEWAY_ID", "gateway-qa")
    calls = []
    result = {"success": True, "data": {"ResultCode": "OPS_INVALID_TARGET"}}

    def ops(path, **kwargs):
        calls.append((path, kwargs["body"]))
        return result

    monkeypatch.setattr(bridge, "_ops_request", ops)
    for role in ("outside", "reader", "ops"):
        assert login(role).post(url, json=body).status_code == 403
    for invalid in ({"message": []}, ["test"], {"message": " "}, {"message": "字" * 501}):
        assert client.post(url, json=invalid).status_code == 400
    for target in ("", "*", "all", "gate,other"):
        monkeypatch.setenv("GAME_OPS_GATEWAY_ID", target)
        assert client.post(url, json=body).status_code == 409
    assert not calls
    monkeypatch.setenv("GAME_OPS_GATEWAY_ID", "gateway-qa")
    assert client.post(url, json=body).status_code == 502
    assert len(calls) == 1 and calls[0][0] == "/ops/action"
    assert calls[0][1]["Target"] == "gateway-qa"
    assert calls[0][1]["ActionType"] == ("gateway_stop" if action == "stop" else "maintenance_broadcast")
    result["data"] = {"ResultCode": "OPS_OK", "Data": {"Target": "wrong", "state": "Offline", "Failed": 0, "Sent": 1}}
    assert client.post(url, json=body).status_code == 502
    result["data"]["Data"]["Target"] = "gateway-qa"
    assert client.post(url, json=body).status_code == 200


def test_uninitialized_settings_use_defaults_but_invalid_settings_are_rejected(portal, monkeypatch):
    from repositories.admin import shared_documents
    from models import db

    key = "isolated-missing-settings"
    monkeypatch.setattr(shared_documents, "_json_document_key", lambda path: key)
    assert shared_documents.read("test", dict, empty_if_absent=True) == {}
    assert not db.has_json_document(key)
    with pytest.raises(ValueError):
        shared_documents.read("test", dict)
    db.set_json_document(key, [])
    with pytest.raises(ValueError):
        shared_documents.read("test", dict, empty_if_absent=True)
