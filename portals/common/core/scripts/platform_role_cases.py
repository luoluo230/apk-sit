"""Verify project links with independent authenticated Chrome contexts."""
from urllib.parse import parse_qs, urlsplit
import json
import hashlib
from topology_browser_gate import login, seed_scopes


def check_picker_layout(page, width):
    labels = page.locator(".ops-shell-menu-button, .ops-shell-top-actions > *")
    boxes = labels.evaluate_all("""items => items.map(item => {
        const {x, y, right, bottom, width} = item.getBoundingClientRect();
        return {x, y, right, bottom, width, name:item.className};
    }).filter(box => box.width > 0)""")
    for i, rect in enumerate(boxes):
        assert 0 <= rect["x"] < rect["right"] <= width, (width, rect)
        for other in boxes[:i]:
            assert (rect["x"] >= other["right"] or rect["right"] <= other["x"]
                    or rect["y"] >= other["bottom"] or rect["bottom"] <= other["y"]), (width, rect, other)


def check_mobile_pickers(page, prefix):
    page.locator("[data-context-trigger]").click()
    target = page.locator('[data-context-projects] [data-project="anotherqa"]')
    target.wait_for()
    box = target.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 375
    page.keyboard.press("Escape")
    with page.expect_navigation(wait_until="domcontentloaded"):
        page.select_option("[data-env-switch]", "development")
    assert parse_qs(urlsplit(page.url).query) == dict(tab=["members"], env_key=["development"])
    page.locator("[data-context-trigger]").click()
    with page.expect_navigation(wait_until="domcontentloaded"):
        target.click()
    assert urlsplit(page.url).path.startswith("/admin/projects/anotherqa/")
    assert prefix not in page.url


