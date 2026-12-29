"""Read-only and cancellable tasks for the same 12 desktop and zoomed routes."""
from urllib.parse import parse_qs, urlsplit

BASE = "/admin/projects/canvasqa/"
PAGES = {
    "settings": ("/admin/settings", "#settingsForm [name=LOGIN_ATTEMPTS_LIMIT]"),
    "messages": ("/admin/notifications", "#noticeType"),
    "approval": ("/admin/approval", ".record-filter [name=project_id]"),
    "audit": ("/admin/audit-log", ".record-filter [name=keyword]"),
    "reports": ("/admin/reports", ".record-filter [name=project_id]"),
    "docs": ("/docs", "#docSearch"),
    "analytics": ("/dashboard", ".analytics-filter [name=project]"),
    "tasks": (BASE + "tasks?env_key=development", "#btnOpenCreateTask"),
    "ops": (BASE + "ops?env_key=development", '#opCanvas[href*="topology_id=default-qa"]'),
    "actions": (BASE + "actions?env_key=development", "#actTargetKey:has(option:nth-child(2))"),
    "diagnostics": (BASE + "diagnostics?env_key=development", "#diagTableWrap tbody tr"),
    "governance": (BASE + "change-governance?env_key=development", "#btnFreezeOn:enabled"),
}


def filter_page(page, name, field):
    key = field.get_attribute("name")
    if name == "messages":
        value = field.locator("option").nth(1).get_attribute("value")
        with page.expect_navigation(wait_until="domcontentloaded", timeout=25000):
            field.select_option(value)
    else:
        text = name in {"docs", "audit"}
        value = "同机测量未匹配长中文检索条件" if text else "canvasqa"
        if text:
            field.fill(value)
        else:
            field.select_option(value)
        with page.expect_navigation(wait_until="domcontentloaded", timeout=25000):
            if text:
                field.press("Enter")
            else:
                field.locator("xpath=ancestor::form").get_by_role("button", name="筛选", exact=True).click()
    assert field.input_value() == value, (name, page.url)
    assert parse_qs(urlsplit(page.url).query).get(key) == [value], (key, page.url)


def platform_task(page, name):
    field = page.locator(PAGES[name][1]).first
    if name == "settings":
        save = page.locator("#settingsForm button[type=submit]")
        old = field.input_value()
        assert save.is_disabled()
        field.fill("18" if old != "18" else "16")
        assert save.is_enabled()
        field.fill(old)
        assert save.is_disabled()
    elif name in {"tasks", "governance"}:
        dialog = page.locator("#createTaskModal" if name == "tasks" else "dialog.p7-confirm")
        field.press("Enter")
        dialog.get_by_text("取消", exact=True).click()
        dialog.wait_for(state="hidden")
        assert field.is_enabled()
    elif name == "ops":
        page.press('[aria-controls="opDetails"]', "Enter")
        assert page.is_visible("#opDetails")
        assert "default-qa" in page.get_attribute("#opTopology", "href")
    elif name == "actions":
        assert page.is_disabled("#btnValidate")
        page.select_option("#actTargetType", "topology")
        field.select_option(index=1)
        page.locator("#btnValidate:enabled").wait_for()
        assert page.input_value("#actTarget") == "gateway-01"
        assert "default-qa" in page.inner_text("#actTargetMeta")
    elif name == "diagnostics":
        page.fill("#fNode", "gateway-01")
        rows = page.locator("#diagTableWrap tbody tr")
        assert rows.count() == 1
        rows.first.get_by_text("查看详情").click()
        page.locator("#diagDetail[open]").wait_for()
        page.keyboard.press("Escape")
        page.locator("#diagDetail").wait_for(state="hidden")
        page.click("#btnClearDiag")
        rows.nth(5).wait_for()
        assert rows.count() == 6
    else:
        filter_page(page, name, field)
