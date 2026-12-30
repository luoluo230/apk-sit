"""Exercise the standalone module editor with CSRF and independent sessions."""
from hashlib import sha256

from playwright.sync_api import expect
from topology_browser_gate import login


def check_rbac(browser, page, base, password, out):
    from repositories.admin.users_repo import upsert_user, get_user

    for name, modules in (("qa-a", ["docs"]), ("qa-b", ["projects"]), ("qa-all", ["*"])):
        upsert_user(name, {"role": "user", "allowed_modules": modules,
                           "password": sha256(password.encode()).hexdigest()})

    errors, writes, pending = [], [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda req: writes.append(req.url) if req.method == "PUT" else None)
    page.goto(base + "/admin/rbac")
    field, save = page.locator("#targetUser"), page.locator("#saveUser")
    report = page.locator(".module-opt[value=reports]")
    status = page.locator("#output")
    path = base + "/admin/rbac/users/"

    def load(name):
        field.fill(name)
        field.press("Enter")
        expect(status).to_contain_text("已加载 " + name)

    load("qa-a")
    report.check()
    expect(save).to_be_enabled()
    field.fill("qa-b")
    assert save.is_disabled() and report.is_disabled() and not report.is_checked()
    field.fill("qa-missing")
    field.press("Enter")
    expect(status).to_contain_text("用户不存在")
    assert save.is_disabled() and not writes

    page.route(path + "qa-a", pending.append, times=1)
    field.fill("qa-a")
    with page.expect_request(path + "qa-a"):
        field.press("Enter")
    load("qa-b")
    with page.expect_response(path + "qa-a"):
        pending.pop().continue_()
    page.wait_for_load_state("networkidle")
    expect(status).to_contain_text("已加载 qa-b")
    assert page.is_checked(".module-opt[value=projects]") and not page.is_checked(".module-opt[value=docs]")
    assert page.locator(".module-opt:disabled").count() == 2
    print("RBAC target reset, missing user, late read discarded PASS", flush=True)

    peer = browser.new_page()
    login(peer, base, password, "qa-b")
    reports = base + "/admin/reports"
    assert peer.request.get(reports).status == 403
    report.check()
    page.route(path + "qa-b", lambda route: route.abort(), times=1)
    save.click()
    expect(status).to_contain_text("未确认保存结果")
    assert report.is_checked() and save.is_enabled()
    assert get_user("qa-b")["allowed_modules"] == ["projects"]
    writes.clear()
    with page.expect_response(lambda r: r.url == path + "qa-b" and r.request.method == "PUT") as saved:
        save.evaluate("b => {b.click(); b.click()}")
    assert saved.value.ok and saved.value.request.headers.get("x-csrftoken")
    expect(status).to_contain_text("已保存并核对 qa-b")
    assert writes == [path + "qa-b"] and save.is_disabled()
    assert get_user("qa-a")["allowed_modules"] == ["docs"]
    assert get_user("qa-b")["allowed_modules"] == ["projects", "reports"]
    assert peer.request.get(reports).ok
    for width in (1440, 1920, 1280, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        if width in (375, 1440):
            page.screenshot(path=out / f"rbac-{width}.png")
    report.uncheck()
    save.press("Enter")
    expect(status).to_contain_text("已保存并核对 qa-b")
    assert peer.request.get(reports).status == 403
    assert get_user("qa-b")["allowed_modules"] == ["projects"]
    peer.close()
    load("qa-all")
    assert page.locator(".module-opt:enabled:not(:checked)").count() == 0 and save.is_disabled()
    field.fill("林遥")
    field.press("Enter")
    expect(status).to_contain_text("权限只读")
    assert save.is_disabled() and not page.locator(".module-opt:enabled").count()
    assert writes == [path + "qa-b"] * 2 and not errors, (writes, errors)
    print("RBAC CSRF retry, one PUT, six widths, reports 403/200/403, wildcard and admin PASS", flush=True)
