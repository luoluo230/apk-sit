"""Browser checks for platform administration. Use only a new disposable app."""
from pathlib import Path
import json
import logging
import secrets
import sys
import tempfile
from threading import Thread

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from topology_browser_gate import login
from workstation_browser_gate import isolated_site

PID = "teamqa"
USER = "platformqa"


def check_account(page, base, password, out):
    page.goto(base + "/admin/users")
    assert page.url.endswith("/admin/users")
    page.locator('button[onclick*="addUserForm"]').first.click()
    page.fill("#newUsername", USER)
    page.fill("#newPassword", password)
    page.select_option("#newRole", "user")
    page.uncheck("#newUserAllModules")
    page.check('#newUserModulesList input[value="projects"]')
    with page.expect_response("**/admin/users/create") as created:
        page.click("#addUserForm button[type=submit]")
    assert created.value.ok, created.value.status
    page.fill("#userSearch", USER)
    edit = page.locator(f'tr[data-username="{USER}"] button[data-action="edit"]')
    edit.click()
    page.check('#editModulesList input[value="gm_ops"]')
    page.check('#editModulesList input[value="docs"]')
    page.check('#editModulesList input[value="reports"]')
    page.check('#editModulesList input[value="dashboard"]')
    page.check('#editModulesList input[value="approval"]')
    page.check('#editModulesList input[value="notifications"]')
    with page.expect_response("**/admin/users/update") as saved:
        page.click('button[onclick="saveEditUser()"]')
    assert saved.value.ok, saved.value.status
    page.reload()
    edit.click()
    page.wait_for_selector("#editUserModal", state="visible")
    assert page.is_checked('#editModulesList input[value="gm_ops"]')
    page.screenshot(path=out / "account.png")
    page.reload()
    row = page.locator(f'tr[data-username="{USER}"]')
    row.locator("summary").click()
    row.locator('button[data-action="password"]').click()
    replacement = secrets.token_urlsafe(22)
    page.fill("#resetPwdNew", replacement)
    with page.expect_response("**/admin/users/reset-password") as reset:
        page.click('button[onclick="submitResetPwd()"]')
    assert reset.value.ok
    from repositories.admin.users_repo import verify_password
    assert verify_password(USER, replacement) and not verify_password(USER, password)
    print("account created and permissions reloaded", flush=True)
    return replacement


def check_members(page, peer, base, password, out):
    from repositories.admin.projects_repo import upsert_project, get_project
    from server_frameworks.topology_plane import open_topology
    upsert_project(PID, {"name": "协作验收", "game_id": PID, "created_by": "林遥",
                         "server_mode": "topology", "status": "active", "detail": "保留详情", "phase": "alpha"})
    open_topology(PID, "development", "team-qa", "协作测试", "林遥")
    scope = dict(project_id=PID, env_key="development", topology_id="team-qa")
    login(peer, base, password, USER)
    api = base + "/api/ops-platform/topology"

    def check_role(name, read, write):
        got = peer.request.get(api, params=scope)
        update = peer.request.post(api + "/workbench-mode", data={**scope, "workbench_mode": "edit"})
        print(name, got.status, update.status, flush=True)
        assert (got.status, update.status) == (read, write), update.text()[:180]
        if write == 200:
            assert update.json()["workbench_mode"] == "edit" and not got.json()["topology"]["nodes"]

    check_role("outside", 403, 403)
    page.goto(base + f"/admin/projects/{PID}/settings?tab=members")
    assert "settings?tab=members" in page.url
    page.locator("#settingsMemberList").get_by_text("林遥").first.wait_for()
    page.fill("#settingsInviteUsername", USER)
    page.select_option("#settingsInviteRole", "viewer")
    role = page.locator(f'[data-member-role][data-username="{USER}"]')
    with page.expect_response("**/admin/projects/update") as invited:
        page.click("#settingsInviteBtn")
    assert invited.value.ok, invited.value.json().get("error")
    role.wait_for()
    check_role("viewer", 200, 403)
    config_url = f"/api/admin/projects/{PID}/version-groups/platform-config"
    assert peer.request.get(base + config_url).status == 400
    target = "?version_name=1.0.0&env_key=development&platform=android"
    assert peer.request.get(base + config_url + target).status == 200
    change = {"id": PID, "member_change": {"username": USER, "previous": "viewer", "role": "editor"}}
    def post_change(actor):
        return actor.evaluate("""async data => (await fetch('/admin/projects/update', {
            method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
        })).status""", change)
    peer.goto(base + "/admin/projects/" + PID + "/settings?tab=members")
    assert peer.evaluate("""async url => (await fetch(url, {method:'PUT',
        headers:{'Content-Type':'application/json'}, body:'{}'})).status""", config_url) == 403
    assert post_change(peer) == 403
    with page.expect_response("**/admin/projects/update") as updated:
        role.select_option("editor")
    assert updated.value.ok
    page.reload()
    assert role.input_value() == "editor"
    check_role("editor", 200, 200)
    assert post_change(page) == 409
    page.screenshot(path=out / "members.png")
    remove = page.locator(f'[data-member-remove][data-username="{USER}"]')
    remove.click()
    page.locator("dialog.p7-confirm").get_by_text("取消").click()
    check_role("cancel", 200, 200)
    remove.click()
    with page.expect_response("**/admin/projects/update") as removed:
        page.locator("dialog.p7-confirm button[data-tone=danger]").click()
    assert removed.value.ok
    role.wait_for(state="detached")
    check_role("removed", 403, 403)
    assert peer.request.get(base + config_url + target).status == 403
    editor_path = base + "/admin/site-config/editor/dev"
    assert peer.goto(editor_path).status == 200
    assert peer.locator("#saveLayoutBtn").is_disabled()
    assert "仅供预览" in peer.locator("#saveStatus").inner_text()
    assert peer.evaluate("""async path => (await fetch(path + '/save', {method:'POST',
        headers:{'Content-Type':'application/json','X-CSRFToken':document.querySelector('meta[name="csrf-token"]').content},
        body:'{}'})).status""", editor_path) == 403
    peer.goto(base + "/admin/projects")
    print("Editor read-only preview and write denial PASS", flush=True)
    assert get_project(PID)["detail"] == "保留详情" and get_project(PID)["phase"] == "alpha"


