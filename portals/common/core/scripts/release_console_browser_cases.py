"""Use a disposable project, never trigger a build or a deployment."""


def check_release_console(page, base, out):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin import versions_repo
    from services.release.release_batch_service import get_release_batch

    upsert_project("batchqa", {
        "name": "批次验收", "server_mode": "topology", "created_by": "林遥", "platforms": ["android"],
    })
    versions_repo.save_versions("batchqa", [{
        "id": "batchqa::batch01", "channel": "1001", "channel_id": "1001", "platform": "android",
        "env_key": "development", "version_name": "3.0", "version_code": "300",
    }])
    url = base + "/admin/projects/batchqa/release"
    assert page.goto(url + "?env_key=development&channel_id=1001&platform=android").ok
    idle = page.locator("[data-release-console]:not([aria-busy])")
    idle.wait_for()
    create = page.locator("#rcCreateBatchBtn")
    assert create.is_enabled(), idle.inner_text()
    label = page.locator('[data-line-key="1001:android"] strong')
    label.click()
    assert create.is_disabled()
    label.click()
    create.click()
    idle.wait_for()
    owner = page.locator("#rcOwner")
    assert owner.is_editable() and owner.is_visible(), idle.inner_text()
    bid = page.locator("#rcBatchIdLabel").inner_text()
    assert bid and bid in page.url
    assert "联合回滚" not in page.locator("#rcExecPreview").inner_text()
    for width in (375, 390, 768, 1280, 1440, 1920):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert idle.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width
        if out and width in (390, 1440):
            page.screenshot(path=out / f"release-console-{width}.png", full_page=True)
    page.set_viewport_size({"width": 1440, "height": 900})
    cancel = page.locator('[data-api-action="cancel"]')
    dialog = page.locator("dialog[open]")
    page.route("**/release-batches/" + bid, lambda route: route.fulfill(
        status=400, json={"ok": False, "error": "模拟保存失败"}), times=1)
    owner.fill("验收负责人")
    cancel.click()
    page.locator("#rcFailure").get_by_text("模拟保存失败").wait_for()
    assert owner.input_value() == "验收负责人" and not dialog.count()
    assert get_release_batch("batchqa", bid)["status"] == "draft"
    cancel.click()
    dialog.wait_for()
    assert all(value in dialog.inner_text() for value in (bid, "development", "1001", "android", "batchqa"))
    confirm = dialog.locator("button[data-tone=danger]")
    assert confirm.is_disabled()
    page.keyboard.press("Escape")
    idle.wait_for()
    assert cancel.evaluate("el => document.activeElement === el")
    saved = get_release_batch("batchqa", bid)
    assert saved["status"] == "draft" and saved["orders"][0]["payload"]["owner"] == "验收负责人"
    page.reload()
    idle.wait_for()
    page.locator("#rcExpandConfigBtn").click()
    assert owner.input_value() == "验收负责人"
    page.locator("#rcEnvSelect").select_option("production")
    page.wait_for_url(url + "?env_key=production")
    idle.wait_for()
    assert not cancel.count() and bid not in idle.inner_text() and page.locator("#rcPrimaryAction").is_disabled()
    page.goto(url + "?batch_id=" + bid)
    cancel.click()
    dialog.locator("input[type=checkbox]").check()
    confirm.click()
    idle.wait_for()
    result = get_release_batch("batchqa", bid, include_events=True)
    assert result["status"] == result["orders"][0]["status"] == "cancelled"
    assert sum(row["event_type"] == "batch_cancel" for row in result["events"]) == 1
    assert not cancel.count() and owner.is_disabled()
    print("Release console: six widths, failed save, retry, switch, confirmation and cancellation passed")
