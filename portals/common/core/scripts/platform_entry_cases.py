"""Check developer entry links and re-selection against a disposable admin portal."""
from collections import Counter
from urllib.parse import urlsplit

from playwright.sync_api import expect


def check_entries(page, base, out):
    project = base + "/admin/projects/canvasqa/"
    api = base + "/api/projects/canvasqa/"
    calls = Counter()
    bad = []
    page.on("request", lambda r: calls.update([urlsplit(r.url).path]) if r.resource_type in ("xhr", "fetch") else None)
    page.on("response", lambda r: bad.append([urlsplit(r.url).path, r.status]) if r.status >= 400 else None)
    page.goto(project + "overview?tab=channels&env_key=development")
    expect(page.locator("#overviewManifestStatus")).to_contain_text("尚未注册")
    expect(page.locator("#project-channels")).to_contain_text("官方渠道")
    assert calls["/admin/channels"] == calls["/admin/projects/get/canvasqa"] == 1, calls
    for attempt in range(2):
        with page.expect_response(api + "overview*") as loaded:
            if attempt:
                page.click("[data-refresh-overview]")
            else:
                page.goto(project + "overview")
        assert loaded.value.ok
        assert calls["/api/projects/canvasqa/overview"] == attempt + 1
    print("Channel list once, missing Manifest, overview and manual refresh PASS", flush=True)
    page.goto(project + "agent-detail?env_key=development")
    page.get_by_text("返回 Agent 管理重新选择").click()
    assert urlsplit(page.url).path.endswith("/canvasqa/agents")
    assert calls["/api/ops-platform/agent/detail"] == 0
    print("Missing Agent returns to current project without polling PASS", flush=True)
    page.goto(project + "environments/development?open_topology_drawer=1&env_key=development")
    expect(page.locator("#topologyDrawerSummary")).to_contain_text("已失效")
    assert page.is_disabled("#topologyDrawerSave") and page.is_disabled("#topologyDrawerClear")
    assert not calls["/api/projects/canvasqa/topology-binding-picker"]
    page.press("button[data-drawer-close]", "Enter")
    page.locator("#topologyBindingDrawer").wait_for(state="hidden")
    choose = page.locator("[data-open-topology-drawer]").first

    def open_picker():
        page.locator('[data-card-tab="server"]').first.click()
        with page.expect_response(api + "topology-binding-picker?*") as result:
            choose.click()
        assert result.value.ok, result.value.status
        expect(page.locator("#topologyDrawerSave")).to_be_enabled()

    open_picker()
    page.keyboard.press("Escape")
    expect(page.locator("#topologyBindingDrawer")).to_be_hidden()
    expect(choose).to_be_focused()
    open_picker()
    page.locator(".topology-drawer-backdrop").click(position={"x": 5, "y": 5})
    expect(page.locator("#topologyBindingDrawer")).to_be_hidden()
    open_picker()
    page.click('[data-select-topology="default-qa"]')
    with page.expect_response(api + "topology-bindings") as result:
        page.click("#topologyDrawerSave")
    assert result.value.ok, result.value.text()[:150]
    expect(page.locator("#topologyBindingDrawer")).to_be_hidden()
    page.goto(project + "environments/development")
    open_picker()
    expect(page.locator('[data-select-topology="default-qa"]')).to_have_text("已选")
    page.screenshot(path=out / "binding.png")
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_response(api + "topology-bindings/scope") as result:
        page.click("#topologyDrawerClear")
    assert result.value.ok
    expect(page.locator("#topologyBindingDrawer")).to_be_hidden()
    print("Missing scope, new channel selection, save, reload and clear PASS", flush=True)
    assert not bad, bad
    page.goto(base + "/admin/api-docs")
    page.locator("#api-reader input").fill("/api/openapi.json")
    page.locator("#api-operations summary").click()
    expect(page.locator("#api-operations pre")).to_contain_text('"responses"')
    page.locator("#api-reader a").click()
    page.locator("#swagger-ui .opblock-tag").first.wait_for(timeout=25000)
    page.locator("#swagger-ui input.operation-filter-input").fill("/api/openapi.json")
    tag = page.locator("#swagger-ui .opblock-tag")
    expect(tag).to_have_count(1)
    tag.first.click()
    expect(page.locator("#swagger-ui .opblock-summary-path").first).to_contain_text("/api/openapi.json")
    page.screenshot(path=out / "api-docs.png")
    assert not bad, bad
    print("OpenAPI search and expand PASS", flush=True)
