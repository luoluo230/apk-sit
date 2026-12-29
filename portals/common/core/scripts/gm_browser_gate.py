"""Run in a clean process for each portal. All service IDs belong to a temporary database."""
import hashlib
import logging
import os
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
TARGET = "cloudcape-prod-01"
OTHER = "cloudcape-dev-01"


def site(root, password, standalone):
    os.environ.update(
        DATABASE_URL="sqlite://", USE_SQLITE="true", APP_PORTAL_MODE="admin", APK_DEBUG="false",
        BAAS_STANDALONE="1" if standalone else "0", BAAS_ACCESS_LOG="0",
        PORTAL_SERVER_FRAMEWORKS="baas" if standalone else "all",
        ENABLE_DOWNLOAD_FILE_SERVICE="false", ENABLE_BACKGROUND_SCHEDULER="false",
    )
    import config

    config.DATA_DIR = str(root)
    config.Config.LOG_DIR = str(root / "logs")
    config.load_dotenv = lambda *a, **kw: None
    from models import db
    from repositories.registry import _db

    assert db.__name__ == "models.db_sqlite"
    db.DB_PATH = str(root / "gm.db")
    db.DATA_DIR = str(root)
    _db._db_mod = db
    db.init_db()
    if standalone:
        from server_frameworks.casual_baas.standalone_app import create_baas_app
        app = create_baas_app()
    else:
        from app_new import app
    from repositories.admin.users_repo import upsert_user
    from repositories.admin.projects_repo import upsert_project
    from services.baas.service_crud import create_service

    from data.notifications import add_notification
    from services.company_profile import COMPANY_PROFILE_FILE
    from utils import save_json

    assert Path(COMPANY_PROFILE_FILE).parent == root
    save_json(COMPANY_PROFILE_FILE, {"company_name": "岚屿工作室"})
    upsert_user("林遥", {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
    for n in range(3):
        add_notification("林遥", "project", f"服务更新 {n + 1}")
    for name in ("editor", "reader", "outside"):
        modules = ["projects", "gm_ops"] if "--realms" in sys.argv else ["projects"]
        upsert_user(name, {"role": "user", "allowed_modules": modules,
                           "password": hashlib.sha256(password.encode()).hexdigest()})
    upsert_project("cloudcape", {"editors": ["editor"], "viewers": ["reader"], "name": "云岬来信", "server_mode": "casual_baas", "created_by": "林遥",
                                 "baas_service_id": OTHER, "status": "active", "icon": "/static/project_list_0.webp"})
    keys = {}
    for sid, env in [(TARGET, "production"), (OTHER, "development")]:
        _, keys[sid] = create_service({"service_id": sid, "project_id": "cloudcape", "name": sid, "env_key": env})
    return app, db, keys


def exercise(page, base, password, keys, out):
    from services.baas.maintenance_service import maintenance_history

    def guest(sid):
        return page.request.post(base + "/api/baas/v1/" + sid + "/auth/guest",
                                 headers={"X-Baas-Api-Key": keys[sid]}, data={"display_name": "test"})

    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda response: errors.append((response.url, response.status)) if response.status >= 400 else None)
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    page.goto(base + "/login")
    page.locator('[name="username"]').fill("林遥")
    page.locator('[name="password"]').fill(password)
    with page.expect_response(lambda r: r.request.method == "POST" and "/login" in r.url):
        page.locator('[name="password"]').press("Enter")
    page.wait_for_load_state("load")
    routes = ["casual-services", "casual-services/" + TARGET, "baas-gm"]
    for route in routes:
        path = "/admin/projects/cloudcape/" + route + "?env_key=production"
        response = page.request.get(base + path)
        assert response.ok and TARGET in response.text(), (path, response.status)
        print("GET", path, response.status, flush=True)
    if "--standalone" in sys.argv:
        response = page.request.get(base + "/admin/baas")
        assert response.ok and "cloudcape" in response.text(), response.status
        print("GET /admin/baas", response.status, flush=True)
    url = base + "/admin/projects/cloudcape/baas-gm/" + TARGET + "?env_key=production"
    assert page.goto(url).ok, errors
    page.wait_for_selector("#gmMaintSaveBtn:enabled, #gmMaintError:not([hidden])")
    assert page.locator("#gmStatus").inner_text() == "写入正常", (errors, page.locator("#gmMaintError").inner_text())
    for width in (1920, 1280, 768, 390, 375, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        page.screenshot(path=out / f"gm-{width}.png")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), width
    if page.locator(".baas-shell-app").count():
        bar = page.locator(".ops-shell-topbar")
        assert bar.bounding_box()["height"] == 64
        assert "云岬来信" in bar.inner_text() and "production" in bar.inner_text()
        assert bar.locator('[aria-label="BaaS 项目"]').is_visible()
        assert bar.locator('[data-page-help-open]').is_visible() and bar.locator('[href="/logout"]').is_visible()
        assert round(page.locator(".gm-scope").bounding_box()["x"]) == 148
    for selector, target in ((".gm-scope", (1144, 152)), (".gm-control", (696, 528)), (".gm-related", (424, 528))):
        box = page.locator(selector).bounding_box()
        assert (round(box["width"]), round(box["height"])) == target, (selector, box)
    for view, color in (("broadcast", "rgb(32, 89, 211)"), ("gameserver", "rgb(201, 50, 63)")):
        button = page.locator(f'.gm-related button[data-gm-view="{view}"]')
        assert button.evaluate("el => getComputedStyle(el).color") == color, view
    toggle = page.locator("#gmMaintSaveBtn")
    toggle.click()
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.id") == "gmMaintSaveBtn"
    for paused in (True, False):
        assert toggle.evaluate("b => getComputedStyle(b).color") == "rgb(255, 255, 255)"
        toggle.click()
        assert page.locator("#gmSubmit").is_disabled()
        reason = "存档服务升级，维护工单 GM-2846" if paused else "升级核验结束"
        page.locator("#gmReason").fill(reason)
        assert page.locator("#gmSubmit").is_disabled()
        page.locator("#gmAck").check()
        assert page.locator("#gmSubmit").evaluate("b => getComputedStyle(b).color") == "rgb(255, 255, 255)"
        if paused:
            box = page.locator("#gmConfirm").bounding_box()
            assert [round(box[k]) for k in ("x", "y", "width", "height")] == [428, 152, 584, 596], box
            page.screenshot(path=out / "03-gm-confirm.png")
            page.route("**/gm/maintenance?*", lambda route: route.abort(), times=1)
            page.locator("#gmSubmit").click()
            failure = page.locator("#gmConfirm .gm-error")
            failure.wait_for()
            assert "写入正常" in failure.inner_text()
            assert not page.locator("#gmAck").is_checked()
            assert page.locator("#gmReason").input_value() == reason
            assert page.locator("#gmSubmit").is_disabled()
            assert not maintenance_history("cloudcape", TARGET, "production")
            page.locator("#gmAck").check()
        page.locator("#gmSubmit").click()
        page.locator("#gmConfirm").wait_for(state="hidden")
        page.locator("#gmSuccess").wait_for()
        if paused:
            page.screenshot(path=out / "03-gm-paused.png")
        assert page.locator("#gmMaintMessage").evaluate("e => e.readOnly") == paused
        audit = maintenance_history("cloudcape", TARGET, "production")
        assert audit[0]["reason"] == reason and audit[0]["enabled"] == paused
        result = guest(TARGET)
        if paused:
            assert result.json()["error_code"] == "BAAS_MAINTENANCE"
        else:
            assert result.ok, result.status
        assert guest(OTHER).ok
    assert len(maintenance_history("cloudcape", TARGET, "production")) == 2
    assert not maintenance_history("cloudcape", OTHER, "development")
    page.locator("#gmSuccess [data-gm-view=history]").click()
    page.locator("#gmAuditList").get_by_text("维护工单 GM-2846", exact=False).wait_for()
    assert "升级核验结束" in page.locator("#gmAuditList").inner_text()
    assert not errors, errors
    check_lost_reply(page, url, maintenance_history)
    check_role_access(page, base, password, url, maintenance_history, guest)
    assert not errors, errors
    print("GM pause, resume, confirmation, audit and service isolation PASS")


def check_role_access(page, base, password, url, history, guest):
    endpoint = base + "/api/projects/cloudcape/baas/services/" + TARGET + "/gm/maintenance?env_key=production"
    for name in ("editor", "reader", "outside"):
        tab = page.context.browser.new_page()
        tab.set_default_timeout(5000)
        try:
            tab.goto(base + "/login")
            tab.locator('[name="username"]').fill(name)
            tab.locator('[name="password"]').fill(password)
            with tab.expect_response(lambda r: r.request.method == "POST" and "/login" in r.url):
                tab.locator('[name="password"]').press("Enter")
            tab.wait_for_load_state("load")
            result = tab.request.get(endpoint)
            if name == "outside":
                assert result.status == 403, result.status
            else:
                assert result.ok, (name, result.status)
                assert tab.goto(url).ok
                expected = "已暂停写入" if name == "editor" else "写入正常"
                tab.locator("#gmStatus").get_by_text(expected).wait_for()
                assert tab.locator("#gmMaintSaveBtn").is_enabled() == (name == "editor")
            if name == "editor":
                assert "-life1" in page.locator('script[src*="baas_gm_ops_infra.js"]').get_attribute("src")
                page.locator("#gmMaintSaveBtn").click()
                page.locator("#gmReason").fill("离页取消的草稿")
                page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide', {persisted:true}))")
                assert page.locator("#gmConfirm").is_hidden() and page.locator("#gmMaintSaveBtn").is_disabled()
                for paused, reason in ((False, "编辑者接手恢复"), (True, "编辑者暂停验证"), (False, "编辑者恢复验证")):
                    tab.locator("#gmMaintSaveBtn").click()
                    tab.locator("#gmReason").fill(reason)
                    tab.locator("#gmAck").check()
                    tab.locator("#gmSubmit").click()
                    tab.locator("#gmConfirm").wait_for(state="hidden")
                    tab.locator("#gmStatus").get_by_text("已暂停写入" if paused else "写入正常").wait_for()
                    if reason == "编辑者接手恢复":
                        reads = []
                        page.on("request", lambda r: reads.append(r.method) if r.url == endpoint else None)
                        with page.expect_response(endpoint) as refreshed:
                            page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow', {persisted:true}))")
                        assert refreshed.value.ok
                        page.locator("#gmStatus").get_by_text("写入正常").wait_for()
                        assert reads == ["GET"] and page.locator("#gmMaintSaveBtn").is_enabled(), reads
                        print("GM page restore read latest revision without resubmitting PASS")
                    record = history("cloudcape", TARGET, "production")[0]
                    assert record["user"] == name and record["enabled"] is paused and record["reason"] == reason
                    response = guest(TARGET)
                    if paused:
                        assert response.json()["error_code"] == "BAAS_MAINTENANCE"
                    else:
                        assert response.ok
                    assert guest(OTHER).ok
            else:
                token = tab.locator('meta[name="csrf-token"]').get_attribute("content")
                denied = tab.request.post(endpoint, data={"enabled": True}, headers={"X-CSRFToken": token})
                assert denied.status == 403, (name, denied.status, denied.text()[:100])
            assert len(history("cloudcape", TARGET, "production")) == 6
        finally:
            tab.close()


def check_lost_reply(page, url, history):
    def discard_reply(route):
        assert route.request.method == "POST"
        assert route.fetch().ok
        route.abort()

    assert page.goto(url).ok
    page.locator("#gmMaintSaveBtn:enabled").click()
    page.locator("#gmReason").fill("断线回读验证")
    page.locator("#gmAck").check()
    page.route("**/gm/maintenance?*", discard_reply, times=1)
    page.locator("#gmSubmit").evaluate("btn => { btn.click(); btn.click(); }")
    page.locator("#gmMaintError").wait_for()
    assert "避免重复操作" in page.locator("#gmMaintError").inner_text()
    assert page.locator("#gmStatus").inner_text() == "已暂停写入"
    assert page.locator("#gmConfirm").is_hidden()
    records = history("cloudcape", TARGET, "production")
    assert len(records) == 3 and records[0]["reason"] == "断线回读验证"
    page.reload()
    page.locator("#gmStatus").get_by_text("已暂停写入").wait_for()


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    password = secrets.token_urlsafe()
    with TemporaryDirectory(ignore_cleanup_errors=True) as root, sync_playwright() as pw:
        app, db, keys = site(Path(root), password, "--standalone" in sys.argv)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(5000)
            base = f"http://127.0.0.1:{server.server_port}"
            if "--realms" in sys.argv:
                from realm_browser_cases import check_realms
                check_realms(browser, base, password, TARGET, OTHER, out)
            elif "--roles" in sys.argv:
                from gm_role_cases import exercise_roles
                exercise_roles(browser, base, password, keys, TARGET, OTHER, out)
            else:
                exercise(page, base, password, keys, out)
            browser.close()
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            db.reset_db_connection(close_all=True)


if __name__ == "__main__":
    main()
