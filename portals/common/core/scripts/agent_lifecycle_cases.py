"""Exercise detail reads and lifecycle transitions against the scoped HTTP site."""


from pathlib import Path
from time import monotonic
from urllib.parse import urljoin


def check_lifecycle(tab, out, assets):
    tab.bring_to_front()
    calls = []
    tab.on("request", lambda req: calls.append(req.url) if "/services/logs?" in req.url or
           "/agent/detail?" in req.url else None)
    for resource in ("api", "agent_tables", "agent_panels", "agent_actions", "agent_detail",
                     "agent_boot", "agent_logs", "agent_services", "agent_metrics", "agent_charts"):
        name = f"ops_platform_{resource}.js"
        version = ("20261230-agent-approval-5" if resource in ("agent_detail", "agent_actions", "agent_services")
                   else "20261230-agent-create-2")
        src = tab.locator(f'script[src*="{name}"]').get_attribute("src")
        assert src == f"/static/{name}?v={version}", src
        url = urljoin(tab.url, src)
        # A cached resource may have zero Resource Timing bytes. Inspect the browser response itself.
        assert url in assets, src
        response = assets[url]
        actual = response.body()
        expected = (Path(__file__).resolve().parents[1] / "static" / name).read_bytes()
        assert response.ok and actual == expected, (src, response.status, len(actual), len(expected))
    print("Agent detail loaded 10 matching scripts", flush=True)
    tab.locator("#detailMetaLine").get_by_text("开发环境", exact=False).wait_for(timeout=5500)
    assert "初始化失败" not in tab.inner_text("#detailFlash")
    assert tab.locator("#detailEditBtn").is_enabled()
    assert "--%" not in tab.inner_text("#tab-overview")
    for panel in ("overview", "device", "metrics", "jobs", "logs", "events", "audit", "config", "services"):
        tab.click(f'[data-tab="{panel}"]')
        assert tab.locator("#tab-" + panel).is_visible()
        assert tab.locator("#tab-" + panel).inner_text().strip(), panel
    read = tab.locator('#tab-services [data-service-action="logs"][data-service-id="same-service"]').first
    for width in (1920, 1440, 1280, 768, 390, 375):
        tab.set_viewport_size(dict(width=width, height=900))
        assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    tab.set_viewport_size(dict(width=1440, height=900))
    tab.screenshot(path=out / "agent-services.png")
    read.wait_for(timeout=5000)
    with tab.expect_response(lambda r: "/services/logs?" in r.url) as reply:
        read.click()
    assert reply.value.status == 404 and "env_key=development" in reply.value.url
    tab.locator("#serviceLogStats").get_by_text("当前环境没有该服务的本地日志").wait_for(timeout=4000)
    assert not tab.locator("#serviceLogLines").inner_text()
    assert tab.locator("#serviceLogStats").evaluate("el => getComputedStyle(el).color") == "rgb(201, 50, 63)"
    tab.screenshot(path=out / "agent-log-rejected.png")
    tab.wait_for_timeout(2750)
    assert len([url for url in calls if "/services/logs?" in url]) == 1
    with tab.expect_response(lambda r: "/services/logs?" in r.url) as retry:
        tab.click("#serviceLogRefresh")
    assert retry.value.status == 404
    # Deliver input and dismissal within one browser task, before the debounce
    # deadline even when the browser and the test runner are both under load.
    tab.locator("#serviceLogSearch").evaluate("""input => {
        input.value = '取消检索';
        input.dispatchEvent(new Event('input', {bubbles: true}));
        document.getElementById('serviceLogClose').click();
    }""")
    tab.locator("#serviceLogModal").wait_for(state="hidden")
    tab.wait_for_timeout(550)
    assert len([url for url in calls if "/services/logs?" in url]) == 2
    # Keep the first real response pending while the operator dismisses the modal.
    def dismiss(route):
        response = route.fetch()
        assert response.status == 404
        tab.evaluate("document.getElementById('serviceLogClose').click()")
        route.fulfill(response=response)

    tab.route("**/services/logs?*", dismiss, times=1)
    with tab.expect_request(lambda r: "/services/logs?" in r.url):
        read.click()
    tab.locator("#serviceLogModal").wait_for(state="hidden", timeout=5000)
    tab.evaluate("dispatchEvent(new PageTransitionEvent('pagehide', {persisted:true}))")
    before = len(calls)
    tab.wait_for_timeout(5300)
    assert len(calls) == before, calls
    # Measure two actual refreshes. A fixed sleep can finish before Chrome delivers
    # its next timer task on a busy worker, or miss a second overlapping interval.
    ticks = []
    tab.on("request", lambda req: ticks.append(monotonic()) if "/agent/detail?" in req.url else None)
    with tab.expect_response(lambda r: "/agent/detail?" in r.url) as restored:
        tab.evaluate("dispatchEvent(new PageTransitionEvent('pageshow', {persisted:true}))")
    assert restored.value.ok and "include=all" in restored.value.url
    for expected in (2, 3):
        refreshed = tab.wait_for_event("response", predicate=lambda r: "/agent/detail?" in r.url, timeout=8500)
        assert refreshed.ok and "include=core" in refreshed.url, calls
        assert len(calls) == before + expected and len(ticks) == expected, calls
    gaps = [round(b - a, 2) for a, b in zip(ticks, ticks[1:])]
    print("Real page restore and refresh intervals", gaps, flush=True)
    assert min(gaps) > 3.5 and max(gaps) < 8.5, gaps
    assert tab.locator("#serviceLogModal").is_hidden()
    print("Agent detail: log refusal, retry, dismiss, pagehide and single timer restore PASS", flush=True)
