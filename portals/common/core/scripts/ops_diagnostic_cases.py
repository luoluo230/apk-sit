"""Exercise development-only diagnostics and alerts against a disposable local portal."""
import csv
from io import StringIO


def check_diagnostics(page, base, out):
    from services.ops.topology_registry import _save_nodes
    from report_browser_cases import check_widths

    project = "canvasqa"
    env = "development"
    api = base + "/api/ops-platform/"
    path = base + "/admin/projects/" + project
    scope = dict(project_id=project, env_key=env)
    page.set_default_timeout(18000)
    _save_nodes([dict(id="qa-loopback", name="隔离断连节点", project_id=project, env=env,
                      topology_id="default-qa", role="gateway", enabled=True)])
    original = page.request.get(api + "overview", params=scope).json()
    assert original["summary"]["offline_nodes"] == 1, original["summary"]
    assert page.request.get(api + "overview", params=dict(scope, env_key="testing")).ok
    assert page.request.get(api + "overview", params=dict(scope, project_id="anotherqa")).ok
    events = page.request.get(api + "events", params=scope).json()["events"]
    matches = [row for row in events if row.get("node_id") == "qa-loopback"]
    print("alerts retained after switching project and environment", len(matches), flush=True)
    page.goto(path + "/diagnostics?env_key=" + env)
    page.locator("#diagTableWrap tbody tr").first.wait_for()
    page.fill("#fNode", "qa-loopback")
    page.select_option("#fStatus", "OFFLINE")
    page.select_option("#fRole", "gateway")
    assert page.locator("#diagTableWrap tbody tr").count() == 1
    with page.expect_response("**/diagnostics/summary?*") as loaded:
        page.click("#btnRefreshDiag")
    assert loaded.value.ok
    page.wait_for_load_state("networkidle")
    rows = page.locator("#diagTableWrap tbody tr")
    print("filtered count after refresh", rows.count(), flush=True)
    assert len(matches) == 1 and rows.count() == 1
    assert "qa-loopback" in rows.first.inner_text()
    with page.expect_download() as file:
        page.click("#btnExportDiag")
    records = list(csv.DictReader(StringIO(file.value.path().read_text(encoding="utf-8-sig"))))
    assert len(records) == 1 and records[0]["id"] == "qa-loopback"
    check_widths(page)
    assert records[0]["severity"] == "critical" and records[0]["sampled_at"] != "—"
    assert records[0]["topology_id"] == "default-qa"
    assert page.input_value("#fRole") == "gateway" and page.input_value("#fStatus") == "OFFLINE"
    node_button = rows.first.get_by_role("button", name="qa-loopback", exact=True)
    node_button.press("Enter")
    page.locator("#diagDetail").wait_for()
    assert "qa-loopback" in page.inner_text("#diagDetail")
    page.keyboard.press("Escape")
    page.locator("#diagDetail").wait_for(state="hidden")
    assert node_button.evaluate("el => el === document.activeElement")
    rows.first.get_by_text("查看详情").click()
    assert "离线" in page.inner_text("#diagDetail")
    assert "target_key=node%3Aqa-loopback" in page.locator(".op-repairs a").first.get_attribute("href")
    page.screenshot(path=out / "detail.png")
    page.keyboard.press("Escape")
    page.fill("#fNode", "no-match")
    assert page.locator("#btnExportDiag").is_disabled()
    page.click("#btnClearDiag")
    rows.nth(1).wait_for()
    page.route("**/diagnostics/summary?*", lambda route: route.abort(), times=1)
    page.click("#btnRefreshDiag")
    page.locator("#diagResult").get_by_text("加载失败", exact=False).wait_for()
    assert rows.count() == 0 and page.locator("#btnExportDiag").is_disabled()
    page.click("#btnRefreshDiag")
    rows.nth(1).wait_for()
    page.set_viewport_size(dict(width=1440,height=900))
    page.mouse.move(1, 1)
    assert rows.count() == 7
    assert page.evaluate("""() => {
      const table = document.querySelector('#diagTableWrap table');
      const header = getComputedStyle(table.querySelector("th"));
      return header.backgroundColor === "rgb(245, 247, 251)" && header.fontSize === "14px" &&
        getComputedStyle(table.querySelector("td:last-child")).textAlign === "right" &&
        table.getBoundingClientRect().height === 466;
    }""")
    assert page.evaluate("""() => {
      const loaded = performance.getEntriesByType("resource");
      return ["operations.css", "ops_platform_diagnostics.js"].every(name =>
        loaded.some(r=>r.name.includes(name+"?v=20261230-8")));
    }""")
    print("Diagnosis geometry", page.evaluate("""() => Array.from(document.querySelectorAll(
        '.diag-page .record-heading, #diagMetrics, #diagFilter, #diagTableWrap th, #diagTableWrap tbody tr:first-child'
    )).map(e=>{const r=e.getBoundingClientRect();return [e.tagName,r.x,r.y,r.width,r.height]})"""), flush=True)
    capture = page.screenshot(path=out / "diagnostics.png", timeout=15000)
    (out / "surface-27-1440.png").write_bytes(capture)
    print("role, status, id, detail, filtered CSV, reset, failure and reload PASS", flush=True)

    from services.ops.storage import _now_iso, _save_agent_jobs
    current = dict(status="RUNNING", lease=dict(agent_id="local-qa", leased_at=_now_iso()),
                   node_id="qa-loopback", payload=scope, **scope)
    _save_agent_jobs([dict(current, job_id="lease-active"),
                      dict(current, job_id="lease-expired", lease=dict(leased_at="2021-01-01T00:00:00Z")),
                      dict(current, job_id="lease-done", status="SUCCESS"),
                      dict(current, job_id="lease-other", env_key="testing", payload=dict(scope, env_key="testing"))])
    overview = path + "/ops?env_key=" + env
    page.goto(overview)
    page.locator("#kpiNodes").get_by_text("1", exact=True).wait_for()
    assert page.inner_text("#kpiRunning") == "1", page.inner_text(".op-home")
    assert page.inner_text("#kpiAbnormal") == "1" and page.inner_text("#kpiHealthy") == "0"
    assert "topology_id=default-qa" in page.get_attribute("#opCanvas", "href")
    details = page.locator('a[href="#opDetails"]')
    assert page.is_hidden("#opDetails")
    page.wait_for_selector("#opRefresh:enabled", state="attached")
    page.screenshot(path=out / "offline-monitor.png")
    details.press("Enter")
    assert page.locator("#opDetailsHeading").evaluate("el=>document.activeElement===el")
    assert "离线" in page.inner_text("#opSamples") and "QPS —" in page.inner_text("#opSamples")
    page.keyboard.press("Escape")
    assert page.is_hidden("#opDetails") and details.evaluate("el=>document.activeElement===el")
    details.click()
    page.reload()
    page.locator("#opSamples article").wait_for()
    page.locator("#eventSummary").get_by_text("节点状态异常", exact=False).wait_for()
    links = page.locator(".op-home a").evaluate_all("links => links.map(a=>a.href)")
    for href in links:
        if "#" not in href:
            reply = page.request.get(href)
            assert reply.ok, (href, reply.status)
    check_widths(page)
    page.set_viewport_size(dict(width=1440,height=900))
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=out / "overview.png")
    page.route("**/ops-platform/events?*", lambda route: route.abort(), times=1)
    page.goto(overview)
    page.locator("#opFeedback").get_by_text("事件加载失败", exact=False).wait_for()
    assert page.inner_text("#kpiNodes") == "1"
    page.route("**/ops-platform/overview?*", lambda route: route.abort(), times=1)
    page.reload()
    page.locator("#opFeedback").get_by_text("运行数据加载失败", exact=False).wait_for()
    assert page.inner_text("#kpiNodes") == "—"
    assert "topology_id=" not in page.get_attribute("#opCanvas", "href")
    page.reload()
    page.wait_for_selector("#opCanvas[href*='topology_id=default-qa']")
    page.click("#opCanvas")
    page.wait_for_selector(".ops-topology-app")
    assert "topology_id=default-qa" in page.url and "env_key=development" in page.url
    print("scoped leases, alerts, links, independent failures and exact canvas PASS", flush=True)
