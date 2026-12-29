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

    from repositories.registry.accessors import save_channel

    save_channel("1001", {"id": "1001", "name": "官方渠道", "apk_subdir": "official", "order": 1})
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
    check_projects(page, base)
    assert not failures, failures
    return results


def check_projects(page, base):
    page.locator(".pl-card").first.wait_for()
    assert not page.locator("#plCsv").is_visible()
    page.locator("#p01Search").fill("未命名新作")
    page.locator("#p01Search").blur()
    page.get_by_text("没有匹配的项目", exact=True).wait_for()
    if OUT:
        page.screenshot(path=OUT / "01-projects-empty.png")
    page.locator("#p01ResetFilters").click()
    page.locator("[data-view=table]").click()
    page.locator("#p01TableBody a").first.wait_for()
    page.locator("[data-view=card]").click()
    page.locator("#p01New").click()
    page.locator("#p01QuickImport").click()
    csv = ("project_id,name,server_mode,capacity_tier,default_env,channels\n"
           "starpost,星轨邮局,topology,,development,1001\n"
           "pineyard,松风小筑,casual_baas,,development,1001")
    page.locator("#plCsvSource").fill(csv)
    page.locator("#plCsvPreview").click()
    page.get_by_text("预检通过 1 行", exact=False).wait_for()
    page.locator("#plCsvCommit").click()
    page.get_by_text("已创建 1 个项目", exact=False).wait_for()
    page.get_by_text("失败 1 行", exact=False).wait_for()
    page.locator("#plCsvSource").fill(csv.replace("casual_baas,,", "casual_baas,S,"))
    page.locator("#plCsvPreview").click()
    page.get_by_text("预检通过 1 行，失败 0 行", exact=False).wait_for()
    page.locator("#plCsvCommit").click()
    page.get_by_text("已创建 1 个项目，失败 0 行", exact=False).wait_for()
    page.keyboard.press("Escape")
    page.locator('[data-project-id="pineyard"]').wait_for()
    page.locator('[data-project-id="starpost"]').wait_for()
    page.locator("#p01New").click()
    page.get_by_text("向导创建", exact=True).click()
    page.wait_for_load_state("load")
    page.locator('.ob li[aria-current=step]').wait_for()
    page.locator("[name=game]").fill("暮湾手记")
    page.locator("[name=pid]").fill("duskbay")
    page.locator("[name=slug]").fill("duskbay")
    page.locator("[name=game]").focus()
    for index in range(4):
        if index == 1:
            page.locator('[name=mode][value=casual_baas]').check()
            page.locator('[name=tier][value=S]').check()
            page.locator('[name=channel]').select_option("1001")
            page.locator('[name=platform]').select_option("android")
        if index == 2:
            page.locator("[name=git]").fill("https://git.example.com/lanyu/duskbay.git")
            page.locator("[name=unity]").fill("E:/games/duskbay")
        for width in (375, 390, 768, 1280, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), (index, width)
        if OUT:
            page.screenshot(path=OUT / f"01-wizard-{index+1}.png")
        if index < 3:
            page.locator("#obNext").click()
    assert page.locator("#obBuild").is_disabled()
    page.locator("[data-edit='1']").click()
    assert page.locator("[name=tier]:checked").input_value() == "S"
    page.locator("#obNext").click()
    page.locator("#obNext").click()
    with page.expect_response("**/api/admin/projects/onboard") as request:
        page.locator("#obCreate").click()
    assert request.value.ok, request.value.json().get("error")
    from repositories.admin import versions_repo
    assert versions_repo.list_versions('duskbay')
    page.wait_for_url(base + "/admin/projects")
    page.locator('[data-project-id="duskbay"]').wait_for()
    assert page.goto(base + "/admin/projects/new/wizard").ok
    page.locator("[name=game]").fill("夜航观测站")
    page.locator("[name=pid]").fill("duskbay")
    page.locator("#obNext").click()
    page.locator('[name=mode][value=topology]').check()
    assert page.locator("#obCapacity").is_hidden()
    for _ in range(2):
        page.locator("#obNext").click()
    with page.expect_response("**/api/admin/projects/onboard") as conflict:
        page.locator("#obCreate").click()
    assert conflict.value.status == 409
    page.wait_for_selector("[name=pid]:focus")
    page.locator("[name=pid]").fill("nightbay")
    for _ in range(3):
        page.locator("#obNext").click()
    page.locator("#obCreate").click()
    page.wait_for_url(base + "/admin/projects")
    page.locator('[data-project-id="nightbay"]').wait_for()
    assert len(versions_repo.list_versions("nightbay")) == 1
    assert len(versions_repo.list_versions("duskbay")) == 1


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