def check_admin_flows(page, base):
    from repositories.registry.accessors import save_channel
    from repositories.admin.projects_repo import get_project
    from services.test_device_service import resolve_stage_for_device

    def post(path, data, expected=200):
        response = page.evaluate("""async ([path, data]) => {
          const res = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
              body: JSON.stringify(data)});
          return [res.status, await res.json()];
        }""", [path, data])
        assert response[0] == expected, (path, response[0])
        return response[1]

    project = f"/admin/projects/{PID}"
    save_channel("qa1", {"id": "qa1", "name": "协作验收"})
    post(project + "/channels/add", {"channel_id": "qa1"})
    assert "qa1" in get_project(PID)["channels"]
    post(project + "/channels/add", {"channel_id": "qa1"}, 409)
    for action, disabled in (("disable", True), ("enable", False)):
        post(project + "/channels/" + action, {"channel_id": "qa1"})
        assert ("qa1" in get_project(PID)["disabled_channels"]) == disabled
    devices = "/api" + project + "/test-devices"
    post(devices, {"device_id": "qa", "stage": "invalid"}, 400)
    post(devices, {"device_id": "qa", "stage": "dev"})
    assert resolve_stage_for_device(PID, "qa") == "dev"
    assert page.request.get(base + devices).json()["devices"][0]["device_id"] == "qa"
    print("channel, device readback", flush=True)
    for action in ("approve", "reject"):
        aid = post("/admin/approval/create", {"submission_id": secrets.token_hex(16), "type": "version_publish", "target_id": "qa-" + action,
                                              "project_id": PID})["id"]
        url = "/admin/approval/" + aid + "/" + action
        post(url, {"comment": "隔离验收"})
        post(url, {}, 409)
        from repositories.admin.approvals_repo import find_approval
        assert find_approval(aid)["status"] == ("approved" if action == "approve" else "rejected")
    print("approval, rejection and duplicate decisions", flush=True)
    tasks = project + "/tasks"
    post(tasks + "/create", {"title": ""}, 400)
    task_id = post(tasks + "/create", {"title": "协作验收任务"})["task_id"]
    rows = page.request.get(base + tasks + "/list").json()["tasks"]
    revision = next(t["revision"] for t in rows if t["id"] == task_id)
    post(tasks + "/" + task_id + "/update-status", {"status": "in_progress", "expected_revision": revision})
    rows = page.request.get(base + tasks + "/list").json()["tasks"]
    assert any(t["id"] == task_id and t["status"] == "in_progress" for t in rows)
    print("task progress persisted", flush=True)
    from repositories.admin import settings_repo
    page.goto(base + "/admin/settings")
    secret = "https://example.invalid/" + secrets.token_hex(10)
    field = page.locator("#settingsForm [name=webhook_url]")
    field.fill(secret)
    for i, expected in enumerate((secret, secret, "")):
        if i == 1:
            page.fill("#settingsForm [name=LOGIN_ATTEMPTS_LIMIT]", "7")
        if not expected:
            page.check("#clearWebhook")
        with page.expect_response("**/admin/settings/save") as saved:
            page.click("#settingsForm button[type=submit]")
        assert saved.value.ok and settings_repo.get("webhook_url") == expected, saved.value.status
        assert secret not in page.reload().text()
    post("/admin/settings/save", {"LOGIN_ATTEMPTS_LIMIT": "0"}, 400)
    print("settings replace, retain, clear, reject, no secret in HTML", flush=True)


