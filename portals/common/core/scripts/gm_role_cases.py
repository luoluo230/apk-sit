"""Real management sessions and disposable players in two separate services."""
from urllib.parse import urlsplit


def pane(page, name):
    button = page.locator(f'#gmNav button[data-pane="{name}"]')
    section = button.locator("xpath=ancestor::section[1]").locator("[data-nav-toggle]")
    if section.get_attribute("aria-expanded") != "true":
        section.click()
    button.click()
    page.locator(f'.baas-gm-pane[data-pane="{name}"].is-active').wait_for()


def exercise_roles(browser, base, password, keys, target, other, out):
    from services.baas.gm_service import get_player_detail, list_gm_audit, list_activities

    url = base + "/admin/projects/cloudcape/baas-gm/" + target + "?env_key=production"
    api = base + "/api/projects/cloudcape/baas/services/" + target + "/gm/"
    guests = browser.new_page()
    def create(sid, name):
        r = guests.request.post(base + "/api/baas/v1/" + sid + "/auth/guest",
                                headers={"X-Baas-Api-Key": keys[sid]}, data={"display_name": name})
        assert r.ok, r.status
        return r.json()["data"]["player_id"]

    pid, untouched, foreign = create(target, "云岬访客"), create(target, "旁观者"), create(other, "另一服务")
    guests.close()
    assert len({pid, untouched, foreign}) == 3
    initial = get_player_detail(target, pid)
    expected_unread = initial["unread_mail_count"]
    expected_activity = len(list_activities(target))
    other_activities = list_activities(other)
    print("Baseline unread", expected_unread, "activities", expected_activity, flush=True)
    gold = next((r["balance"] for r in initial["wallets"] if r["currency_id"] == "gold"), 0)
    controls = [get_player_detail(target, untouched), get_player_detail(other, foreign)]
    for user in ("林遥", "editor", "reader", "outside"):
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(7000)
        errors, writes = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: writes.append(urlsplit(r.url).path)
                if r.method == "POST" and r.url.startswith(api) else None)
        page.goto(base + "/login")
        page.locator('[name="username"]').fill(user)
        page.locator('[name="password"]').fill(password)
        with page.expect_navigation(wait_until="load"):
            page.locator('[name="password"]').press("Enter")
        token = page.locator('meta[name="csrf-token"]').get_attribute("content")
        can_edit = user in ("林遥", "editor")
        before = list_gm_audit(target)
        def post(path, body):
            return page.request.post(api + path + "?env_key=production", data=body, headers={"X-CSRFToken": token})

        def twice(button, path):
            with page.expect_response(lambda r: r.request.method == "POST" and r.url.startswith(api + path + "?")) as sent:
                page.locator(button).evaluate("el => {el.click();el.click()}")
            assert sent.value.ok, (path, sent.value.status, sent.value.text()[:160])
            assert writes.count(urlsplit(api + path).path) == 1, writes

        for path in ("players", "activities", "dashboard", "audit", "telemetry/cockpit"):
            result = page.request.get(api + path + "?env_key=production")
            assert result.status == (403 if user == "outside" else 200), (user, path, result.status)
        wallet = dict(player_id=pid, currency_id="gold", reason=other, delta=37)
        if not can_edit:
            for path, body in [("wallet", wallet), ("mail/broadcast", dict(title="拒绝", player_ids=[pid])),
                               ("activities", dict(title="拒绝"))]:
                assert post(path, body).status == 403, (user, path)
            assert list_gm_audit(target) == before
        if user == "outside":
            assert page.request.get(url, max_redirects=0).status in (302, 403, 404)
            print("Outside denied direct page, reads and writes PASS", flush=True)
            page.close()
            continue
        assert page.goto(url).ok
        assert "-roles3" in page.locator('script[src*="baas_gm_console.js"]').get_attribute("src")
        page.locator('.gm-tabs [data-gm-view="audit"]').click()
        for button in ("#gmWalletBtn", "#gmActSaveBtn", "#gmMailSendBtn"):
            assert page.is_enabled(button) == can_edit, (user, button)
        pane(page, "activities")
        page.fill("#gmActPayload", "{")
        assert page.is_disabled("#gmActSaveBtn")
        page.fill("#gmActPayload", "{}")
        assert page.is_enabled("#gmActSaveBtn") == can_edit
        if not can_edit:
            assert not page.locator('[data-json-guard]:enabled').count()
        pane(page, "players")
        page.fill("#gmPlayerSearch", pid)
        page.click("#gmPlayerSearchBtn")
        page.locator("#gmPlayerList [data-act=detail]").click()
        page.locator("#gmPlayerDetail .meta").get_by_text(pid).wait_for()
        if can_edit:
            for body in (dict(wallet, delta=1.5), dict(wallet, delta=True), dict(wallet, reason=""),
                         dict(wallet, player_id=foreign)):
                assert 400 <= post("wallet", body).status < 500, body
            for ids in ([], None, [pid, foreign]):
                assert 400 <= post("mail/broadcast", dict(title="无效", player_ids=ids)).status < 500
            assert post("activities", dict(title="")).status == 400
            assert get_player_detail(target, pid)["mail_count"] == initial["mail_count"]
            assert list_gm_audit(target) == before
            page.click("#gmPlayerList [data-act=mail]")
            assert page.input_value("#gmMailPlayers") == pid
            page.fill("#gmMailTitle", "隔离补偿")
            page.fill("#gmMailBody", "收件人验证")
            page.fill("#gmMailPlayers", "")
            page.locator("#gmMailSendBtn").evaluate("el => {el.focus();el.click();el.click()}")
            confirm = page.locator("dialog.p7-confirm")
            confirm.wait_for()
            assert confirm.count() == 1 and target in confirm.inner_text()
            assert confirm.locator("[data-tone=danger]").is_disabled()
            page.keyboard.press("Escape")
            page.wait_for_function("document.activeElement.id === 'gmMailSendBtn'")
            assert not writes
            page.fill("#gmMailPlayers", pid + "，" + pid)
            twice("#gmMailSendBtn", "mail/broadcast")
            pane(page, "wallet")
            page.fill("#gmWalletPlayer", pid)
            page.fill("#gmWalletDelta", "37")
            page.fill("#gmWalletReason", other)
            twice("#gmWalletBtn", "wallet")
            gold += 37
            expected_activity += 1
            expected_unread += 1
            pane(page, "activities")
            page.fill("#gmActTitle", "活动-" + user)
            twice("#gmActSaveBtn", "activities")
            page.locator("#gmActList").get_by_text("活动-" + user, exact=False).first.wait_for()
            assert any(item["title"] == "活动-" + user for item in list_activities(target))
            audit = list_gm_audit(target)
            assert len(audit) == len(before) + 3 and not list_gm_audit(other), audit[:3]
            assert {item["action"] for item in audit if item["user"] == user} == {
                "baas_gm_wallet", "baas_gm_activity", "baas_gm_mail_broadcast"}
            initial = get_player_detail(target, pid)
        else:
            assert not page.locator("#gmPlayerList [data-act=mail]").count()
        page.reload()
        page.locator('.gm-tabs [data-gm-view="audit"]').click()
        pane(page, "players")
        page.locator(f'#gmPlayerList [data-act=detail][data-pid="{pid}"]').click()
        page.locator("#gmPlayerDetail tr").filter(has_text="gold").get_by_text(str(gold), exact=True).wait_for()
        assert page.locator("#gmPlayerDetail .val").nth(1).inner_text() == str(initial["unread_mail_count"])
        assert initial["unread_mail_count"] == expected_unread
        assert len(list_activities(target)) == expected_activity
        page.screenshot(path=out / ("player-" + user + ".png"))
        page.fill("#gmPlayerSearch", "无匹配的玩家")
        page.click("#gmPlayerSearchBtn")
        page.locator("#gmPlayerList").get_by_text("暂无玩家").wait_for()
        assert page.is_hidden("#gmPlayerDetail")
        pane(page, "overview")
        page.locator("#gmOverviewStats .baas-kpi-chip").first.wait_for()
        pane(page, "ops-overview")
        page.locator("#gmOpsOvMeta").get_by_text("production", exact=True).wait_for()
        assert not errors, errors
        assert controls == [get_player_detail(target, untouched), get_player_detail(other, foreign)]
        assert list_activities(other) == other_activities
        print(user, "players, mail, wallet, activity, dashboard, analytics, audit PASS", gold,
              initial["unread_mail_count"], flush=True)
        page.close()
