"""Exercise real heartbeat samples and history in a disposable development site."""
from datetime import datetime, timezone
import secrets
from time import monotonic

import psutil
import requests


def check_metrics(page, base, out):
    from playwright.sync_api import expect
    from services.ops import topology_registry as registry
    from services.ops.agent_registry import _parse_iso_ts
    from topology_browser_gate import API, ENV, PROJECT, SCOPE

    agent_id, nid = "sample-owner", "auth-01"
    token = secrets.token_urlsafe()
    registry._save_nodes([dict(id=nid, project_id=PROJECT, env=ENV, enabled=True, ops_write_key=token)])
    registry._save_scope_agent_binding("default-qa", nid, agent_id)
    scope = dict(SCOPE, agent_id=agent_id)
    root = base + API

    def send(action, **payload):
        data = dict(scope, device_id="qa-heartbeat", node_id=nid, **payload)
        response = requests.post(root + "agent/" + action, headers={"X-Agent-Token": token}, json=data, timeout=10)
        assert response.status_code == 200, response.status_code

    def read():
        response = page.request.get(root + "agent/detail", params=dict(scope, include="core,metrics"))
        assert response.ok, response.status
        data = response.json()
        points = data["metrics_history"]["points"]
        print("metrics", data["agent"].get("metrics_live"), data["overview"].get("cpu_percent"),
              "history", len(points), flush=True)
        return data

    def inventory(expected):
        path = f"/api/projects/{PROJECT}/environments/{ENV}/runtime-overview"
        response = page.request.get(base + path)
        assert response.ok, (path, response.status)
        cpu = response.json()["data"]["dashboard"]["resource_trends"]["cpu"]
        print("environment", cpu["value"], "history", len(cpu["series"]), flush=True)
        assert cpu["value"] == expected
        for route in ("agents", "agents/devices"):
            result = page.request.get(root + route, params=SCOPE)
            assert result.ok, (route, result.status)
            data = result.json()
            rows = data["agents"] if route == "agents" else [a for d in data["devices"] for a in d["agents"]]
            item = next(a for a in rows if a["agent_id"] == agent_id)
            assert item["metrics_live"] == (expected is not None), route
            assert item["metrics"].get("cpu_percent") == expected, route
            assert 0 <= item["last_seen_age_sec"] <= 45, route

    def screen(name, cpu, curves):
        target = "--" if cpu is None else str(int(cpu + .5)) + "%"
        value = "#tab-overview .agent-chart-head strong"
        page.wait_for_function("""([selector, expected, curves]) => {
            const fields = [...document.querySelectorAll(selector)];
            return fields[0]?.textContent === expected && fields[2]?.textContent === '--'
                && document.querySelectorAll('#tab-overview .agent-chart-empty').length === 3 - curves;
        }""", arg=[value, target, curves], timeout=27000)
        print("browser", name, page.locator(value).all_text_contents(), "curves", curves, flush=True)
        expected = "实时采样" if cpu is not None else ("历史采样" if curves else "暂无实时采样")
        label = page.locator("#tab-overview .agent-detail-card-head").filter(has_text="监控指标")
        assert label.locator("span").inner_text() == expected
        page.screenshot(path=str(out / (name + ".png")), full_page=True)

    now = datetime.now(timezone.utc)
    delta = _parse_iso_ts(now.isoformat().replace("+00:00", "Z")) - now.timestamp()
    print("UTC parsing offset", delta, flush=True)
    send("register")
    empty = read()
    inventory(None)
    detail_url = f"{base}/admin/projects/{PROJECT}/agent-detail?env_key={ENV}&agent_id={agent_id}"
    assert page.goto(detail_url).ok
    screen("empty", None, 0)
    footer = page.locator("#tab-overview .agent-system-footer").inner_text()
    assert "操作系统: --" in footer and "架构: --" in footer, footer
    samples = []
    for _ in range(2):
        metrics = dict(cpu_percent=psutil.cpu_percent(interval=.15), mem_percent=psutil.virtual_memory().percent)
        samples.append(metrics)
        send("heartbeat", metrics=metrics)
        print("real heartbeat", metrics, flush=True)
        current = read()
    inventory(metrics["cpu_percent"])
    screen("live", metrics["cpu_percent"], 2)
    again = read()
    send("heartbeat")
    missing = read()
    inventory(None)
    screen("cleared", None, 2)
    assert abs(delta) < .001
    assert not empty["agent"]["metrics_live"] and not empty["metrics_history"]["points"]
    points = current["metrics_history"]["points"]
    assert len(points) == 2 and points == again["metrics_history"]["points"] == missing["metrics_history"]["points"]
    assert all(pair["cpu_percent"] == value["cpu_percent"] for pair, value in zip(points, samples))
    assert current["overview"]["cpu_percent"] == samples[-1]["cpu_percent"]
    assert not missing["agent"]["metrics_live"] and missing["overview"]["cpu_percent"] is None
    fresh = dict(cpu_percent=psutil.cpu_percent(interval=.15))
    send("heartbeat", metrics=fresh)
    received = monotonic()
    cards = page.context.browser.new_page(storage_state=page.context.storage_state())
    assert cards.goto(f"{base}/admin/projects/{PROJECT}/agents?env_key={ENV}").ok
    card = cards.locator(".agent-card").filter(has=cards.locator('[data-select-row="sample-owner"]'))
    cpu_label = card.locator('[data-tone="cpu"]')
    expect(cpu_label).to_have_text(f"CPU {int(fresh['cpu_percent'] + .5)}%", timeout=9000)
    expect(card.locator('[data-tone="mem"]')).to_have_text("MEM --")
    cards.screenshot(path=str(out / "cards.png"), full_page=True)
    cards.route("**/api/ops-platform/agents?*", lambda r: r.fulfill(status=503, json={"ok": False}))
    screen("resumed", fresh["cpu_percent"], 2)
    blocked = []

    def offline(route):
        blocked.append(1)
        route.fulfill(status=503, json={"ok": False})

    pattern = "**/agent/detail?*"
    page.route(pattern, offline)
    screen("expired", None, 2)
    assert blocked and monotonic() - received < 20, (len(blocked), monotonic() - received)
    print("expired without response", round(monotonic() - received, 2), "seconds", flush=True)
    page.unroute(pattern, offline)
    expect(cpu_label).to_have_text("CPU --")
    expect(card.locator(".agent-state-pill")).to_have_text("刷新中断")
    expect(page.locator("#detailStatusPill")).to_have_text("刷新中断")
    expect(page.locator("#tab-overview .agent-detail-summary-status")).to_have_attribute("data-tone", "warn")
    expect(page.locator("#detailEditBtn")).to_be_disabled()
    cards.close()
    page.wait_for_timeout(max(0, 15200 - int((monotonic() - received) * 1000)))
    inventory(None)
    expect(page.locator("#detailStatusPill")).not_to_have_text("刷新中断", timeout=11000)
    expect(page.locator("#detailEditBtn")).to_be_enabled()
    expired = read()
    assert not expired["agent"]["metrics_live"] and len(expired["metrics_history"]["points"]) == 3
    print("Agent detail, scoped lists, automatic refresh and 15 s expiry PASS", flush=True)
