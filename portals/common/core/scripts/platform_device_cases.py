"""Create, cancel and race edits against a disposable project device binding."""
from hashlib import sha256

from playwright.sync_api import expect
from topology_browser_gate import login
from platform_admin_cases import mutate, post


def check_devices(browser, page, base, password, out):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin.users_repo import upsert_user
    from services.test_device_service import resolve_stage_for_device

    pid = "deviceqa"
    path = f"/admin/projects/{pid}/test-devices"
    url = base + "/api" + path
    upsert_project(pid, dict(name="测试设备验收", game_id=pid, status="active", created_by="林遥",
                             editors=["qa-modifier"], viewers=["qa-viewer"]))
    for actor in ("qa-modifier", "qa-viewer"):
        upsert_user(actor, {"role": "user", "allowed_modules": ["projects"],
                            "password": sha256(password.encode()).hexdigest()})
    errors, writes = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda req: writes.append(req.method) if req.url.startswith(url) and req.method != "GET" else None)
    page.set_viewport_size({"width": 1440, "height": 900})
    reads = []
    page.on("request", lambda req: reads.append(req.url) if req.url == url and req.method == "GET" else None)
    page.goto(base + path)
    row = page.locator("[data-td-rows]")
    form = page.locator("[data-td-modal]")
    add = page.locator("[data-td-add]")
    save = page.locator("[data-td-save]")
    expect(row).to_contain_text("暂无测试设备")
    assert not reads, reads
    for control in ("button", "icon", "escape"):
        add.press("Enter")
        expect(form).to_be_visible()
        if control == "escape":
            page.keyboard.press("Escape")
        else:
            form.locator(".pm-modal-foot [data-td-cancel]" if control == "button" else ".pm-modal-close").click()
        expect(form).to_be_hidden()
        expect(add).to_be_focused()
    assert not writes
    add.click()
    page.fill("[data-td-device-id]", "qa-local")
    page.select_option("[data-td-stage]", "test")
    page.fill("[data-td-label]", "本机验证")
    for w in (1440, 1280, 1920, 768, 390, 375):
        page.set_viewport_size({"width": w, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert form.locator(".pm-modal").evaluate("el => el.scrollWidth <= el.clientWidth")
        if w in (375, 1440):
            page.screenshot(path=out / f"devices-{w}.png")
    page.route(url, lambda route: route.abort(), times=1)
    save.click()
    expect(save).to_be_enabled()
    assert form.is_visible() and page.input_value("[data-td-device-id]") == "qa-local"
    expect(page.locator("[data-td-error]")).to_be_visible()
    writes.clear()
    with page.expect_response(lambda r: r.url == url and r.request.method == "POST") as created:
        save.evaluate("el => {el.click();el.click()}")
    assert created.value.ok, created.value.status
    device = created.value.json()["device"]
    expect(form).to_be_hidden()
    expect(row).to_contain_text("本机验证")
    assert writes == ["POST"] and resolve_stage_for_device(pid, "qa-local") == "test"
    print("Device cancel, close, Escape, focus, retry, one POST, six widths and stage PASS", flush=True)

    post(page, url, dict(device, label="未携带版本"), 409)
    mutate(page, "DELETE", url + "/" + device["id"], None, 409)
    assert page.request.get(url).json()["devices"] == [device]
    print("Missing revision cannot overwrite or remove a binding PASS", flush=True)
    peer = browser.new_page()
    login(peer, base, password, "qa-modifier")
    peer.on("request", lambda req: reads.append(req.url) if req.url == url and req.method == "GET" else None)
    reads.clear()
    peer.goto(base + path)
    expect(peer.locator("[data-td-rows]")).to_contain_text("本机验证")
    assert not reads, reads
    print("Device empty and populated initial lists require zero GETs", flush=True)
    page.locator("[data-td-edit]").click()
    peer.locator("[data-td-edit]").click()
    peer.fill("[data-td-label]", "第二会话")
    peer.click("[data-td-save]")
    expect(peer.locator("[data-td-rows]")).to_contain_text("第二会话")
    page.fill("[data-td-label]", "旧页面")
    with page.expect_response(url) as stale:
        save.click()
    assert stale.value.status == 409
    expect(save).to_be_enabled()
    assert form.is_visible() and page.input_value("[data-td-label]") == "旧页面"
    page.keyboard.press("Escape")
    writes.clear()
    page.click("[data-td-delete]")
    dialog = page.locator("dialog.p7-confirm")
    expect(dialog).to_contain_text("qa-local")
    dialog.get_by_text("取消", exact=True).click()
    assert "DELETE" not in writes
    page.click("[data-td-delete]")
    with page.expect_response(lambda r: r.request.method == "DELETE") as stale_delete:
        dialog.get_by_role("button", name="删除", exact=True).click()
    assert stale_delete.value.status == 409
    expect(page.locator("[data-td-feedback]")).to_contain_text("设备已变更")
    page.route(url, lambda route: route.abort(), times=1)
    page.click("[data-td-refresh]")
    expect(row).to_contain_text("读取失败")
    expect(page.locator("[data-td-count]")).to_have_text("设备数未知")
    page.click("[data-td-refresh]")
    expect(row).to_contain_text("第二会话")
    peer.close()
    viewer = browser.new_page()
    login(viewer, base, password, "qa-viewer")
    response = viewer.goto(base + path)
    assert response.ok and "qa-local" not in response.text() and "data-td-initial" not in response.text()
    expect(viewer.locator("body")).to_contain_text("仅项目负责人和编辑者")
    assert not viewer.locator("[data-td-add]").count()
    assert viewer.request.get(url).status == 403
    viewer.close()
    page.click("[data-td-delete]")
    with page.expect_response(lambda r: r.request.method == "DELETE") as deleted:
        dialog.get_by_role("button", name="删除", exact=True).click()
    assert deleted.value.ok and device["id"] in deleted.value.url
    expect(row).to_contain_text("暂无测试设备")
    assert not errors and resolve_stage_for_device(pid, "qa-local") is None, errors
    print("Device stale edit/delete 409, delete cancel, reload recovery, viewer 403 and deletion PASS", flush=True)