def check_editor(page, base, out):
    page.goto(base + "/admin/site-config/editor/dev")
    before = page.locator("article.editor-card").count()
    assert before > 0
    page.click("#cloneModuleBtn")
    assert page.locator("article.editor-card").count() == before + 1
    page.get_by_text("返回站点配置", exact=True).first.click()
    page.goto(base + "/admin/site-config/editor/dev")
    assert page.locator("article.editor-card").count() == before
    print("editor preview, clone, leave without saving", flush=True)
    mode = page.locator("#layoutMode")
    next_mode = "flow" if mode.input_value() == "visual" else "visual"
    mode.select_option(next_mode)
    page.locator("#toggleModuleBtn").click()
    page.locator("#bringForwardBtn").click()
    save = page.locator("#saveLayoutBtn")
    url = "**/admin/site-config/editor/dev/save"
    page.route(url, lambda route: route.abort(), times=1)
    save.click()
    page.wait_for_function("document.getElementById('saveStatus').textContent.includes('重试')")
    assert mode.input_value() == next_mode
    with page.expect_response(url) as saved:
        save.click()
    assert saved.value.ok
    expected = saved.value.request.post_data_json["home_modules"][0]
    page.reload()
    assert mode.input_value() == next_mode
    current = page.evaluate("initialModules[0]")
    assert current["enabled"] == expected["enabled"] and current["layout"]["z"] == expected["layout"]["z"]
    page.screenshot(path=out / "editor.png")
    from editor_layout_cases import check_layout
    check_layout(page, out)
    print("editor failure, retry, visibility, z order and layout reloaded", flush=True)


