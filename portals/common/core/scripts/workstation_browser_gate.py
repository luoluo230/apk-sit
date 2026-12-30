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

from werkzeug.serving import make_server

from pipeline_browser_cases import check_pipeline_layout
from order_browser_cases import check_orders, check_order_viewer, install_order_assets
from release_console_browser_cases import check_release_console

CORE = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None


def isolated_site(root, password, *, portal_mode="admin"):
    sys.path.insert(0, str(CORE))
    os.environ.update(
        RELEASE_FEISHU_NOTIFY="0",
        UNITY_PROJECT_PATH=str(root / "unity"),
        DATABASE_URL="sqlite://", USE_SQLITE="true", APP_PORTAL_MODE=portal_mode,
        BAAS_STANDALONE="0", PORTAL_SERVER_FRAMEWORKS="all", APK_DEBUG="false",
        ENABLE_DOWNLOAD_FILE_SERVICE="false", ENABLE_BACKGROUND_SCHEDULER="false",
    )
    import config

    config.DATA_DIR = str(root)
    config.Config.APK_DIR = str(root / "apk")
    config.Config.JENKINS_INSTANCES_DIR = str(root / "jenkins_instances")
    config.load_dotenv = lambda *args, **kwargs: None
    from models import db
    from repositories.registry import _db

    _db._db_mod = db

    assert db.__name__ == "models.db_sqlite"
    db.DB_PATH = str(root / "ui.db")
    db.DATA_DIR = str(root)
    db.init_db()
    from app_new import app
    from repositories.admin.users_repo import upsert_user
    from repositories.registry.accessors import save_channel

    save_channel("1001", {"id": "1001", "name": "官方渠道", "apk_subdir": "official", "order": 1})
    upsert_user("林遥", {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
    from data.notifications import add_notification
    from services.company_profile import COMPANY_PROFILE_FILE
    from utils import save_json

    assert Path(COMPANY_PROFILE_FILE).parent == root
    save_json(COMPANY_PROFILE_FILE, {"company_name": "岚屿工作室"})
    for n in range(3):
        add_notification("林遥", "project", f"样板项目更新 {n + 1}")
    return app, db


def seed_project_screen():
    """Populate only the disposable browser database, including real order projections."""
    from datetime import datetime, timedelta
    from models.db import get_cursor
    from repositories.admin.projects_repo import upsert_project

    today = datetime.now()
    rows = [
        ("cloudcape", "云岬来信", "published", "2.4.0", "ios", "林遥", 0, "14:32"),
        ("starpost", "星轨邮局", "artifacts_ready", "1.6.1", "", "方霁", 0, "12:05"),
        ("pineyard", "松风小筑", "draft", "0.9.3", "windows", "顾禾", 0, "09:21"),
        ("nightbay", "夜航观测站", "build_failed", "1.3.0", "ios", "林遥", 1, "18:16"),
        ("sunsetmarket", "落日集市", "ready", "1.0.0", "", "沈雨", 1, "15:48"),
        ("frosttrail", "极地巡游", "published", "3.1.2", "ios", "周予", 4, "10:00"),
    ]
    for index, (pid, name, status, version, extra, owner, days, clock) in enumerate(rows):
        stamp = (today - timedelta(days=days)).strftime("%Y-%m-%dT") + clock + ":00"
        upsert_project(pid, {
            "name": name, "server_mode": "topology", "created_by": owner, "owner": owner,
            "order": index + 1, "updated_at": stamp, "platforms": ["android"] + ([extra] if extra else []),
        })
        with get_cursor() as cur:
            cur.execute(
                "INSERT INTO release_orders (release_order_id,project_id,env_key,channel_id,platform,"
                "version_id,version_name,version_code,status,created_at,updated_at) "
                "VALUES (?,?,?,'1001','android',?,?,'1',?,?,?)",
                ("sample-" + pid, pid, "production" if status == "published" else "testing",
                 pid + "::1", version, status, stamp, stamp),
            )
    return [row[0] for row in rows]


def clear_project_screen(ids):
    from models.db import get_cursor
    from repositories.admin.projects_repo import delete_project

    for pid in ids:
        with get_cursor() as cur:
            cur.execute("DELETE FROM release_orders WHERE release_order_id=?", ("sample-" + pid,))
        if pid != "cloudcape":
            delete_project(pid)


def exercise(page, base, password):
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))

    def slow_response(request):
        from urllib.parse import urlsplit

        duration = request.timing["responseEnd"]
        if duration > 1000 and request.resource_type in ("fetch", "xhr"):
            print(request.method, urlsplit(request.url).path, round(duration), "ms")

    page.on("requestfinished", slow_response)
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
    assert page.goto(base + "/admin").ok
    page.locator(".wb").get_by_text("先选择项目").wait_for()
    ids = seed_project_screen()
    check_workbench(page, base, password, ids)
    assert page.goto(base + "/admin/projects").ok
    page.locator(".pl-card").nth(5).wait_for()
    assert page.locator(".workspace-switch strong").inner_text() == "岚屿工作室"
    assert page.locator(".ops-shell-nav-group small").inner_text() == "3"
    page.mouse.move(0, 0)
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
    check_channels(page, base)
    check_projects(page, base, ids)
    check_pipeline(page, base)
    check_split_assets(page, base)
    check_release_console(page, base, OUT)
    check_orders(page, base, OUT)
    from agent_dispatch_cases import check_dispatch
    check_dispatch(page, base)
    check_order_viewer(page, base, password)
    assert not failures, sorted(set(failures))
    return results