def run_role_matrix(browser, base, password, out):
    from repositories.admin.users_repo import upsert_user

    from repositories.admin.projects_repo import get_project, upsert_project

    seed_scopes()
    upsert_project("canvasqa", dict(get_project("canvasqa"), viewers=["reader", "ops", "许安", "陆衡", "夏晨"]))
    prefix = "/admin/projects/canvasqa/"
    results = []
    for actor in ("林遥", "editor", "reader", "outside", "ops"):
        if actor != "林遥":
            modules = ["gm_ops"] if actor == "ops" else ["projects", "gm_ops", "docs", "reports"]
            upsert_user(actor, {"role": "user", "allowed_modules": modules,
                                "password": hashlib.sha256(password.encode()).hexdigest()})
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(9500)
        login(page, base, password, actor)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)[:120]))
        if actor == "ops":
            contract = page.request.get(base + "/docs/client_bootstrap_contract", max_redirects=0)
            assert contract.status == 403 and "content-disposition" not in contract.headers
            print("Bootstrap Markdown ops denied 403", flush=True)
        denied = actor in ("outside", "ops")
        for name in ("members", "channels", "audit-log", "activities", "settings", "test-devices",
                     "tasks", "docs", "overview/runtime", "overview", "download-center", "release-hub",
                     "environments/testing/runtime", "environments/testing"):
            path = prefix + name + "?env_key=testing"
            if name == "audit-log":
                allow = actor == "林遥"
            else:
                allow = not denied
            response = page.goto(base + path, wait_until="domcontentloaded", timeout=18000)
            actual = urlsplit(page.url)
            args = parse_qs(actual.query)
            row = dict(actor=actor, link=name, status=response.status, destination=actual.path, args=args)
            results.append(row)
            (out / "roles.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
            assert response.status == (200 if allow else 403), row
            if not allow:
                assert not response.request.redirected_from, row
                continue
            assert args.get("env_key") == ["testing"] or name == "overview/runtime", row
            if name in ("audit-log", "members", "docs"):
                icons = page.locator(".ops-shell-nav-group-body img")
                assert icons.count() > 0, row
                assert icons.evaluate_all("""async images => {
                    await Promise.all(images.map(image => image.decode()));
                    return images.every(image =>
                        image.src.startsWith('data:image/svg+xml;base64,') && image.naturalWidth > 0);
                }"""), row
            if name == "audit-log":
                assert actual.path == "/admin/audit-log" and args.get("keyword") == ["canvasqa"], row
            elif name == "overview/runtime":
                assert actual.path == prefix + "environments/testing/runtime", row
            elif name in ("members", "channels"):
                expected = "settings" if name == "members" else "overview"
                assert actual.path == prefix + expected and args.get("tab") == [name], row
                if name == "members":
                    page.locator("#settingsMemberList").get_by_text("林遥").first.wait_for()
                    writes = actor != "reader"
                    assert page.locator("#settingsInviteBtn").count() == int(writes)
                    for selector in ("[data-member-role]", "[data-member-remove]"):
                        assert page.locator(selector).count() == (6 if writes else 0), actor
                    page.screenshot(path=out / ("members-" + actor + ".png"))
                    field = page.locator("#settingsInviteUsername")
                    field.fill("ReAd")
                    assert page.locator("#settingsMemberList tbody tr").count() == 1
                    field.fill("no-result")
                    assert "没有匹配" in page.locator("#settingsMemberList").inner_text()
                    field.fill("")
                    assert all("env_key=testing" in url for url in page.locator(
                        ".settings-tab,.settings-dest").evaluate_all("items => items.map(a => a.href)"))
                    for width in (375, 390, 768, 1024, 1280, 1920, 1440):
                        page.set_viewport_size(dict(width=width, height=900))
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (actor, width)
                        check_picker_layout(page, width)
                        if width == 375:
                            page.screenshot(path=out / ("members-mobile-" + actor + ".png"))
                    if actor == "editor":
                        old = get_project("canvasqa")
                        upsert_project("canvasqa", dict(old, editors=[], viewers=old["viewers"] + ["editor"]))
                        try:
                            with page.expect_response("**/admin/projects/update") as changed:
                                page.select_option('[data-member-role][data-username="reader"]', "editor")
                            assert changed.value.status == 403
                            page.locator("#settingsInviteBtn").wait_for(state="hidden")
                            assert page.locator("[data-member-role]").count() == 0
                            assert not get_project("canvasqa")["editors"]
                        finally:
                            upsert_project("canvasqa", old)
                    if actor == "reader":
                        page.route("**/admin/projects/get/canvasqa?view=members", lambda r: r.abort(), times=1)
                        page.reload()
                        page.locator("[data-member-retry]").click()
                        page.locator("#settingsMemberList").get_by_text("林遥").first.wait_for()
                        assert page.locator("[data-member-role]").count() == 0
                    if actor == "林遥":
                        page.set_viewport_size(dict(width=375, height=900))
                        check_mobile_pickers(page, prefix)
                        page.set_viewport_size(dict(width=1440, height=900))
            else:
                assert actual.path == prefix + name, row
            assert not errors, (row, errors)
        for path in ("members", "users", "users/list", "users/export"):
            r = page.request.get(base + "/admin/" + path, max_redirects=0)
            expected = (302 if path == "members" else 200) if actor == "林遥" else 403
            assert r.status == expected, (actor, path, r.status)
        if not denied:
            for suffix in ("members?env_key=removed", "channels?env_key=testing&env_key=production",
                           "overview?project_id=anotherqa", "environments/testing/runtime?env_key=production"):
                assert page.request.get(base + prefix + suffix, max_redirects=0).status == 400, suffix
        check_sidebar(page, base, actor, prefix)
        assert not errors, (actor, errors)
        print(actor, len(results), "project links, environment and account module PASS", flush=True)
        page.close()


def check_platform_header(page):
    menu = page.locator(".ops-shell-menu-button")
    sidebar = page.locator("#workspace-navigation")
    help_button = sidebar.locator(".workspace-help")
    assert sidebar.bounding_box()["width"] == 232
    assert page.locator(".ops-shell-search").bounding_box()["width"] == 255
    assert page.locator(".ops-shell-breadcrumb b").all_inner_texts() == ["/", "›"]
    images = page.locator(".ops-shell-topbar img, .workspace-help img")
    assert images.count() >= 6
    images.evaluate_all("items => Promise.all(items.map(item => item.decode()))")
    menu.click()
    assert sidebar.bounding_box()["width"] == 64
    assert help_button.bounding_box()["width"] >= 44
    assert not help_button.locator(".help-next").is_visible()
    help_button.click()
    page.locator("#uiPageHelpBackdrop[open]").wait_for()
    page.keyboard.press("Escape")
    assert help_button.evaluate("e => e === document.activeElement")
    menu.click()
    page.keyboard.press("/")
    assert page.evaluate("document.activeElement.matches('[data-shell-search]')")
    page.keyboard.press("Escape")
    page.set_viewport_size(dict(width=375, height=900))
    menu.click()
    sidebar.locator(".help-next").wait_for()
    page.keyboard.press("Escape")
    assert not sidebar.is_visible() and menu.evaluate("e => e === document.activeElement")
    page.set_viewport_size(dict(width=1440, height=900))
    sidebar.wait_for()


def check_sidebar(page, base, actor, prefix):
    from repositories.admin.users_repo import upsert_user

    tree = page.locator(".ops-shell-nav-tree")
    active = tree.locator('[aria-current="page"]')
    if actor != "outside":
        assert page.goto(base + prefix + "ops?env_key=testing").ok
        assert active.all_inner_texts() == ["项目运维总览"], actor
        hrefs = tree.locator("a").evaluate_all("links => links.map(a => a.getAttribute('href'))")
        project = [href for href in hrefs if href.startswith(prefix)]
        assert len(project) == (5 if actor == "ops" else 8), (actor, project)
        assert all(parse_qs(urlsplit(h).query)["env_key"] == ["testing"] for h in project)
        assert page.locator(".workspace-switch a[href*='audit-log']").count() == int(actor == "林遥")
        for href in project:
            assert page.request.get(base + href).ok, (actor, href)
        if actor == "ops":
            assert tree.locator("a[href='/admin/projects']").count() == 0
            return
    response = page.goto(base + "/admin/reports?project_id=canvasqa")
    if actor == "outside":
        assert response.status == 403, response.status
        response = page.goto(base + "/admin/reports")
    assert response.ok, (actor, response.status)
    assert active.all_inner_texts() == ["报表中心"], actor
    assert page.locator(".ops-shell-app").get_attribute("data-project-id") == ""
    assert page.locator(".ops-shell-nav a[href^='/admin/projects/']").count() == 0
    paths = tree.locator("a").evaluate_all("links => links.map(a => a.getAttribute('href'))")
    authorized = ["/admin", "/admin/projects", "/admin/my-tasks", "/docs", "/admin/reports"]
    if actor == "林遥":
        authorized[2:2] = ["/admin/notifications", "/admin/users", "/admin/approval",
                           "/admin/audit-log", "/admin/settings"]
        authorized.insert(-1, "/dashboard")
        check_platform_header(page)
        page.click(".workspace-help")
        page.click(".ui-page-help-close")
        page.click('[data-nav-group="平台管理"] button')
        assert not tree.locator("a[href='/admin/users']").is_visible()
        page.click('[data-nav-group="平台管理"] button')
        tree.locator("a[href='/admin/users']").click()
        page.wait_for_url("**/admin/users")
        assert active.all_inner_texts() == ["成员"]
    assert paths == authorized, (actor, paths)
    for path in paths:
        assert page.request.get(base + path).ok, (actor, path)
    if actor == "reader":
        upsert_user(actor, {"allowed_modules": ["projects", "docs"]})
        assert page.reload().status == 403
        assert page.request.get(base + prefix + "ops?env_key=testing").status == 403
        assert page.goto(base + prefix + "tasks?env_key=testing").ok
        assert active.all_inner_texts() == ["项目任务"]
        assert page.locator(".ops-shell-nav a[href*='/actions'],.ops-shell-nav a[href*='/ops']").count() == 0
        assert page.goto(base + "/docs").ok
        assert tree.locator("a[href='/admin/reports']").count() == 0
    print(actor, "scoped menu, active link and destinations PASS", flush=True)