def check_release_scope(page, peer, base, out):
    from models.db import get_cursor
    from repositories import release_orders, release_publication
    from repositories.registry.version_row_repo import get_version_row_repository
    from services.release.bundle_service import find_active_bundle
    from services.release.order_crud import get_release_order
    from services.release.storage import find_scope, upsert_scope

    sid = "teamqa-dev"
    api = f"/api/projects/{PID}/scopes/{sid}/"
    scope = dict(project_id=PID, scope_id=sid, env_key="development", channel_id="qa1", platform="android")
    upsert_scope({**scope, "active_bundle_id": ""})
    for code in ("1", "2"):
        order, bid = "order-" + code, "pkg-" + code
        now = "2026-12-29T15:00:0" + code
        version = {**scope, "id": PID + "::" + code, "version_name": "1.0." + code, "version_code": code}
        get_version_row_repository().save(version["id"], PID, version)
        release_orders.insert(order_id=order, project_id=PID, env_key="development", channel_id="qa1",
                              platform="android", version=version, scope=scope, binding={}, status="publishing",
                              reason="test", record_payload={}, actor="林遥", now=now)
        bundle = {**scope, "bundle_id": bid, "publish_status": "published", "release_order_id": order,
                  "server": {"topology_id": "team-qa", "runtime_run_id": "run"},
                  "client": {"platform": "android", "version_name": version["version_name"], "version_code": code}}
        release_publication.publish(get_release_order(PID, order), bundle, "林遥", now)
        with get_cursor() as cur:
            cur.execute("UPDATE release_orders SET status='verified' WHERE release_order_id=?", (order,))

    def post(action, data, status=200, actor=page):
        result = actor.evaluate("""async ([path,data])=>{
            const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},
                body:JSON.stringify(data)});
            return [res.status,await res.json()];
        }""", [api + action, data])
        assert result[0] == status, (action, result[0], result[1].get("error"))
        return result[1].get("data")

    target = dict(bundle_id="pkg-1", expected_active_bundle_id="pkg-2")
    post("publish-bundle", target, 400)
    post("publish-bundle", dict(target, mode="rollback"), 400)
    post("publish-bundle", dict(target, release_order_id="order-2"), 400)
    target["release_order_id"] = "order-1"
    post("publish-bundle", target, 403, peer)
    assert post("publish-bundle", target)["status"] == "published"
    assert post("publish-bundle", dict(target, expected_active_bundle_id="pkg-1"))["status"] == "already_active"
    post("unpublish", {}, 400)
    post("unpublish", {"expected_active_bundle_id": "pkg-2"}, 400)
    assert find_scope(sid)["active_bundle_id"] == "pkg-1"
    assert get_version_row_repository().get(PID + "::1")["active_bundle_id"] == "pkg-1"
    print("HTTP order match, switch, duplicate, stale withdrawal and permission checks", flush=True)
    page.goto(base + f"/admin/projects/{PID}/versions?env_key=development&channel_id=qa1&platform=android&version_name=1.0.1&version_id=teamqa%3A%3A1")
    withdraw = page.locator('[data-do="withdraw"]')
    withdraw.wait_for()
    for width in (1440, 1280, 1920, 768, 375, 390):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), width
    page.set_viewport_size({"width": 1440, "height": 900})
    withdraw.click()
    modal = page.locator("dialog.p7-confirm[open]")
    assert "pkg-1" in modal.inner_text()
    modal.get_by_text("取消").click()
    assert find_scope(sid)["active_bundle_id"] == "pkg-1"
    withdraw.click()
    modal.locator("input").fill("隔离撤下检查")
    page.screenshot(path=out / "withdraw.png")
    with page.expect_response("**/unpublish") as result:
        modal.locator("button[data-tone=danger]").click()
    assert result.value.ok and result.value.json()["data"]["revoked_bundle_id"] == "pkg-1"
    page.reload()
    page.get_by_text("已下线", exact=True).first.wait_for()
    assert not withdraw.count() and not find_active_bundle(sid, platform="android")
    assert not find_scope(sid)["active_bundle_id"]
    assert get_version_row_repository().get(PID + "::1")["active_bundle_id"] == ""
    post("unpublish", {"expected_active_bundle_id": "pkg-1"}, 400)
    print("withdrawal cancelled, confirmed, no fallback after refresh", flush=True)



def check_build_settings(page, base, out):
    project = f"/admin/projects/{PID}"
    page.goto(base + "/admin/jenkins")
    payload = dict(version_name="2.0.0", env_key="development", platform="wechat_minigame")
    record = page.evaluate("""async data => (await fetch('/admin/projects/teamqa/version-groups/create', {
        method: 'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(data)
    })).json()""", payload)
    assert not record.get("error"), record.get("error")
    from urllib.parse import urlencode
    url = base + project + "/version-groups/build-config?" + urlencode(payload)
    with page.expect_response("**/version-groups/platform-config?**", timeout=9000) as loaded:
        page.goto(url)
    assert loaded.value.ok
    page.click('[data-section-tab="artifact"]')
    page.fill("#wxProjectNameInput", "隔离小游戏")
    with page.expect_response("**/version-groups/platform-config", timeout=9000) as saved:
        page.click("#btnSaveBuildConfig")
    assert saved.value.ok, saved.value.status
    page.reload()
    page.wait_for_function("document.querySelector('#wxProjectNameInput').value === '隔离小游戏'")
    page.screenshot(path=out / "build.png")
    print("WeChat version group settings saved and reloaded", flush=True)
    for env in ("development", "testing"):
        with page.expect_response("**/environments/" + env + "/runtime-overview**") as overview:
            page.goto(base + project + "/environments/" + env + "/runtime")
        assert overview.value.ok, overview.value.status
        assert page.locator("[data-runtime-page]").get_attribute("data-env-key") == env
        with page.expect_response("**/environments/" + env + "/runtime-overview**"):
            page.click("#p16RefreshBtn")
    print("runtime development and testing refresh", flush=True)


