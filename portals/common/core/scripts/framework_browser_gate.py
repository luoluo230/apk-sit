"""Chrome acceptance for the platform-wide guide. Use an isolated site only."""
import hashlib
import logging
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from topology_browser_gate import login
from workstation_browser_gate import isolated_site

GUIDE = "/platform/frameworks"


def accounts(app, password):
    from repositories.admin.users_repo import upsert_user

    for name, disabled in [("reader", False), ("disabled", True)]:
        upsert_user(name, dict(role="user", allowed_modules=[], disabled=disabled,
                               password=hashlib.sha256(password.encode()).hexdigest()))
    client = app.test_client()
    for path in [GUIDE, GUIDE + "/download/server.ps1"]:
        assert client.get(path).status_code == 302
        with client.session_transaction() as session:
            session["user"] = "disabled"
        assert client.get(path).status_code == 403
    with client.session_transaction() as session:
        session["user"] = "reader"
    assert client.get("/admin").status_code == 403
    assert client.get(GUIDE + "/download/sdk.sh").status_code == 404
    assert client.get(GUIDE + "/download/client.txt").status_code == 404


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.viewport_size
    assert not page.locator("img").evaluate_all("nodes => nodes.some(n => !n.naturalWidth)")


def downloads(page, out):
    from routes.framework_routes import checkout

    dialog = page.locator("dialog")
    for part in ("server", "client"):
        page.locator(f'[data-open="{part}"]').click()
        assert dialog.is_visible()
        for system in ("sh", "ps1"):
            dialog.locator(f'[data-os="{system}"]:visible').click()
            panel = dialog.locator("[data-system]:visible")
            expected = checkout(part, system)
            assert panel.locator("pre").inner_text() == expected.strip()
            fit(page)
            if part == "client" and system == "ps1":
                page.screenshot(path=out / "download.png")
            with page.expect_download() as result:
                panel.locator("a[download]").click()
            download = result.value
            assert download.suggested_filename.endswith("." + system)
            assert download.path().read_text(encoding="ascii") == expected
        if part == "server":
            page.keyboard.press("Escape")
        else:
            dialog.get_by_role("button", name="关闭下载窗口").click()
        assert not dialog.is_visible()


def check_reader(page, base, password, out, mode):
    login(page, base, password, "reader")
    if mode == "all":
        page.locator(f'a[href="{GUIDE}"]').first.click()
    page.wait_for_url(base + GUIDE)
    assert not page.locator('.workspace-switch, a[href^="/admin"]').count()
    assert "岚屿工作室" not in page.locator("body").inner_text()
    assert page.locator("aside nav a").count() == 11
    assert page.locator("#parameters tbody tr").count() == 36
    assert page.locator('a.fg-archive').get_attribute("href").endswith(".zip")
    for card, folder in [("client", "Client"), ("server", "Server")]:
        href = page.locator(f".fg-{card} .fg-external").get_attribute("href")
        assert href.endswith("/" + folder) and "/tree/" in href
    page.screenshot(path=out / "reader.png")
    downloads(page, out)
    search = page.get_by_role("searchbox")
    search.fill("no-match-999")
    assert page.locator(".fg-empty").is_visible()
    search.fill("AppsFlyerAnalytics")
    search.press("Enter")
    page.locator("#parameters").wait_for()
    search.fill("rewardedAdUnitId")
    search.press("Enter")
    page.locator("#sdk").wait_for()
    assert page.url.endswith("#sdk")
    page.locator("#sdk .fg-turn a").last.click()
    page.locator("#parameters").wait_for()
    page.go_back()
    page.locator("#sdk").wait_for()
    page.goto(base + GUIDE + "#client")
    page.locator("#client [data-copy]").click()
    page.locator("#client [data-result=success]").wait_for()
    assert page.evaluate("navigator.clipboard.readText()").startswith("& $env:UNITY")
    assert page.locator("aside [aria-current]").get_attribute("href") == "#client"
    for width in (1440, 1280, 1024, 820, 768, 390, 360):
        page.set_viewport_size({"width": width, "height": 844})
        for key in page.locator("aside nav a").evaluate_all("els => els.map(a => a.hash)"):
            if width < 801:
                page.locator("aside select").select_option(key)
            else:
                page.locator(f'aside a[href="{key}"]').click()
            page.locator(key).wait_for()
            fit(page)
            if width == 390 and key == "#parameters":
                page.screenshot(path=out / "fields.png")
        if width == 390:
            page.goto(base + GUIDE)
            page.screenshot(path=out / "mobile.png")
            page.locator('[data-open="server"]').click()
            fit(page)
            page.keyboard.press("Escape")
    page.locator('a[href="/logout"]').click()
    page.goto(base + GUIDE + "#faq")
    assert urlsplit(page.url).path == "/login"
    page.locator('[name="username"]').fill("reader")
    page.locator('[name="password"]').fill(password)
    page.locator('[name="password"]').press("Enter")
    page.wait_for_url(base + GUIDE + "#faq")
    page.locator("#faq").wait_for()


def run(base, password, out, mode):
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900},
                                permissions=["clipboard-read", "clipboard-write"])
        page.set_default_timeout(6500)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("https://**/*", lambda route: route.abort())
        login(page, base, password)
        page.goto(base + "/admin", wait_until="domcontentloaded")
        link = page.locator(f'[data-nav-group="平台支持"] a[href="{GUIDE}"]')
        if not link.is_visible():
            page.locator('[data-nav-group="平台支持"] button').click()
        link.click()
        page.wait_for_url(base + GUIDE)
        assert page.locator(".fg-card .fg-external").count() == 2
        page.screenshot(path=out / "desktop.png")
        for path in ["/admin/api-docs", "/admin/projects"]:
            assert page.request.get(base + path).ok, path
        page.locator('.fg-client a[href="#client"]').click()
        page.locator("#client").wait_for()
        page.locator('.fg-server a[href="#server"]').click()
        page.locator("#server").wait_for()
        page.locator('nav a[href="/admin"]').click()
        page.wait_for_url(base + "/admin")
        page.context.clear_cookies()
        check_reader(page, base, password, out, mode)
        assert not errors, errors
        browser.close()


def main():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    mode = sys.argv[2] if len(sys.argv) > 2 else "admin"
    out = Path(sys.argv[1]).resolve()
    out.mkdir(exist_ok=True, parents=True)
    password = secrets.token_urlsafe(22)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        app, db = isolated_site(Path(root), password, portal_mode=mode)
        accounts(app, password)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(f"http://127.0.0.1:{server.server_port}", password, out, mode)
            print("PASS", mode, "platform guide, roles, downloads, copy, search, 11 chapters at 7 widths")
        finally:
            server.shutdown()
            server.server_close()
            db.reset_db_connection(close_all=True)


if __name__ == "__main__":
    main()
