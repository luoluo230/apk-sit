"""Compare live, loopback-only WS traffic to the developer portal in the same disposable cluster."""
from contextlib import closing
import secrets

import websocket

from gateway_notice_gate import send, receive, heartbeat
from report_browser_cases import check_widths


def check_telemetry(page, base, project, env, cluster, out):
    out.mkdir(parents=True, exist_ok=True)
    url = f"{base}/admin/projects/{project}/ops?env_key={env}"
    with page.expect_response("**/ops-platform/overview?*") as first:
        page.goto(url)
    assert first.value.ok
    initial = first.value.json()["nodes"][0]
    samples = page.locator("#opSamples")
    page.wait_for_selector("#opRefresh:enabled", state="attached")
    page.mouse.move(1, 1)
    page.screenshot(path=out / "surface-31-1440.png")
    page.click('[aria-controls="opDetails"]')
    page.wait_for_selector("#opRefresh:enabled")
    print("Before WS", {k: initial.get(k) for k in
          ("status", "window_requests", "qps", "p99_ms", "latency_samples")}, flush=True)
    assert initial["window_requests"] == 0 and initial["qps"] == 0
    assert initial["p99_ms"] is None and initial["latency_samples"] == 0
    assert "QPS 0" in samples.inner_text() and "P99 —" in samples.inner_text()
    port, path = cluster["gateway"]
    with closing(websocket.create_connection(f"ws://127.0.0.1:{port}/{path.strip('/')}/", timeout=6)) as ws:
        ws.seq = 1
        send(ws, 10001, "Login_c2s", {"Username":"rate" + secrets.token_hex(5),
                                      "Password":secrets.token_urlsafe(16)})
        token = receive(ws, 10002)["Token"]["Token"]
        for _ in range(12):
            heartbeat(ws, token)
        with page.expect_response("**/ops-platform/overview?*") as updated:
            page.click("#opRefresh")
        page.wait_for_selector("#opRefresh:enabled")
        node = updated.value.json()["nodes"][0]
        count = node["window_requests"]
        print("Live WS", {k: node.get(k) for k in
              ("status", "window_requests", "qps", "p99_ms", "latency_samples")}, flush=True)
        assert count >= 13 and node["window_seconds"] == 60 and node["qps"] == count / 60
        assert node["latency_samples"] >= 12 and node["p99_ms"] is not None
        assert f"请求数 {count}" in samples.inner_text()
        assert f"QPS {round(count / 60, 3):g}" in samples.inner_text()
        for width in (1440, 390):
            page.set_viewport_size(dict(width=width, height=900))
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
            assert page.locator("#opSamples").evaluate(
                "el=>{const r=el.getBoundingClientRect();return r.top>110 && r.bottom<=innerHeight}")
            page.screenshot(path=out / f"overview-{width}.png")
        check_widths(page)
        page.route("**/ops-platform/overview?*", lambda route: route.abort(), times=1)
        page.click("#opRefresh")
        samples.get_by_text("未取得运行数据", exact=True).wait_for()
        assert not samples.locator("article").count()
        page.click("#opRefresh")
        samples.locator("article").wait_for()
        assert f"请求数 {count}" in samples.inner_text()
        print("Portal idle, WS requests, real measurements, six widths, outage and retry PASS", flush=True)