def check_workbench(page, base, password, ids):
    from repositories.admin.users_repo import upsert_user
    from services.admin.user_favorites_service import save_user_favorites

    save_user_favorites("林遥", {"project_favorites": [ids[-1]]})
    assert page.goto(base + "/admin").ok
    page.wait_for_selector("body.p7-shell .wb")
    assert page.locator(".wb-shortcuts a").count() == 6
    assert page.locator(".wb-projects a").count() == 4
    assert f"/{ids[-1]}/overview?env_key=" in page.locator(".wb-projects a").first.get_attribute("href")
    assert page.locator("#panel-notices li").count() == 3
    page.locator("#wb-notices").focus()
    page.keyboard.press("ArrowLeft")
    assert page.locator("#panel-tasks").is_visible()
    assert page.locator("#panel-tasks a").get_attribute("href") == "/admin/my-tasks"
    page.locator("#wb-notices").click()
    assert page.locator("#panel-notices").is_visible()
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), width
        if OUT and width in (1440, 375):
            page.screenshot(path=OUT / f"workbench-{width}.png", full_page=True)
    page.set_viewport_size({"width": 1440, "height": 900})
    for href in page.locator(".wb-shortcuts a,.wb-projects a").evaluate_all("nodes => nodes.map(n => n.href)"):
        response = page.request.get(href)
        assert response.ok and "/login" not in response.url, (href, response.status)
    save_user_favorites("林遥", {"project_favorites": []})
    upsert_user("消息专员", {"role": "user", "allowed_modules": ["notifications"],
                          "password": hashlib.sha256(password.encode()).hexdigest()})
    from data.notifications import add_notification

    for number in range(7):
        add_notification("消息专员", "project", f"通知 {number}")
    limited = page.context.browser.new_page()
    limited.set_default_timeout(10000)
    try:
        limited.goto(base + "/login")
        limited.locator("[name=username]").fill("消息专员")
        limited.locator("[name=password]").fill(password)
        with limited.expect_response(lambda r: r.url.endswith("/login") and r.request.method == "POST"):
            limited.locator("[name=password]").press("Enter")
        limited.wait_for_load_state("load")
        assert limited.goto(base + "/admin").ok
        assert limited.locator(".wb-shortcuts a").all_text_contents() == ["消息中心"]
        assert limited.locator(".wb [role=tab]").count() == 1
        assert not limited.locator(".wb-projects").count()
        more = limited.locator("[data-more]")
        assert limited.locator(".wb li:visible").count() == 5
        more.click()
        assert limited.locator(".wb li:visible").count() == 7
        more.click()
        assert limited.locator(".wb li:visible").count() == 5
        limited.locator(".wb-shortcuts a").click()
        limited.wait_for_url("**/admin/notifications")
    finally:
        limited.close()
    print("Workbench: six widths, keyboard, six shortcuts, favorites and role isolation passed")


