"""Test the integrated GameServer manager in a temporary portal."""


def check_hub(admin, tabs, base, out):
    url = base + "/admin/projects/canvasqa/server-management?env_key=testing"
    endpoint = base + "/api/server-management/topologies"
    scope = dict(project_id="canvasqa", env_key="testing")
    for user, page in {"admin": admin, **tabs}.items():
        if not page.locator('meta[name="csrf-token"]').count():
            page.goto(base + "/workspace")
        csrf = {"X-CSRFToken": page.locator('meta[name="csrf-token"]').get_attribute("content")}
        status = page.goto(url, wait_until="domcontentloaded").status
        if user == "outside":
            assert status == 403
            assert page.request.post(endpoint, headers=csrf, data=dict(scope, topology_id="denied", name="拒绝")).status == 403
            assert page.request.get(endpoint, params=scope).json()["data"]["items"] == []
            print(user, "GameServer manager denied PASS", flush=True)
            continue
        assert status == 200
        assert not page.locator("#smBaasMonitor").count()
        page.locator('.sm-hub-card[data-id="test-qa"]').wait_for()
        assert "realms2" in page.locator('script[src*="server_management_hub.js"]').get_attribute("src")
        assert page.locator(".sm-hub-card").count() == 1
        assert not page.locator('a[href*="/canvasqa/baas-gm"]').count()
        assert page.locator('a[href*="/canvasqa/agents"]').count()
        href = page.locator('.sm-hub-card-actions a').first.get_attribute("href")
        assert "env_key=testing" in href and "topology_id=test-qa" in href, href
        for width in (375, 390, 768, 1280, 1920, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (user, width)
        page.screenshot(path=out / ("manager-" + user + ".png"))
        if user == "reader":
            assert page.is_disabled("#smCreateBtn")
            assert not page.locator(".sm-hub-card-actions button:enabled").count()
            for method in ("PATCH", "DELETE"):
                r = page.request.fetch(endpoint + "/test-qa", method=method, headers=csrf, data=dict(scope, disabled=True))
                assert r.status == 403, (method, r.status)
            print(user, "GameServer read-only PASS", flush=True)
            continue
        target = "hub-" + user
        page.click("#smCreateBtn")
        assert page.input_value('#smForm [name=env_key]') == "testing"
        page.fill("#smForm [name=name]", "隔离游戏服")
        page.fill("#smForm [name=resource_id]", target)
        with page.expect_response(lambda r: r.url == endpoint and r.request.method == "POST") as created:
            page.locator("#smForm [type=submit]").evaluate("el => {el.click();el.click()}")
        assert created.value.status == 201, created.value.text()[:160]
        card = page.locator(f'.sm-hub-card[data-id="{target}"]')
        card.wait_for()
        card.locator("[data-edit]").click()
        page.fill('#smForm [name=description]', "重载后仍在")
        with page.expect_response(lambda r: r.request.method == "PATCH" and target in r.url) as edited:
            page.click("#smForm [type=submit]")
        assert edited.value.ok, edited.value.text()[:160]
        card.get_by_text("重载后仍在").wait_for()
        page.reload()
        card.get_by_text("重载后仍在").wait_for()
        for label in ("启用", "禁用"):
            card.locator("[data-toggle]").click()
            card.get_by_text(label, exact=True).wait_for()
        mismatch = page.request.patch(endpoint + "/" + target, headers=csrf, data=dict(scope, env_key="development", disabled=True))
        assert mismatch.status == 400
        page.once("dialog", lambda d: d.dismiss())
        card.locator("[data-delete]").click()
        assert card.is_visible()
        page.once("dialog", lambda d: d.accept())
        with page.expect_response(lambda r: r.request.method == "DELETE" and target in r.url) as deleted:
            card.locator("[data-delete]").click()
        assert deleted.value.ok
        page.locator('.sm-hub-card[data-id="test-qa"]').wait_for()
        assert page.request.get(endpoint, params=scope).json()["data"]["count"] == 1
        print(user, "GameServer manager, edit, reload, toggle, mismatch and delete PASS", flush=True)


def check_events(admin, tabs, base, out):
    from services.ops.constants import OPS_ALERT_SNAPSHOT_KEY
    from services.ops import storage

    prev = storage._load_json_config(OPS_ALERT_SNAPSHOT_KEY, {})
    scope = dict(project_id="canvasqa", env_key="development", agent_id="scope-0")
    rows = [dict(scope, id="match", title="当前设备告警", severity="critical", status="open"),
            dict(scope, id="resolved", title="已恢复事件", severity="warn", status="resolved"),
            dict(scope, id="wrong-project", project_id="anotherqa"),
            dict(scope, id="wrong-env", env_key="testing"),
            dict(scope, id="wrong-agent", agent_id="scope-01", service_id="same-service"),
            dict(id="similar", details="agent=scope-01"),
            dict(id="history", details="agent=scope-0", severity="info")]
    storage._save_json_config(OPS_ALERT_SNAPSHOT_KEY, {"alerts": rows})
    try:
        for user, page in {"admin": admin, **tabs}.items():
            res = page.request.get(base + "/api/ops-platform/agent/detail", params=dict(scope, include="events"))
            if user == "outside":
                assert res.status == 403
                continue
            assert res.ok
            ids = {r["id"] for r in res.json()["events"] if r.get("id")}
            assert ids.intersection({r["id"] for r in rows}) == {"match", "resolved", "history"}, ids
            page.goto(base + "/admin/projects/canvasqa/agent-detail?agent_id=scope-0&env_key=development")
            page.locator("#detailMetaLine").get_by_text("开发环境", exact=False).wait_for()
            page.click('[data-tab="events"]')
            page.locator("#tab-events").get_by_text("当前设备告警", exact=False).wait_for()
            colors = page.locator("#tab-events .agent-event-level").evaluate_all(
                "rows => rows.map(el => getComputedStyle(el).color)")
            assert len(set(colors)) >= 3, colors
            page.screenshot(path=out / ("alerts-" + user + ".png"))
            print(user, "agent alerts, exact ID, scope and severity PASS", flush=True)
    finally:
        storage._save_json_config(OPS_ALERT_SNAPSHOT_KEY, prev)
