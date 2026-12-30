"""P7-05A app instances must not share portal routing, cookies or startup jobs."""
from concurrent.futures import ThreadPoolExecutor
import os
from unittest.mock import Mock

import pytest

from services.application import create_app


def make_portal(mode, **overrides):
    return create_app({
        "TESTING": True, "APP_PORTAL_MODE": mode, "SECRET_KEY": f"test-{mode}",
        "SESSION_TYPE": "", "ADMIN_DOMAIN": "", "PLAYER_DOMAIN": "", "FORUM_DOMAIN": "",
        **overrides,
    })


def test_cross_portal_links_and_frameworks_are_per_application(monkeypatch):
    from services.portal import current_portal_mode
    from server_frameworks.registry import enabled_modules
    from routes.products_public import _portal_links

    admin = make_portal("admin", PORTAL_SERVER_FRAMEWORKS="topology")
    player = make_portal("player", ADMIN_PUBLIC_URL="https://studio.example", FORUM_PUBLIC_URL="https://talk.example")
    forum = make_portal("forum", ADMIN_PUBLIC_URL="https://other.example")
    baas = make_portal("admin", PORTAL_SERVER_FRAMEWORKS="baas")
    assert admin is not baas
    assert admin.extensions["csrf"] is not baas.extensions["csrf"]
    assert "baas_public" not in admin.blueprints
    assert set(baas.blueprints) - set(admin.blueprints)
    monkeypatch.setenv("APP_PORTAL_MODE", "forum")
    monkeypatch.setenv("PORTAL_SERVER_FRAMEWORKS", "all")
    with admin.app_context():
        assert current_portal_mode() == "admin" and enabled_modules() == {"topology"}
        with baas.app_context():
            assert current_portal_mode() == "admin" and enabled_modules() == {"baas"}
        assert enabled_modules() == {"topology"}
    with player.test_request_context("/"):
        links = _portal_links()
        assert links["admin_entry_url"] == "https://studio.example/admin"
        assert links["forum_entry_url"] == "https://talk.example/forum"

    def read(site):
        return site.test_client().get("/login?next=%2Fadmin").location

    with ThreadPoolExecutor(4) as workers:
        assert list(workers.map(read, [player, forum] * 4)) == [
            "https://studio.example/login?next=%2Fadmin", "https://other.example/login?next=%2Fadmin"
        ] * 4
    assert admin.test_client().get("/login").status_code == 200
    assert forum.test_client().get("/").location == "/forum"
    assert player.test_client().get("/api/admin/projects/cards").status_code == 404
    assert player.test_client().get("/health").headers["X-Request-ID"]


def test_session_and_host_guards_are_independent():
    a = make_portal("admin", SECRET_KEY="first", ADMIN_DOMAIN="one.example")
    b = make_portal("admin", SECRET_KEY="second")
    assert a.test_client().get("/health").status_code == 404
    assert a.test_client().get("/health", base_url="https://one.example").status_code == 200
    assert b.test_client().get("/health").status_code == 200
    signed = a.session_interface.get_signing_serializer(a).dumps({"user": "editor"})
    client = b.test_client()
    client.set_cookie("session", signed)
    with client.session_transaction() as state:
        assert "user" not in state


def test_standalone_does_not_mutate_process_or_integrated_layout():
    from server_frameworks.casual_baas.standalone_app import create_baas_app
    from routes.baas.layout import is_baas_standalone

    admin = make_portal("admin")
    keys = ("APP_PORTAL_MODE", "PORTAL_SERVER_FRAMEWORKS", "BAAS_STANDALONE")
    before = [os.getenv(key) for key in keys]
    standalone = create_baas_app()
    assert [os.getenv(key) for key in keys] == before
    with admin.app_context():
        assert not is_baas_standalone()
        with standalone.app_context():
            assert is_baas_standalone()
        assert not is_baas_standalone()


def test_single_process_start_is_explicit_and_retryable(monkeypatch):
    from services.application import runtime

    start = Mock(side_effect=[RuntimeError("initialization failed"), None])
    monkeypatch.setattr(runtime, "_start_services", start)
    monkeypatch.setattr(runtime, "_started_pid", None)
    make_portal("admin")
    make_portal("player")
    start.assert_not_called()
    with pytest.raises(RuntimeError):
        runtime.start_services()
    with ThreadPoolExecutor(4) as workers:
        assert sum(workers.map(lambda _: runtime.start_services(), range(12))) == 1
    assert start.call_count == 2


def test_unknown_portal_does_not_open_all_routes():
    with pytest.raises(ValueError, match="APP_PORTAL_MODE"):
        make_portal("admni")


def test_wsgis_coexist_without_changing_process_mode():
    from pathlib import Path
    import runpy

    portals = Path(__file__).resolve().parents[3]
    keys = ("APP_PORTAL_MODE", "APK_PORT", "RUNTIME_ENTRYPOINT", "ENABLE_BACKGROUND_SCHEDULER")
    before = {key: os.getenv(key) for key in keys}
    instances = {}
    for folder in ("intranet", "extranet", "forum"):
        entry = portals / folder / "wsgi.py"
        if not entry.is_file():
            pytest.fail(f"Missing portal entrypoint {entry}")
        instances[folder] = runpy.run_path(str(entry))["app"]
    assert before == {key: os.getenv(key) for key in keys}
    assert [a.config["APP_PORTAL_MODE"] for a in instances.values()] == ["admin", "player", "forum"]
    for folder, instance in instances.items():
        assert instance.config["RUNTIME_ENTRYPOINT"] == f"portals/{folder}/wsgi.py"
        assert instance.test_client().get("/health").status_code == 200


def test_factory_import_does_not_start_application_or_load_jenkins():
    import subprocess
    import sys
    from pathlib import Path

    code = """
import sys
from services.application import create_app
assert 'app_new' not in sys.modules
assert 'services.jenkins_manager' not in sys.modules
assert 'models.data' not in sys.modules
"""
    subprocess.run([sys.executable, "-X", "utf8", "-c", code],
                   cwd=Path(__file__).resolve().parents[1], check=True)

@pytest.mark.parametrize("mode", ["admin", "player", "forum"])
def test_admin_text_assets_are_negotiated_per_portal(tmp_path, mode):
    import gzip
    app = make_portal(mode)
    app.static_folder = str(tmp_path)
    client = app.test_client()
    data = b"body{color:navy}\n" * 200
    asset = tmp_path / "app.css"
    asset.write_bytes(data)
    headers = {"Accept-Encoding": "gzip"}
    with client.get("/static/app.css", headers=headers) as reply:
        assert reply.status_code == 200
        if mode != "admin":
            assert "Content-Encoding" not in reply.headers and reply.data == data
            return
        assert gzip.decompress(reply.data) == data
        tag = reply.headers["ETag"]
    with client.get("/static/app.css", headers={**headers, "If-None-Match": tag}) as cached:
        assert cached.status_code == 304 and "Accept-Encoding" in cached.vary
    changed = data.replace(b"navy", b"blue")
    asset.write_bytes(changed)
    with client.get("/static/app.css", headers={**headers, "If-None-Match": tag}) as new:
        assert new.status_code == 200 and gzip.decompress(new.data) == changed
        assert new.headers["ETag"] != tag
    for name, body in (("test.json", data), ("tiny.js", b"let a=0;"), ("big.js", data * 180)):
        (tmp_path / name).write_bytes(body)
        with client.get("/static/" + name, headers=headers) as other:
            assert "Content-Encoding" not in other.headers and other.data == body
