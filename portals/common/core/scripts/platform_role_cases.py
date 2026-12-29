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
        print(actor, len(results), "project links, environment and account module PASS", flush=True)
        page.close()
