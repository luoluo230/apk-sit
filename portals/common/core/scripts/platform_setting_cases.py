"""Run only with the disposable platform browser site."""
from datetime import date, timedelta
import secrets

from platform_admin_cases import post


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
    for width in (1920, 1440, 1280, 1024, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width in (1440, 375):
            page.screenshot(path=out / f"settings-{width}.png", full_page=width == 375)
    page.set_viewport_size({"width": 1440, "height": 900})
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
    post(page, "/admin/approval/create", {"type": "version_publish", "target_id": "关闭期间申请"})
    assert get_notifications_for_user("林遥") == history
    page.reload()
    assert not enabled.is_checked() and limit.input_value() == "18"
    enabled.check()
    save({"NOTIFICATION_SITE_ENABLED": "true"})
    post(page, "/admin/approval/create", {"type": "version_publish", "target_id": "恢复后申请"})
    assert len(get_notifications_for_user("林遥")) == len(history) + 1
    secret = "https://example.invalid/" + secrets.token_hex(16)
    hook.fill(secret)
    save({"webhook_url": secret})
    assert settings_repo.get("webhook_url") == secret and not hook.input_value()
    assert secret not in page.reload().text()
    assert secret.encode() not in page.request.get(base + "/admin/audit-log/export").body()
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