def check_channels(page, base):
    from repositories.registry.accessors import get_channel

    page.locator("#p01New").click()
    page.locator("#p01Channels").click()
    modal = page.locator("#channelManageModal")
    modal.locator("#btnSubmitChannelForm:enabled").click()
    assert page.evaluate("document.activeElement.id") == "channelFormId"
    modal.locator("#channelFormId").fill("1001")
    modal.locator("#channelFormName").fill("渠道验证")
    save = modal.locator("#btnSubmitChannelForm")
    save.click()
    modal.get_by_text("渠道 ID 已存在", exact=False).wait_for()
    assert "请求编号" in modal.locator("#channelFeedback").inner_text()
    modal.locator("#channelFormId").fill("qa_channel")
    page.route("**/admin/channels/create", lambda route: route.abort(), times=1)
    save.click()
    modal.get_by_text("操作结果未知", exact=False).wait_for()
    assert get_channel("qa_channel") is None
    modal.locator("#channelReload").click()
    modal.locator("#btnSubmitChannelForm:enabled").wait_for()
    assert modal.locator("#channelFormName").input_value() == "渠道验证"
    save.evaluate("btn => { btn.click(); btn.click(); }")
    row = modal.locator("tr").filter(has_text="qa_channel")
    row.wait_for()
    assert get_channel("qa_channel")["name"] == "渠道验证"
    row.locator(".channel-edit-btn").click()
    modal.locator("#channelFormName").fill("渠道复验")
    save.click()
    row.get_by_text("渠道复验").wait_for()
    assert get_channel("qa_channel")["name"] == "渠道复验"
    for width in (375, 390, 768, 1280, 1440, 1920):
        page.set_viewport_size({"width": width, "height": 844 if width <= 768 else 900})
        assert modal.evaluate("d => d.scrollWidth === d.clientWidth && d.clientWidth <= innerWidth"), width
        assert modal.locator(".p01-modal-scroll").evaluate("d => d.scrollWidth <= d.clientWidth"), width
        if width <= 768:
            for button in (save, row.locator(".channel-delete-btn"), row.locator(".channel-edit-btn")):
                box = button.bounding_box()
                assert min(box["height"], box["width"]) >= 44, (width, box)
        row.evaluate("tr => tr.scrollIntoView({block:'center',behavior:'instant'})")
        assert row.evaluate("""tr => {
            const r = tr.getBoundingClientRect(), view = tr.closest('.p01-modal-scroll').getBoundingClientRect();
            return r.top >= view.top && r.bottom <= view.bottom;
        }"""), width
        if OUT:
            page.screenshot(path=OUT / f"channels-{width}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    remove = row.locator(".channel-delete-btn")
    remove.click()
    page.locator("dialog.p7-confirm").wait_for()
    page.keyboard.press("Escape")
    assert remove.evaluate("button => document.activeElement === button")
    remove.click()
    page.locator("dialog.p7-confirm").get_by_role("button", name="删除").click()
    row.wait_for(state="detached")
    assert get_channel("qa_channel") is None and get_channel("1001")
    assert page.request.get(base + "/admin/channels").ok
    modal.locator("[data-close-modal]").click()


def check_split_assets(page, base):
    from html.parser import HTMLParser
    from urllib.parse import urlsplit

    class Assets(HTMLParser):
        def __init__(self):
            super().__init__()
            self.paths = set()

        def handle_starttag(self, tag, attrs):
            if tag not in {"link", "script"}:
                return
            values = dict(attrs)
            url = values.get("src" if tag == "script" else "href") or ""
            if url.startswith("/static/") and urlsplit(url).path.endswith((".js", ".css")):
                self.paths.add(url)

    report = {}
    for path, required in (
        ("/admin/projects", "project_list.js"),
        ("/admin/projects/nightbay/versions?env_key=production", "project_versions_workspace.js"),
        ("/admin/projects/nightbay/agent-detail?env_key=production&agent_id=isolated", "ops_platform_agent_detail.js"),
    ):
        response = page.request.get(base + path, max_redirects=0)
        assert response.status == 200, (path, response.status)
        parser = Assets()
        parser.feed(response.text())
        assert required in {Path(urlsplit(src).path).name for src in parser.paths}, (path, parser.paths)
        report[path] = {}
        for src in sorted(parser.paths):
            asset = page.request.get(base + src, max_redirects=0)
            kind = "javascript" if urlsplit(src).path.endswith(".js") else "css"
            assert asset.status == 200 and kind in asset.headers["content-type"], (src, asset.status)
            assert asset.body().strip(), src
            report[path][src] = asset.status
    if OUT:
        (OUT / "split-assets.json").write_text(json.dumps(report, indent=2), encoding="utf8")


def check_projects(page, base, ids):
    page.locator(".pl-card").first.wait_for()
    assert not page.locator("#plCsv").is_visible()
    badges = page.locator(".pl-card .pl-badge").all_text_contents()
    assert badges == ["已上线", "验收中", "开发中", "打包失败", "待上线", "已上线"], badges
    if OUT:
        page.mouse.move(0, 0)
        page.evaluate("document.activeElement.blur()")
        page.screenshot(path=OUT / "01-projects.png")
    page.locator("#p01Search").fill("未命名新作")
    page.locator("#p01Search").blur()
    page.get_by_text("没有匹配的项目", exact=True).wait_for()
    if OUT:
        page.screenshot(path=OUT / "01-projects-empty.png")
    page.locator("#plClearQuery").click()
    assert page.locator(".pl-card").count() == 6
    assert page.evaluate("document.activeElement.id") == "p01Search"
    page.locator("#p01Search").fill("未命名新作")
    page.locator("#p01ResetFilters").click()
    page.locator("[data-view=table]").click()
    page.locator("#p01TableBody a").first.wait_for()
    page.locator("[data-view=card]").click()
    clear_project_screen(ids)
    page.reload()
    page.locator(".pl-card").first.wait_for()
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
    from data.builds import load_jenkins_instances, save_jenkins_instances

    original = load_jenkins_instances()
    save_jenkins_instances([{"id": "sample-pool", "name": "华东构建池", "port": 8082,
                             "status": "running", "jobs": ["duskbay-android"]}])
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
            page.locator('[name=env]').select_option("testing")
            page.locator('[name=channel]').select_option("1001")
            page.locator('[name=platform]').select_option("android")
        if index == 2:
            page.locator("[name=git]").fill("https://git.example.com/lanyu/duskbay.git")
            page.locator("[name=unity]").fill("E:/games/duskbay")
            page.locator("[name=instance]").select_option("sample-pool")
            assert page.locator("[name=job]").input_value() == "duskbay-android"
        for width in (375, 390, 768, 1280, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), (index, width)
        if OUT:
            page.screenshot(path=OUT / f"01-wizard-{index+1}.png")
        if index < 3:
            page.locator("#obNext").click()
    assert page.locator("#obBuild").is_enabled()
    assert "duskbay-android" in page.locator(".ob-review").last.inner_text()
    page.locator("[data-edit='2']").click()
    page.locator("[name=instance]").select_option("")
    page.locator("#obNext").click()
    assert page.locator("#obBuild").is_disabled()
    assert page.locator("#obCreate").is_enabled()
    save_jenkins_instances(original)
    page.locator("[data-edit='1']").click()
    assert page.locator("[name=tier]:checked").input_value() == "S"
    page.locator("#obNext").click()
    page.locator("#obNext").click()
    page.locator("[data-edit='0']").click()
    with page.expect_response("**/admin/projects/upload-icon") as invalid:
        page.locator("#obFile").set_input_files({"name":"bad.png", "mimeType":"image/png", "buffer":b"bad"})
    assert invalid.value.status == 400
    page.get_by_text("无法读取图片", exact=False).wait_for()
    icon = CORE / "tests/fixtures/mobile/icon.png"
    with page.expect_response("**/admin/projects/upload-icon") as upload:
        page.locator("#obFile").set_input_files(icon)
    assert upload.value.ok
    uploaded = upload.value.json()["url"]
    assert page.request.get(base + uploaded).body() == icon.read_bytes()
    for _ in range(3):
        page.locator("#obNext").click()
    with page.expect_response("**/api/admin/projects/onboard") as request:
        page.locator("#obCreate").click()
    assert request.value.ok, request.value.json().get("error")
    from repositories.admin import versions_repo
    from repositories.admin.projects_repo import get_project
    assert get_project("duskbay")["icon"] == uploaded
    assert versions_repo.list_versions("duskbay")[0]["env_key"] == "testing"
    page.wait_for_url(base + "/admin/projects")
    page.locator('[data-project-id="duskbay"]').wait_for()
    assert page.goto(base + "/admin/projects/new/wizard").ok
    page.locator("[name=game]").fill("夜航观测站")
    page.locator("[name=pid]").fill("duskbay")
    page.locator("#obNext").click()
    page.locator('[name=mode][value=topology]').check()
    assert page.locator("#obCapacity").is_hidden()
    page.locator("[name=env]").select_option("production")
    for _ in range(2):
        page.locator("#obNext").click()
    with page.expect_response("**/api/admin/projects/onboard") as conflict:
        page.locator("#obCreate").click()
    assert conflict.value.status == 409
    page.wait_for_selector("[name=pid]:focus")
    page.locator("[name=pid]").fill("nightbay")
    with page.expect_response("**/admin/projects/upload-icon") as uploaded_icon:
        page.locator("#obFile").set_input_files(CORE / "static/project_list_3.webp")
    assert uploaded_icon.value.ok
    for _ in range(3):
        page.locator("#obNext").click()
    page.locator("#obCreate").click()
    page.wait_for_url(base + "/admin/projects")
    page.locator('[data-project-id="nightbay"]').wait_for()
    assert len(versions_repo.list_versions("nightbay")) == 1
    assert len(versions_repo.list_versions("duskbay")) == 1


def check_pipeline(page, base):
    endpoint = base + "/admin/projects/nightbay/versions?env_key=production&channel_id=1001&platform=android"
    if OUT:
        def capture_loading(route):
            page.screenshot(path=OUT / "02-pipeline-loading.png")
            try:
                check_pipeline_layout(page, OUT, "loading")
            finally:
                route.continue_()

        page.route("**/version-groups?**", capture_loading, times=1)
    # Navigation includes the intentional loading-state capture above.
    assert page.goto(endpoint, wait_until="domcontentloaded", timeout=30000).ok
    wait_pipeline(page, '#versionGroups[aria-busy="false"]')
    assert page.locator(".vw-track").count(), page.locator("#versionGroups").inner_text()
    for width in (1920, 1280, 768, 390, 375, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        if OUT:
            page.screenshot(path=OUT / f"02-pipeline-{width}.png")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), width
    page.locator(".vw-select").click()
    page.locator(".vw-matrix summary").click()
    page.locator("[data-matrix] button").first.wait_for()
    page.keyboard.press("Escape")
    page.locator("#btnCreateVersionGroup").click()
    page.locator('[name="version_name"]').fill("1.3.0")
    page.locator('#vwDialog [type="submit"]').click()
    page.locator(".vw-select", has_text="1.3.0").wait_for()
    page.locator(".vw-select").click()
    star = page.locator("#vwDialog .pm-page-star")
    for label in ("取消收藏", "收藏页面"):
        with page.expect_response("**/api/user/favorites/toggle-page") as event:
            star.click()
        assert event.value.ok
        star.get_by_text(label, exact=True).or_(page.locator("#vwDialog .pm-page-star", has_text=label)).first.wait_for()
    page.locator("#versionSearch").fill("1.3.0")
    page.get_by_text("添加 VersionCode", exact=True).last.click()
    page.locator('[name="version_code"]').fill("25001")
    page.locator('#vwDialog [type="submit"]').click()
    page.locator('#vwDialog [name="owner"]').fill("林遥")
    page.locator('#vwDialog [name="reason"]').fill("验证发版信息保存")
    page.locator('#vwDialog [name="release_description"]').fill("隔离环境内验收")
    page.locator('#vwDialog [name="release_window"]').fill("2026-12-29T10:00")
    from pipeline_browser_cases import check_missing_baseline

    check_missing_baseline(page)
    with page.expect_response(lambda r: (r.request.method == "PATCH" and "/release-orders/" in r.url)
                              or ("/ensure-release-order" in r.url and not r.ok), timeout=31000) as changed:
        page.locator('#vwDialog [type="submit"]').click()
    assert changed.value.ok, (changed.value.status, changed.value.text()[:350])
    wait_pipeline(page, ".vw-release")
    check_pipeline_states(page, base)


def wait_pipeline(page, selector):
    # The UI uses a 30 s request timeout. CI must observe the resulting error state too.
    try:
        page.locator(selector).wait_for(timeout=31000)
    except Exception:
        if OUT:
            page.screenshot(path=OUT / "pipeline-error.png")
        for selector in ("#vwDialog [role=alert]", ".p7-notice", "#versionGroups"):
            print(selector, page.locator(selector).all_inner_texts()[:2])
        raise


def check_pipeline_states(page, base):
    from config import Config
    from repositories.admin import versions_repo
    from services.release.order_crud import _transition, list_release_orders

    orders = list_release_orders("nightbay", sync_builds=False)
    assert len(orders) == 1 and orders[0]["reason"] == "验证发版信息保存"
    order = orders[0]
    assert order["payload"]["rollback_baseline_bundle_id"] == "gate-previous"
    oid = order["release_order_id"]
    rows = versions_repo.list_versions("nightbay")
    row = next(item for item in rows if str(item["version_code"]) == "25001")
    from pipeline_browser_cases import archive_build, check_history, check_version_guards

    check_version_guards(page, row)

    previous = {**row, "id": "nightbay::e0240000", "version_code": "25000"}
    rows.append(previous)
    versions_repo.save_versions("nightbay", rows)
    archive_build(previous, 8419, "SUCCESS", "12:21", 473)
    archive_build(row, 8421, "FAILURE", "13:52", 137)
    # Exercise the real state machine against isolated fixture data. Never submit a Jenkins job.
    _transition("nightbay", oid, "林遥", "building", "build_requested")
    page.route("**/release-orders/*?view=build", lambda route: route.abort(), times=1)
    page.reload()
    retry_status = page.locator(".vw-result .p7-task button")
    retry_status.wait_for()
    panel = page.locator(".vw-result .p7-task")
    assert "连接中断" in panel.inner_text()
    assert page.locator("#versionGroups .vw-tag").inner_text() == "结果未知"
    assert page.evaluate("""async () => {
      const host = document.createElement("div");
      document.body.append(host);
      let attempt = 0;
      const phases = ["accepted", "running", "unknown", "success"];
      const stop = PortalTask.watch(host, async () => {
        if (++attempt === 3) throw new TypeError("中断");
        return {phase: phases[attempt - 1]};
      }, 10);
      try {
        for(let i = 0; i < 100 && !host.querySelector("button"); i++)
          await new Promise(resolve => setTimeout(resolve, 10));
        if (!host.querySelector("time") || host.querySelector("progress")) return false;
        host.querySelector("button").click();
        await new Promise(resolve => setTimeout(resolve, 40));
        return attempt === 4 && host.dataset.tone === "success" && !host.querySelector("button");
      } finally { stop(); host.remove(); }
    }""")
    if OUT:
        page.screenshot(path=OUT / "pipeline-interrupted.png")
    retry_status.click()
    retry_status.wait_for()
    assert panel.locator("strong").inner_text() == "结果未知"
    assert panel.locator("progress,time").count() == 0
    _transition("nightbay", oid, "林遥", "build_failed", "build_failed",
                {"failure_summary": "构建节点断开连接", "build_number": 8421})
    retry_status.click()
    wait_pipeline(page, '[data-do="retry"]')
    if OUT:
        page.screenshot(path=OUT / "02-pipeline-retry.png")
    check_pipeline_layout(page, OUT, "retry")
    check_history(page)
    page.locator('[data-do="retry"]').click()
    page.locator("dialog[open] [type=checkbox]").wait_for()
    page.keyboard.press("Escape")
    assert list_release_orders("nightbay", sync_builds=False)[0]["status"] == "build_failed"
    path = Path(Config.APK_DIR) / "nightbay-1.3.0-25001.apk"
    path.parent.mkdir(parents=True, exist_ok=True)
    # Sparse transport fixture only. This file cannot be installed.
    with path.open("wb") as output:
        output.write(b"browser-gate isolated download fixture")
        output.truncate(round(186.4 * 1024 * 1024))
    archive_build(row, 8422, "SUCCESS", "14:08", 523)
    row.update(apk_path=path.name, apk_status="found", apk_download={"build_number": 8422})
    versions_repo.save_versions("nightbay", rows)
    _transition("nightbay", oid, "林遥", "artifacts_ready", "artifacts_ready")
    page.reload()
    wait_pipeline(page, '#versionGroups[aria-busy="false"]')
    assert page.locator('[data-do="accept"]').count(), page.locator("#versionGroups").inner_text()
    if OUT:
        page.screenshot(path=OUT / "02-pipeline-acceptance.png")
    check_pipeline_layout(page, OUT, "acceptance")
    page.locator('[data-do="accept"]').click()
    page.locator('[name=note]').fill("浏览器验收写回测试")
    page.locator('[data-do="passed"]').click()
    wait_pipeline(page, '[data-do="release"]')
    updated = versions_repo.list_versions("nightbay")
    assert any(item.get("client_acceptance", {}).get("status") == "passed" for item in updated)
    from pipeline_browser_cases import check_deep_links, check_group_save

    check_deep_links(page, base, row, path)
    check_group_save(page, base, row)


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
    stalled = []
    page.route("**/health", lambda route: stalled.append(route))
    try:
        for method in ("GET", "POST"):
            error = page.evaluate("""method => PortalUI.request('/health', {method, timeout: 100})
                .catch(e => ({message:e.message, timedOut:e.timedOut}))""", method)
            assert error["timedOut"] and "超时" in error["message"]
            assert ("结果未知" in error["message"]) == (method == "POST")
        assert len(stalled) == 2
    finally:
        page.unroute("**/health")
        for route in stalled:
            route.abort()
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
    from playwright.sync_api import sync_playwright

    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root, sync_playwright() as pw:
        password = secrets.token_urlsafe()
        # Detail diagnostics probe the catalog and manifests on the backend.
        # Keep missing artifacts on this same temporary host, away from the default CDN.
        def serve(environ, start_response):
            return app(environ, start_response)

        server = make_server("127.0.0.1", 0, serve, threaded=True)
        base = f"http://127.0.0.1:{server.server_port}"
        os.environ.update(COMMERCIAL_RESOURCE_SERVER_URL=base + "/test-assets", NO_PROXY="127.0.0.1")
        app, db = isolated_site(Path(root), password)
        from services.commercial_release_plan import DEFAULT_RESOURCE_SERVER

        assert DEFAULT_RESOURCE_SERVER == base + "/test-assets"
        install_order_assets(app)
        app.add_url_rule("/test-assets/<path:filename>", "missing_test_artifact", lambda filename: ("", 404))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.set_default_timeout(6000)
            results = exercise(page, base, password)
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
