"""Run only with the disposable platform browser site."""
from datetime import date, timedelta
import secrets

from platform_admin_cases import post


def check_storage_choice(page, form, submit, storage, endpoint, out):
    from unittest.mock import patch
    from config import Config
    from services.ops.storage import _use_sqlite

    for width in (1920, 1280, 1024, 961, 960, 768, 390, 375, 1440):
        page.set_viewport_size(dict(width=width, height=900))
        summary = form.locator("summary")
        summary.press("Enter")
        assert "主库　SQLite" in form.locator("details").inner_text()
        assert "部署环境已固定启用数据库存储" in form.locator("details").inner_text()
        size = form.locator(".record-scroll").evaluate("el=>[el.scrollWidth,el.clientWidth]")
        assert size[0] <= size[1], (width, size)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width in (375, 1440):
            form.locator("details").screenshot(path=out / f"environment-{width}.png")
        summary.press("Enter")
    writes = []
    page.on("request", lambda req: writes.append(req.url) if req.url.endswith("/admin/settings/save") else None)
    with patch.object(Config, "USE_SQLITE", False):
        page.reload()
        assert storage.is_enabled() and not storage.is_checked() and not _use_sqlite()
        storage.check()
        submit.click()
        page.locator("dialog[open]").screenshot(path=out / "storage-change.png")
        page.get_by_role("button", name="取消", exact=True).click()
        page.wait_for_function("!document.querySelector('[name=USE_SQLITE]').disabled")
        result = (storage.is_checked(), submit.is_enabled(), len(writes), _use_sqlite())
        assert result == (True, True, 0, False), result
        for state in (True, False):
            storage.set_checked(state)
            submit.click()
            with page.expect_navigation(wait_until="domcontentloaded"), page.expect_response(endpoint) as res:
                page.get_by_role("button", name="确认保存", exact=True).click()
            assert res.value.ok and res.value.request.post_data_json == {"USE_SQLITE": str(state).lower()}
            assert storage.is_checked() == state and _use_sqlite() == state
            page.locator("summary").filter(has_text="环境信息").click()
            assert "此开关不迁移历史记录" in form.locator("details").inner_text()
            expected = "SQLite" if state else "配置文档"
            assert "运维记录　" + expected in form.locator("details").inner_text()
        assert len(writes) == 2
    page.reload()
    assert storage.is_disabled() and storage.is_checked()
    print("Storage scope, confirmation, cancel, two effective readbacks, deployment override PASS", flush=True)