def check_surfaces(page, base, out, document, app):
    from urllib.parse import urlsplit
    from platform_surfaces import performance_routes, surface_paths, check_portal_components
    router = app.url_map.bind("127.0.0.1")
    destinations = {int(key[:2]): url.format(document=document.split("/")[-1])
                    for key, url in performance_routes(PID)[1].items()}
    paths = surface_paths(PID, document)
    results = []
    errors = []
    page.on("pageerror", lambda error: errors.append(type(error).__name__))
    page.on("response", lambda resp: errors.append(resp.status) if resp.status >= 500 else None)
    for index, path in enumerate(paths):
        errors.clear()
        page.set_viewport_size({"width": 1440, "height": 900})
        rule, _ = router.match(urlsplit(path).path, method="GET", return_rule=True)
        row = {"path": path, "overflow": {}, "index": index, "rule": rule.rule,
               "endpoint": rule.endpoint, "widths": [], "expected": destinations[index]}
        try:
            response = page.goto(base + path, wait_until="domcontentloaded", timeout=10000)
            row.update(status=response.status, destination=urlsplit(page.url).path)
            assert page.url.startswith(base + "/") and row["destination"] == row["expected"]
            if path.startswith("/admin/jenkins/"):
                assert "缺少实例编号" in page.locator("body").inner_text()
            page.wait_for_timeout(300)
            row["dom_ms"] = page.evaluate("Math.round(performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd)")
            if response.headers.get("content-type", "").startswith("text/html") and "/site-config/editor/" not in path:
                row["components"] = check_portal_components(page)
                assert not row["components"]["violations"], row["components"]
            for width in (1440, 1280, 1920, 768, 375, 390):
                page.set_viewport_size({"width": width, "height": 900})
                page.evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))")
                delta = page.evaluate("document.documentElement.scrollWidth-innerWidth")
                if delta:
                    row["overflow"][width] = delta
                    row["offenders"] = page.evaluate("""[...document.querySelectorAll('body *')]
                        .filter(el=>el.getBoundingClientRect().right>innerWidth+1)
                        .slice(0,12).map(el=>[el.tagName, el.className?.toString().slice(0,50)])""")
                row["widths"].append(width)
                if width == 375:
                    spacer = page.evaluate("""() => {
                        const heading = document.querySelector('.ops-page-head-main');
                        return heading ? heading.offsetHeight - heading.querySelector('h1').offsetHeight : 0;
                    }""")
                    assert spacer < 120, f"unexpected mobile header space: {spacer}px"
                if width in (1440, 375):
                    page.screenshot(path=out / f"surface-{index}-{width}.png")
        except Exception as exc:
            row["failure"] = type(exc).__name__
        row["errors"] = errors.copy()
        results.append(row)
        print(row, flush=True)
        (out / "matrix.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    page.set_viewport_size({"width": 1440, "height": 900})
    assert all(r.get("status") == 200 and not r.get("failure") and not r["errors"]
               and not r["overflow"] for r in results), "see matrix.json"


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root, sync_playwright() as pw:
        password = secrets.token_urlsafe()
        app, db = isolated_site(Path(root), password, portal_mode="all" if "--editor-home" in sys.argv else "admin")
        from config import Config
        Config.DOCS_ATTACHMENTS_DIR = str(Path(root) / "attachments")
        Config.WORKSPACE_BASE_DIR = str(Path(root) / "workspaces")
        server = make_server("127.0.0.1", 0, app, threaded=True)
        base = f"http://127.0.0.1:{server.server_port}"
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(5500)
        page.set_default_navigation_timeout(30000)
        page.on("pageerror", lambda err: print("PAGE ERROR", str(err)[:160], flush=True))
        try:
            if "--notifications" in sys.argv:
                from platform_notification_cases import check_notifications
                check_notifications(page, base, password, out)
                return
            if "--roles" in sys.argv:
                from platform_role_cases import run_role_matrix
                run_role_matrix(browser, base, password, out)
                return
            login(page, base, password)
            if "--static-assets" in sys.argv:
                from portal_asset_cases import check_admin_assets
                check_admin_assets(page, base, out)
                return
            if "--products" in sys.argv:
                from product_admin_cases import check_products
                check_products(browser, page, base, out, Path(root))
                return
            if "--workspace" in sys.argv:
                from personal_workspace_cases import check_workspace
                check_workspace(browser, page, base, password, out)
                return
            if "--infra" in sys.argv:
                from infra_browser_cases import check_infra
                check_infra(page, base, out)
                return
            if "--devices" in sys.argv:
                from platform_device_cases import check_devices
                check_devices(browser, page, base, password, out)
                return
            if "--search" in sys.argv:
                from platform_search_cases import check_search
                check_search(browser, page, base, password, out)
                return
            if "--reports" in sys.argv:
                from report_browser_cases import check_reports
                from repositories.admin.users_repo import upsert_user
                from hashlib import sha256
                upsert_user(USER, {"role": "user", "password": sha256(password.encode()).hexdigest(),
                                   "allowed_modules": ["projects", "reports", "dashboard"]})
                peer = browser.new_page()
                login(peer, base, password, USER)
                check_reports(page, peer, base, out, USER)
                return
            if "--audit-board" in sys.argv:
                from audit_board_cases import check_audit_board
                check_audit_board(page, base, out)
                return
            if "--report-board" in sys.argv:
                from report_board_cases import check_report_board
                check_report_board(page, base, out)
                return
            if "--api-reader" in sys.argv:
                from platform_api_reader import check_reader
                check_reader(browser, page, base, out)
                return
            if "--members-board" in sys.argv:
                from platform_members_board import check_members_board
                check_members_board(page, base, out)
                return
            if "--settings" in sys.argv:
                from platform_setting_cases import check_settings
                check_settings(page, base, out)
                return
            if "--approval-board" in sys.argv:
                from platform_approval_board import check_approval_board
                check_approval_board(browser, page, base, out)
                return
            if "--records" in sys.argv:
                from platform_record_cases import check_records
                check_records(page, base, out)
                return
            if "--accounts" in sys.argv or "--rbac" in sys.argv:
                from platform_admin_cases import check_directory
                from platform_rbac_cases import check_rbac
                if "--accounts" in sys.argv:
                    check_directory(page, base, out)
                check_rbac(browser, page, base, password, out)
                if "--accounts" in sys.argv:
                    from platform_search_cases import check_search
                    check_search(browser, page, base, password, out)
                return
            if "--favorites" in sys.argv:
                from favorite_browser_cases import check_favorites
                check_favorites(page, base, password, out)
                return
            if "--editor-board" in sys.argv:
                from editor_board_cases import check_editor_board
                check_editor_board(page, base, out)
                return
            if "--editor-home" in sys.argv:
                from editor_layout_cases import check_home
                check_home(page, base, out)
                return
            if "--editor" in sys.argv:
                check_editor(page, base, out)
                return
            replacement = check_account(page, base, password, out)
            peer = browser.new_page()
            check_members(page, peer, base, replacement, out)
            if "--task-controls" in sys.argv:
                from task_browser_cases import check_task_controls
                check_task_controls(page, peer, base, out, PID, USER)
                from task_design_cases import check_task_design
                check_task_design(page, base, out)
                return
            if "--tasks" in sys.argv:
                from task_browser_cases import check_tasks
                check_tasks(page, peer, base, out, PID, USER)
                return
            from document_browser_cases import check_documents
            check_documents(page, peer, base, out, USER)
            if "--documents" in sys.argv:
                return
            from report_browser_cases import check_reports
            check_reports(page, peer, base, out, USER)
            if "--knowledge" in sys.argv:
                return
            check_admin_flows(page, base)
            check_release_scope(page, peer, base, out)
            check_editor(page, base, out)
            check_build_settings(page, base, out)
            from platform_admin_cases import check_admin_cases
            document = check_admin_cases(page, peer, base, out, PID, USER)
            from jenkins_isolated_cases import check_jenkins
            check_jenkins(page, base, Path(root), out)
            if "--matrix" in sys.argv:
                check_surfaces(page, base, out, document, app)
        except Exception:
            for tab, name in ((locals().get("peer"), "peer-failure"), (page, "failure")):
                if tab is None or tab.is_closed():
                    continue
                try:
                    tab.screenshot(path=out / (name + ".png"), timeout=10000)
                except Exception as capture_error:
                    print(name, "screenshot failed", type(capture_error).__name__, flush=True)
            raise
        finally:
            browser.close()
            server.shutdown()
            server.server_close()
            db.reset_db_connection(close_all=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
