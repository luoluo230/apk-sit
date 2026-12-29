"""Exercise the real admin shell in an isolated Chrome profile and disposable SQLite site."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Thread

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

CORE = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None


def isolated_site(root, password):
    sys.path.insert(0, str(CORE))
    os.environ.update(
        DATABASE_URL="sqlite://", USE_SQLITE="true", APP_PORTAL_MODE="admin",
        BAAS_STANDALONE="0", PORTAL_SERVER_FRAMEWORKS="all", APK_DEBUG="false",
        ENABLE_DOWNLOAD_FILE_SERVICE="false", ENABLE_BACKGROUND_SCHEDULER="false",
    )
    import config

    config.DATA_DIR = str(root)
    config.load_dotenv = lambda *args, **kwargs: None
    from models import db

    assert db.__name__ == "models.db_sqlite"
    db.DB_PATH = str(root / "ui.db")
    db.DATA_DIR = str(root)
    db.init_db()
    from app_new import app
    from repositories.admin.users_repo import upsert_user
    from repositories.admin.projects_repo import upsert_project

    upsert_user("林遥", {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
    upsert_project("cloudcape", {"name": "云岬来信", "server_mode": "topology", "created_by": "林遥"})
    return app, db


def exercise(page, base, password):
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))
    page.on("response", lambda res: failures.append(res.url) if "/static/" in res.url and res.status >= 400 else None)
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    assert page.request.get(base + "/health").json()["status"] == "ok"
    page.goto(base + "/login")
    page.locator('[name="username"]').fill("林遥")
    page.locator('[name="password"]').fill(password)
    with page.expect_response(lambda r: r.url.endswith("/login") and r.request.method == "POST") as response:
        page.locator('[name="password"]').press("Enter")
    assert response.value.status in (302, 303)
    page.wait_for_load_state("load")
    assert page.goto(base + "/admin/projects").ok
    page.wait_for_selector("body.p7-shell")
    assert page.locator('script[src*="feedback.js"]').count() == 1
    for code in page.locator("script:not([src]):not([type='application/json'])").all_text_contents():
        subprocess.run(["node", "--check", "-"], input=code.encode(), check=True)
    results = {}
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900 if width > 768 else 844})
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        results[width] = page.evaluate("""() => {
          const box = sel => document.querySelector(sel).getBoundingClientRect();
          return {nav:box('.ops-shell-nav').width, top:box('.ops-shell-topbar').height,
            overflow:document.documentElement.scrollWidth - innerWidth};
        }""")
        if OUT:
            page.screenshot(path=OUT / f"shell-{width}.png")
        assert results[width]["nav"] == (232 if width > 980 else 0), results
        assert results[width]["top"] == 64, results
        assert results[width]["overflow"] == 0, results
        page.locator(".ops-shell-menu-button").click()
        if width <= 980:
            assert page.locator(".ops-shell-nav").is_visible()
            page.keyboard.press("Escape")
            assert not page.locator(".ops-shell-nav").is_visible()
        else:
            assert page.locator(".ops-shell-nav").bounding_box()["width"] == 64
            page.locator(".ops-shell-menu-button").click()
    page.set_viewport_size({"width": 1440, "height": 900})
    page.keyboard.press("/")
    assert page.evaluate("document.activeElement.matches('[data-shell-search]')")
    page.locator(".ops-shell-top-actions [data-page-help-open]").click()
    page.wait_for_selector("#uiPageHelpBackdrop[open]")
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.matches('[data-page-help-open]')")
    check_components(page)
    assert not failures, failures
    return results


def check_components(page):
    assert page.evaluate("""async () => {
        const button = document.querySelector('.ops-shell-menu-button');
        let calls = 0;
        const work = () => PortalUI.run('test', button, () => ++calls);
        await Promise.all([work(), work()]);
        return calls === 1 && !button.disabled && button.querySelector('img') !== null;
    }""")
    page.evaluate("""() => {
      window.pendingConfirmation = PortalUI.confirmAction({
        title:'确认测试', reason:true, acknowledgement:'知悉影响', details:{项目:'云岬来信'}
      });
    }""")
    confirm = page.locator(".p7-confirm [data-tone=danger]")
    assert confirm.is_disabled()
    page.locator(".p7-confirm input[required]:not([type])").fill("测试")
    assert confirm.is_disabled()
    page.locator(".p7-confirm [type=checkbox]").check()
    assert confirm.is_enabled()
    page.keyboard.press("Escape")
    assert page.evaluate("pendingConfirmation") is None
    page.context.set_offline(True)
    try:
        for method, text in (("GET", "重试"), ("POST", "结果未知")):
            assert text in page.evaluate("""method => PortalUI.request('/health', {method})
                .catch(error => error.message)""", method)
    finally:
        page.context.set_offline(False)
    assert page.evaluate("PortalUI.request('/health').then(r => r.status)") == "ok"
    page.route("**/health", lambda route: route.fulfill(status=403, json={"error": "无权限"},
                                                      headers={"X-Request-ID": "gate-403"}))
    assert page.evaluate("PortalUI.request('/health').catch(e => e.message)") == "无权限 · 请求编号 gate-403"
    page.unroute("**/health")


def main():
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root, sync_playwright() as pw:
        password = secrets.token_urlsafe()
        app, db = isolated_site(Path(root), password)
        server = make_server("127.0.0.1", 0, app)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.set_default_timeout(6000)
            results = exercise(page, f"http://127.0.0.1:{server.server_port}", password)
            print(json.dumps(results))
            if OUT:
                (OUT / "metrics.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
            browser.close()
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            db.reset_db_connection(close_all=True)


if __name__ == "__main__":
    main()
