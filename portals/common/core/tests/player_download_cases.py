"""P7-03 player download routing, authorization and accounting on a disposable database."""

import logging
from contextlib import contextmanager
from pathlib import Path

import pytest


@contextmanager
def isolated_portal(root, mode="all"):
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
        for key, value in {
            "DATABASE_URL": "sqlite://", "APP_PORTAL_MODE": mode, "SESSION_TYPE": "",
            "PORTAL_SERVER_FRAMEWORKS": "all", "BAAS_STANDALONE": "0",
            "APK_DIR": str(root / "apk"), "USE_SQLITE": "1",
            "ENABLE_DOWNLOAD_FILE_SERVICE": "false", "ENABLE_BACKGROUND_SCHEDULER": "false",
        }.items():
            patch.setenv(key, value)
        import config

        patch.setattr(config, "DATA_DIR", str(root))
        patch.setattr(config, "load_dotenv", lambda: None)
        patch.setattr(config.Config, "APK_DIR", str(root / "apk"))
        patch.setattr(config.Config, "LOG_DIR", str(root / "logs"))
        for key in ("ADMIN_PUBLIC_URL", "PLAYER_PUBLIC_URL", "FORUM_PUBLIC_URL", "PLAYER_DOMAIN"):
            patch.setattr(config.Config, key, "")
        from models import db
        from repositories.registry import _db

        assert db.__name__ == "models.db_sqlite"
        patch.setattr(db, "DB_PATH", str(root / "mobile.db"))
        patch.setattr(db, "DATA_DIR", str(root))
        patch.setattr(_db, "_db_mod", db)
        db.reset_db_connection(close_all=True)
        db.init_db()
        from app_new import app
        from data import _store
        from data.products import products_db
        from services.company_profile import COMPANY_PROFILE_FILE
        from utils import save_json

        for path in (_store.PRODUCTS_FILE, COMPANY_PROFILE_FILE, _store.STATS_FILE, db.DB_PATH):
            assert Path(path).parent == root, "Run P7-03 in its own Python process"
        patch.setitem(app.config, "TESTING", True)
        save_json(COMPANY_PROFILE_FILE, {"company_name": "岚屿工作室"})
        (root / "apk").mkdir(exist_ok=True)
        try:
            yield app, products_db
        finally:
            db.reset_db_connection(close_all=True)
            for handler in logging.getLogger().handlers[:]:
                if isinstance(handler, logging.FileHandler) and Path(handler.baseFilename).is_relative_to(root):
                    logging.getLogger().removeHandler(handler)
                    handler.close()


@pytest.fixture(scope="module")
def portal(tmp_path_factory):
    root = tmp_path_factory.mktemp("p7_mobile")
    with isolated_portal(root) as (app, products):
        from data.products import save_products
        from repositories.admin.projects_repo import upsert_project
        from data.repositories.user_repository import get_user_repository

        upsert_project("star", {"name": "星港", "created_by": "owner", "viewers": ["viewer"]})
        for name in ("viewer", "outside"):
            get_user_repository().data[name] = {"role": "user", "allowed_modules": ["projects"]}
        (root / "apk" / "star_1.2.3.apk").write_bytes(b"android")
        (root / "apk" / "star_1.2.4.ipa").write_bytes(b"ios")
        products[:] = [
            {"id": "empty", "name": "空岛", "project_id": "star"},
            {"id": "visible", "name": "星港", "project_id": "star", "store_links": {
                "android_direct": "/pub/download/star_1.2.3.apk?source=site",
                "ios_store": "https://apps.apple.com/example",
                "android_channels": [
                    {"name": "社区", "url": "https://example.org/star.apk"},
                    {"name": "无效", "url": "javascript:void(0)"},
                ],
            }},
            {"id": "protected", "name": "内测", "store_links": {"android_direct": "/download/star_1.2.3.apk"}},
        ]
        save_products()
        yield app


def test_empty_and_unknown_products(portal):
    client = portal.test_client()
    for path in ("/product/empty", "/products/empty", "/product/empty/download"):
        response = client.get(path)
        assert response.status_code == 200 and "暂无可下载版本" in response.text
        assert "star_1.2.3" not in response.text
    assert client.get("/product/unknown/download").status_code == 404
    assert client.get("/product/visible/download?channel=unknown").status_code == 404


def test_anonymous_choices_and_head(portal):
    from data.downloads import download_stats, load_download_events

    client = portal.test_client()
    detail = client.get("/product/visible").text
    assert all(word in detail for word in ("社区", "App Store", "岚屿工作室", "1.2.3"))
    assert "javascript:" not in detail and "内部测试下载" not in detail
    link = "/pub/download/star_1.2.3.apk?source=site"
    assert link in client.get("/product/visible/download").text
    before = (dict(download_stats), len(load_download_events()))
    assert client.head(link).status_code == 200
    assert (download_stats, len(load_download_events())) == before
    assert client.get(link).data == b"android"
    assert download_stats["star_1.2.3.apk"] == before[0].get("star_1.2.3.apk", 0) + 1
    assert len(load_download_events()) == before[1] + 1
    private = "/download/star_1.2.3.apk"
    assert private in client.get("/product/protected/download").text
    assert client.head(private).location.endswith("/login")
    assert client.get(private).location.endswith("/login")


def test_internal_access_limits(portal, monkeypatch):
    client = portal.test_client()
    for user in ("outside", "viewer"):
        with client.session_transaction() as session:
            session["user"] = user
        body = client.get("/product/empty").text
        assert ("内部测试下载" in body) == (user == "viewer")
        assert ("/download/star_1.2.4.ipa" in body) == (user == "viewer")
    assert client.get("/download/star_1.2.4.ipa").data == b"ios"
    monkeypatch.setitem(portal.config, "APP_PORTAL_MODE", "player")
    assert "内部测试下载" not in client.get("/product/empty").text
    assert client.get("/download/star_1.2.4.ipa").status_code == 404
