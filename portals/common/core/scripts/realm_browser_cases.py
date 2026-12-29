"""Run only against the temporary GM server on localhost."""
from urllib.parse import urlsplit, parse_qs


def check_realms(browser, base, password, prod, dev, out):
    from threading import Thread
    from unittest.mock import patch
    from werkzeug.serving import make_server
    from server_frameworks.casual_baas.standalone_app import create_baas_app

    server = make_server("127.0.0.1", 0, create_baas_app(), threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with patch.dict("os.environ", BAAS_PORT=str(server.server_port), BAAS_HOST="127.0.0.1"):
            check_scopes(browser, base, password, prod, dev, out)
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    # Probe the same port after the isolated listener is closed. Do not use a live default instance.
    with patch.dict("os.environ", BAAS_PORT=str(server.server_port), BAAS_HOST="127.0.0.1"):
        check_offline(browser, base, password, dev, out)


def check_offline(browser, base, password, dev, out):
    from topology_browser_gate import login

    page = browser.new_page(viewport={"width": 1440, "height": 900})
    login(page, base, password)
    page.goto(base + "/admin/projects/cloudcape/server-management?env_key=development")
    page.locator("#smOpenRealm").wait_for(timeout=18000)
    for label in ("Health", "Ready"):
        assert page.locator(".sm-kpi").filter(has_text=label).locator(".val").inner_text() == "FAIL"
    assert page.locator("#smQualifyBody .sm-qualify-check .sm-pill").all_inner_texts() == ["未测", "未测", "FAIL"]
    with page.expect_response(lambda r: dev + "/qualify/status?" in r.url, timeout=18000) as refresh:
        page.click("#smQualifyStatusBtn")
    data = refresh.value.json()["data"]
    assert data["deployment_qualified"] is False and data["infra"]["ok"] is False
    assert not data["infra"]["health_ok"] and not data["infra"]["ready_ok"]
    page.screenshot(path=out / "offline.png", full_page=True)
    print("Closed listener, health, ready and qualification agree PASS", flush=True)
    page.close()


def check_scopes(browser, base, password, prod, dev, out):
    from topology_browser_gate import login
    from services.baas.realm_service import list_realms

    hub = base + "/admin/projects/cloudcape/server-management?env_key="
    api = base + "/api/projects/cloudcape/baas/"
    endpoint = api + "services/" + dev + "/realms"
    for user in ("林遥", "editor", "reader", "outside"):
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        tab = context.new_page()
        tab.set_default_timeout(8500)
        login(tab, base, password, user)
        token = {"X-CSRFToken": tab.locator('meta[name="csrf-token"]').get_attribute("content")}
        if user == "outside":
            for url in (hub + "development", api + "runtime-status?env_key=development", endpoint):
                assert tab.request.get(url, max_redirects=0).status == 403, url
            assert tab.request.post(endpoint, headers=token, data={"name": "拒绝"}).status == 403
            print("Outside hub, monitor and realm read/write denied PASS", flush=True)
            context.close()
            continue

        errors, calls = [], []
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.on("request", lambda r: calls.append((r.method, r.url)) if r.url.startswith(api) else None)
        assert tab.goto(hub + "development").ok
        tab.locator("#smOpenRealm").wait_for()
        assert tab.locator("#smBaasMonitorBody .sm-kpi").filter(has_text="Health").locator(".val").inner_text() == "OK"
        assert tab.locator("#smBaasMonitorBody .sm-kpi").filter(has_text="Ready").locator(".val").inner_text() == "OK"
        assert tab.locator("#smQualifyBody .sm-qualify-check .sm-pill").all_inner_texts()[:2] == ["未测", "未测"]
        assert "realms2" in tab.locator('script[src*="server_management_hub.js"]').get_attribute("src")
        assert dev in tab.locator("#smOpenGm").get_attribute("href")
        assert "env_key=development" in tab.locator("#smOpenCasual").get_attribute("href")
        assert not tab.locator('a[href*="/cloudcape/agents"]').count()
        for width in [1920, 1280, 768, 375, 390, 1440]:
            tab.set_viewport_size({"width": width, "height": 900})
            overflow = tab.evaluate("document.documentElement.scrollWidth - innerWidth")
            assert not overflow, (user, width, overflow)
        tab.screenshot(path=out / ("hub-" + user + ".png"), full_page=True)
        if user == "reader":
            assert not tab.locator("#smRealmPanel button:enabled, #smSecretRotate, #smQualifyLoadBtn").count()
            before = list_realms(dev)
            item = endpoint + "/" + before[0]["realm_id"]
            for url, method in ((endpoint, "POST"), (item, "PATCH"), (item, "DELETE")):
                assert tab.request.fetch(url, method=method, headers=token, data={"name": "拒绝"}).status == 403
            assert list_realms(dev) == before
        else:
            peer = tab.context.new_page()
            assert peer.goto(hub + "production").ok
            peer.locator("#smOpenRealm").wait_for()
            assert prod in peer.locator("#smOpenGm").get_attribute("href")
            baseline = list_realms(prod)
            assert tab.request.post(endpoint + "?env_key=production", data={"name": "拒绝"}, headers=token).status == 400
            tab.click("#smOpenRealm")
            tab.click("#smRealmDialogCancel")
            assert tab.is_hidden("#smRealmDialog")
            tab.click("#smOpenRealm")
            tab.fill('#smRealmForm [name="name"]', "临时区-" + user)
            tab.fill('#smRealmForm [name="max_online"]', "41")
            submit = tab.locator("#smRealmForm [type=submit]")
            with tab.expect_response(lambda r: r.request.method == "POST" and endpoint in r.url) as response:
                submit.evaluate("el => {el.click();el.click()}")
            assert response.value.status == 201, response.value.text()[:150]
            rid = response.value.json()["data"]["realm_id"]
            row = tab.locator(f'tr[data-realm-id="{rid}"]')
            row.wait_for()
            assert sum(m == "POST" and endpoint in url for m, url in calls) == 1
            row.locator(".sm-realm-edit").click()
            tab.fill('#smRealmForm [name="max_online"]', "57")
            with tab.expect_response(lambda r: r.request.method == "PATCH" and rid in r.url) as changed:
                submit.click()
            assert changed.value.ok
            tab.reload()
            row.wait_for()
            assert "57" in row.inner_text(), row.inner_text()
            tab.once("dialog", lambda d: d.accept("重命名"))
            row.locator(".sm-realm-rename").click()
            row.get_by_text("重命名", exact=True).wait_for()
            tab.once("dialog", lambda d: d.dismiss())
            row.locator(".sm-realm-del").click()
            assert row.is_visible()
            tab.once("dialog", lambda d: d.accept())
            row.locator(".sm-realm-del").click()
            row.wait_for(state="detached")
            tab.locator("#smOpenRealm").wait_for()
            assert not any(r["realm_id"] == rid for r in list_realms(dev))
            assert baseline == list_realms(prod)
            peer.close()
        assert all(parse_qs(urlsplit(url).query).get("env_key") == ["development"] for _, url in calls), calls
        assert not errors, errors
        tab.route("**/runtime-status?*", lambda route: route.abort())
        tab.click("#smMonitorRefresh")
        tab.locator("#smRealmPanel").get_by_text("加载失败", exact=False).wait_for()
        assert not tab.locator("#smOpenGm[href], #smRealmPanel button").count()
        tab.unroute("**/runtime-status?*")
        tab.click("#smMonitorRefresh")
        tab.locator("#smOpenRealm").wait_for()
        print(user, "realm rights, persistence, environment scope, refresh and six widths PASS", flush=True)
        context.close()
