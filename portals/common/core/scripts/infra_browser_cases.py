"""Exercise build and runtime rows using the disposable registry only."""
import os
from urllib.parse import urlsplit

from playwright.sync_api import expect


def check_infra(page, base, out):
    from services.infra import infra_node_registry as nodes

    os.environ["BUILD_NODES_JSON_MIRROR"] = "0"
    nodes.register_or_heartbeat({"node_id": "test-android", "agent_name": "隔离构建机",
                                 "role": "build-android", "os": "windows"})
    nodes.upsert_runtime_node("qa", {"ServerId": "test-gw", "Role": "gateway", "Host": "127.0.0.1",
                                     "DisplayName": "隔离网关", "Port": 41873, "status": "running"})
    api = base + "/api/admin/infra-nodes"
    summary = api + "/summary"
    held, calls, errors = [], [], []
    page.on("request", lambda r: calls.append(r.url) if r.url.startswith(api) else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(12000)
    page.route(summary, held.append, times=1)
    with page.expect_request(summary):
        page.goto(base + "/admin/build-nodes", wait_until="domcontentloaded")
    assert urlsplit(page.url).path == "/admin/infra-nodes"
    body = page.locator("#bnNodeRows")
    tabs = page.locator("#bnTabs")
    for plane in ("runtime", "all", "build", "runtime"):
        tabs.locator(f'[data-plane="{plane}"]').press("Enter")
    assert len(held) == 1 and calls == [summary]
    held[0].continue_()
    expect(body).to_contain_text("隔离网关")
    assert "隔离构建机" not in body.inner_text()
    tabs.locator("[data-plane=all]").click()
    expect(body.locator("tr")).to_have_count(2)
    runtime = body.locator("tr").filter(has_text="隔离网关")
    assert "41873" in runtime.inner_text() and "running" in runtime.inner_text()
    assert not runtime.locator("[data-del]").count()
    assert calls == [summary], calls
    for width in (1440, 1280, 1920, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert page.locator("#bnTableHead th").evaluate_all(
            "cells => cells.every(cell => getComputedStyle(cell).whiteSpace === 'nowrap')")
        if width in (1440, 375):
            page.screenshot(path=out / f"infra-{width}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.route(summary, lambda route: route.abort(), times=1)
    page.locator("#bnRefresh").evaluate("b => { b.click(); b.click() }")
    expect(body).to_contain_text("暂不可用")
    assert not page.locator("#bnRoleCards .bn-role-card").count() and calls == [summary, summary]
    page.click("#bnRefresh")
    expect(body).to_contain_text("隔离网关")
    print("Infra held first load, fast switching, runtime rows, six widths, retry PASS", flush=True)

    tabs.locator("[data-plane=build]").click()
    remove = body.locator("[data-del]")
    dialog = page.locator("dialog.p7-confirm")
    remove.click()
    expect(dialog).to_contain_text("test-android")
    dialog.get_by_text("取消", exact=True).click()
    assert nodes.get_node("test-android")
    route = api + "/test-android"
    page.route(route, lambda r: r.abort(), times=1)
    remove.click()
    with page.expect_response(summary):
        dialog.get_by_role("button", name="移除", exact=True).click()
    expect(body).to_contain_text("隔离构建机")
    assert nodes.get_node("test-android")
    page.locator(".p7-notice[role=alert]").get_by_text("关闭").click()
    remove.click()
    with page.expect_response(route) as deleted:
        dialog.get_by_role("button", name="移除", exact=True).click()
    assert deleted.value.ok
    expect(body).to_contain_text("暂无注册节点")
    assert not nodes.get_node("test-android") and nodes.get_node("test-gw")
    assert not errors, errors
    print("Infra cancel, failed removal, retry, real readback, runtime retained PASS", flush=True)