def check_settings(page, base, out):
    from repositories.admin import settings_repo
    from data.notifications import get_notifications_for_user

    path = base + "/admin/settings"
    endpoint = "**/admin/settings/save"
    page.goto(path)
    form = page.locator("#settingsForm")
    submit = form.locator("button[type=submit]")
    enabled = form.locator("[name=NOTIFICATION_SITE_ENABLED]")
    limit = form.locator("[name=LOGIN_ATTEMPTS_LIMIT]")
    hook = form.locator("[name=webhook_url]")
    assert enabled.is_checked() and submit.is_disabled()
    storage = form.locator("[name=USE_SQLITE]")
    assert storage.is_checked() and storage.is_disabled()
    before = [settings_repo.get(k) for k in ("USE_SQLITE", "LOGIN_ATTEMPTS_LIMIT")]
    post(page, "/admin/settings/save", {"USE_SQLITE": False, "LOGIN_ATTEMPTS_LIMIT": 17}, 409)
    assert before == [settings_repo.get(k) for k in ("USE_SQLITE", "LOGIN_ATTEMPTS_LIMIT")]
    print("Deployment-locked switch rejected with no sibling writes PASS", flush=True)
    page.locator(".system-config details summary").click()
    assert page.locator(".system-config details p").first.is_visible()
    page.locator(".system-config details summary").click()
    assert not page.locator(".system-config details p").first.is_visible()
    page.evaluate("window.scrollTo(0, 0)")
    page.mouse.move(1, 1)
    assert page.evaluate("""performance.getEntriesByType("resource").some(r =>
        r.name.includes("settings.css?v=20261230-4"))""")
    for width in (1920, 1440, 1280, 1024, 961, 960, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        size = form.locator(".record-scroll").evaluate("el=>[el.scrollWidth,el.clientWidth]")
        assert size[0] <= size[1], (width, size)
        if width in (1440, 1024, 961, 375):
            capture = page.screenshot(path=out / f"settings-{width}.png", full_page=width == 375, timeout=15000)
            if width == 1440:
                (out / "surface-16-1440.png").write_bytes(capture)
                print("Settings geometry", page.evaluate("""() => Array.from(document.querySelectorAll(
                  '.system-config h1,#settingsForm,.system-config h2,#settingsForm th,#settingsForm tbody tr:first-child,#cfg-LOGIN_ATTEMPTS_LIMIT,#cfg-NOTIFICATION_SITE_ENABLED,.settings-footer'
                )).map(e=>{const r=e.getBoundingClientRect();return [e.tagName,r.x,r.y,r.width,r.height]})"""), flush=True)
    page.set_viewport_size({"width": 1440, "height": 900})
    check_storage_choice(page, form, submit, storage, endpoint, out)
    initial = settings_repo.get("LOGIN_ATTEMPTS_LIMIT")
    for invalid in ({"PASSWORD_MIN_LENGTH": 3}, {"NOTIFICATION_SITE_ENABLED": "other"},
                    {"webhook_url": "invalid"}, {"unknown": True}):
        post(page, "/admin/settings/save", {"LOGIN_ATTEMPTS_LIMIT": "17", **invalid}, 400)
        assert settings_repo.get("LOGIN_ATTEMPTS_LIMIT") == initial
    page.route(endpoint, lambda route: route.abort(), times=1)
    limit.fill("18")
    submit.click()
    form.locator("#settingsError").get_by_text("操作结果未知", exact=False).wait_for()
    assert limit.input_value() == "18" and settings_repo.get("LOGIN_ATTEMPTS_LIMIT") == initial

    def save(payload):
        with page.expect_response(endpoint) as event:
            submit.evaluate("el => {el.click();el.click()}")
        assert event.value.ok and event.value.request.post_data_json == payload
        page.wait_for_function("!document.querySelector('[name=LOGIN_ATTEMPTS_LIMIT]').disabled")

    enabled.focus()
    page.keyboard.press("Space")
    assert not enabled.is_checked()
    save({"LOGIN_ATTEMPTS_LIMIT": "18", "NOTIFICATION_SITE_ENABLED": "false"})
    history = get_notifications_for_user("林遥")
    post(page, "/admin/approval/create", {"submission_id": secrets.token_hex(16), "type": "version_publish", "target_id": "关闭期间申请"})
    assert get_notifications_for_user("林遥") == history
    page.reload()
    assert not enabled.is_checked() and limit.input_value() == "18"
    enabled.check()
    save({"NOTIFICATION_SITE_ENABLED": "true"})
    post(page, "/admin/approval/create", {"submission_id": secrets.token_hex(16), "type": "version_publish", "target_id": "恢复后申请"})
    assert len(get_notifications_for_user("林遥")) == len(history) + 1
    secret = "https://example.invalid/" + secrets.token_hex(16)
    hook.fill(secret)
    save({"webhook_url": secret})
    assert settings_repo.get("webhook_url") == secret and not hook.input_value()
    assert secret not in page.reload().text()
    assert secret.encode() not in page.request.get(base + "/admin/audit-log/export").body()
    for width in (1440, 1024, 961, 960, 768, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.locator(".clear-hook").is_visible()
        assert hook.bounding_box()["y"] + hook.bounding_box()["height"] <= page.locator(".clear-hook").bounding_box()["y"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.check("#clearWebhook")
    save({"webhook_url": ""})
    assert settings_repo.get("webhook_url") == ""
    form.locator("[name=AUDIT_LOG_RETENTION_DAYS]").fill("21")
    with page.expect_navigation():
        submit.click()
    form.get_by_text("查看到期日志").click()
    assert page.input_value("[name=date_to]") == (date.today() - timedelta(days=21)).isoformat()
    print("Validation, offline draft, partial updates, notifications, Webhook privacy and retention filter PASS", flush=True)

    page.goto(path)
    limit.fill("19")
    from repositories.admin.users_repo import upsert_user
    upsert_user("林遥", {"role": "user", "allowed_modules": ["system_settings"], "allowed_scopes": ["settings.manage"]})
    with page.expect_response(endpoint) as denied:
        submit.click()
    assert denied.value.status == 403
    assert page.request.get(path).status == 403 and settings_repo.get("LOGIN_ATTEMPTS_LIMIT") == "18"
    print("Role revoked, open form write and new read both denied PASS", flush=True)
