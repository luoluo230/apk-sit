"""Exercise the public download flow against a disposable player Flask server in Chrome."""
import logging
import shutil
import sys
from time import monotonic
from urllib.parse import urlsplit
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import contextmanager, ExitStack
from threading import Thread

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

TESTS = Path(__file__).resolve().parents[1] / "tests"
sys.path.insert(0, str(TESTS))
from player_download_cases import isolated_portal


def seed(root, products):
    from data.products import save_products
    from services.apk_artifact_service import write_apk_meta

    shutil.copytree(TESTS / "fixtures/mobile", root / "product_media/island")
    file = root / "apk" / "island_2.4.0.apk"
    with file.open("wb") as stream:
        stream.write(b"Transport fixture only; not installable.")
        stream.truncate(round(182.6 * 1048576))
    write_apk_meta(file, {
        "version_name": "2.4.0", "build_time": "2026-12-24 14:20:00", "stage": "production",
        "channel_name": "官方渠道", "system_requirements": "Android 9.0 及以上",
        "release_notes": "新增冬夜航线、雪松岛和六封节日来信。",
    })
    products[:] = [
        {"id": "island", "name": "云岬来信", "category": "休闲冒险", "age_rating": "12+",
         "cover_image": "cover.png", "icon_url": "/product-media/island/icon.png",
         "download_cover": "/product-media/island/banner.png", "gallery": ["night.png", "day.png"],
         "description": "乘热气球穿过晨雾，跟着灯塔的光寻找\n散落在群岛的信。每送达一封信，你就能\n在航海图上点亮一座新的岛屿。",
         "store_links": {"android_direct": "/pub/download/island_2.4.0.apk?source=site"}},
        {"id": "empty", "name": "未开放下载"},
        {"id": "channels", "name": "渠道测试" * 8,
         "store_links": {"android_direct": "/download/island_2.4.0.apk", "ios_store": "https://apps.apple.com/test",
                         "android_channels": [{"name": "联运渠道", "url": "https://example.org/alternate.apk"}]}},
    ]
    save_products()

    return file


def capture(page, name, out):
    for width in (1920, 1440, 1280, 768, 375, 390):
        page.set_viewport_size({"width": width, "height": 844})
        page.wait_for_function("w => innerWidth === w && innerHeight === 844", arg=width)
        metrics = page.evaluate("""async () => {
            await document.fonts.ready;
            await Promise.all(Array.from(document.images, img => img.decode()));
            await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            const {top, bottom, height} = document.querySelector("footer").getBoundingClientRect();
            return {top, bottom, height, overflow: document.documentElement.scrollWidth - innerWidth};
        }""")
        if metrics["overflow"] or metrics["top"] > 760 or metrics["bottom"] > 844 or metrics["height"] < 84:
            page.screenshot(path=out / f"failed-{name}-{width}.png")
            raise AssertionError((name, width, metrics))
    page.mouse.move(0, 0)
    page.screenshot(path=out / f"04-mobile-{name}.png")


def exercise(page, base, file, out, origin):
    from data.downloads import download_stats

    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith((base + "/", origin + "/")) else route.abort())
    pending = {}

    def finished(request):
        started = pending.pop(request, None)
        if started is not None and monotonic() - started > 1:
            print("Slow HTTP", request.method, urlsplit(request.url).path, round(monotonic() - started, 2), "s")

    page.on("request", lambda request: pending.update({request: monotonic()}))
    page.on("requestfinished", finished)
    page.on("requestfailed", finished)
    try:
        assert page.goto(base + "/product/island").ok
    except Exception:
        print("Outstanding page requests", [(urlsplit(r.url).path, round(monotonic() - t, 2)) for r, t in pending.items()])
        raise
    assert page.evaluate("Array.from(document.images).every(img => img.naturalWidth > 0)")
    capture(page, "detail", out)
    page.locator("[data-dialog=game-menu]").click()
    page.locator("#game-menu[open]").wait_for()
    page.keyboard.press("Escape")
    page.locator("footer a").click()
    page.locator("#game-start").wait_for()
    capture(page, "download", out)
    assert page.locator("#game-start").evaluate("a => a.origin") == origin
    page.wait_for_load_state("load")
    page.context.set_offline(True)
    page.wait_for_function("navigator.onLine === false")
    page.locator("#game-start").click()
    page.locator("#game-retry").wait_for(timeout=2000)
    capture(page, "retry", out)
    page.locator("[data-dialog=game-faq]").click()
    page.locator("#game-faq[open]").wait_for()
    page.keyboard.press("Escape")
    page.context.set_offline(False)
    page.wait_for_function("navigator.onLine === true")
    assert not download_stats.get(file.name)
    with page.expect_download() as event:
        page.locator("#game-retry").click()
    download = event.value
    assert not download.failure()
    assert download.path().stat().st_size == file.stat().st_size
    import filecmp
    assert filecmp.cmp(download.path(), file, shallow=False)
    assert download_stats[file.name] == 1
    assert page.goto(base + "/product/empty").ok
    assert page.locator("footer button").is_disabled()
    assert page.goto(base + "/products/channels").ok
    assert page.locator(".game-links a").count() == 3
    assert not errors, errors
    print("Chrome player download, offline retry, FAQ, accounting and breakpoints PASS")


@contextmanager
def serve(app):
    # A Chrome preconnection must not block the server from accepting the HTML and image requests.
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def main():
    out = Path(sys.argv[1])
    mode = sys.argv[2] if len(sys.argv) > 2 else "player"
    out.mkdir(parents=True, exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with TemporaryDirectory(ignore_cleanup_errors=True) as directory, sync_playwright() as pw:
        root = Path(directory)
        with isolated_portal(root, mode) as (app, products), ExitStack() as stack:
            file = seed(root, products)
            base = stack.enter_context(serve(app))
            origin = base
            if mode == "player":
                from config import Config
                from flask import Flask
                from routes.download import bp

                downloads = Flask("isolated-downloads")
                downloads.register_blueprint(bp)
                origin = stack.enter_context(serve(downloads))
                Config.ADMIN_PUBLIC_URL = origin
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.set_default_timeout(8000)
            page.set_default_navigation_timeout(30000)
            exercise(page, base, file, out, origin)
            browser.close()


if __name__ == "__main__":
    main()
