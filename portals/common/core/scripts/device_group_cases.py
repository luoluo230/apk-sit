"""Use two scoped devices and reordered HTTP responses on a disposable site."""
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import expect


def check_device_groups(page, tabs, base, out):
    scope = dict(project_id="canvasqa", env_key="development")
    path = base + "/admin/projects/canvasqa/agent-device-local?env_key=development&device_id="
    api = base + "/api/ops-platform/agents/"
    url = api + "devices?" + urlencode(scope)

    def write(aid, device):
        result = page.request.post(api + "upsert", data=dict(scope, agent_id=aid, device_id=device,
                                  create_if_missing=True, host_name="127.0.0.1", port=urlsplit(base).port))
        assert result.ok, result.text()[:200]

    def current(aid):
        result = page.request.get(url)
        assert result.ok
        return next(a for d in result.json()["devices"] for a in d["agents"] if a["agent_id"] == aid)

    for aid, device in (("row-a", "dev-a"), ("row-b", "dev-b"), ("row-c", "dev-b")):
        write(aid, device)
    assert page.goto(path + "dev-b", wait_until="domcontentloaded", timeout=20000).ok
    group = page.locator("#deviceAgentList")
    target = page.locator("#deviceIdInput")
    refresh = page.locator("#btnRefreshDevice")
    field = page.locator('[data-aid="row-b"][data-k="display_name"]')
    save = page.locator('[data-save="row-b"]')
    field.wait_for()
    delayed = []
    page.route(api + "devices?*", lambda route: delayed.append(route), times=1)
    target.fill("dev-a")
    with page.expect_request(api + "devices?*"):
        refresh.click()
    target.fill("dev-b")
    with page.expect_response(api + "devices?*"):
        refresh.click()
    field.wait_for()
    with page.expect_response(api + "devices?*"):
        delayed[0].fulfill(response=page.request.get(url))
    page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    print("After delayed A", page.inner_text("#deviceMeta"), flush=True)
    assert field.is_visible() and "row-a" not in group.inner_text()
    print("Late A cannot replace B PASS", flush=True)

    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width in (1440, 375):
            page.screenshot(path=out / f"device-{width}.png", full_page=True)
    page.set_viewport_size(dict(width=1440, height=900))
    target.fill("")
    refresh.click()
    assert not save.count() and "device_id=" not in page.url
    target.fill("dev-b")
    page.route(api + "devices?*", lambda route: route.abort(), times=1)
    target.press("Enter")
    expect(group).to_contain_text("加载失败")
    assert not save.count()
    refresh.click()
    field.wait_for()
    other = page.locator('[data-aid="row-c"][data-k="desc"]')
    other.fill("另一条草稿")
    port = page.locator('[data-aid="row-b"][data-k="port"]')
    port.fill("65536")
    save.click()
    expect(group).to_contain_text("整数端口")
    port.fill("41703")
    field.fill('名称 "甲" & 乙')
    page.route(api + "upsert", lambda route: route.abort(), times=1)
    save.click()
    expect(group).to_contain_text("保存未确认")
    writes = []
    page.on("request", lambda req: writes.append(req.post_data_json) if req.url == api + "upsert" else None)
    with page.expect_response(api + "upsert") as saved:
        save.evaluate("button => {button.click();button.click()}")
    assert saved.value.ok, saved.value.text()[:200]
    expect(group).to_contain_text("保存成功")
    assert len(writes) == 1 and "device_id" not in writes[0]
    assert other.input_value() == "另一条草稿"
    row = current("row-b")
    assert row["device_id"] == "dev-b" and row["port"] == 41703 and row["display_name"] == field.input_value()
    assert current("row-c")["desc"] != other.input_value()
    print("Switch, clear, retry, validation, single POST and neighboring draft PASS", flush=True)

    editor, reader, outside = (tabs[k] for k in ("editor", "reader", "outside"))
    assert outside.goto(path + "dev-b", wait_until="domcontentloaded", timeout=20000).status == 403
    assert reader.goto(path + "dev-b", wait_until="domcontentloaded", timeout=20000).ok
    read = reader.locator('[data-aid="row-b"][data-k="port"]')
    expect(read).to_have_value("41703")
    assert read.evaluate("el => el.readOnly") and not reader.locator("[data-save]").count()
    assert reader.request.post(api + "upsert", data=writes[0]).status == 403
    assert editor.goto(path + "dev-b", wait_until="domcontentloaded", timeout=20000).ok
    editor.fill('[data-aid="row-b"][data-k="desc"]', "另一会话修改")
    with editor.expect_response(api + "upsert") as modified:
        editor.click('[data-save="row-b"]')
    assert modified.value.ok, modified.value.text()[:140]
    field.fill("已过期字段")
    with page.expect_response(api + "upsert") as conflict:
        save.click()
    assert conflict.value.status == 409 and current("row-b")["desc"] == "另一会话修改"
    assert save.is_disabled()
    from services.ops import storage
    snapshot = storage._load_agent_registry_v2()["row-c"]
    write("row-c", "dev-a")
    assert not storage.update_device_agent(snapshot, dict(display_name="旧记录", port=41703, desc="旧归属"))
    assert current("row-c")["device_id"] == "dev-a"
    with page.expect_response(api + "upsert") as conflict:
        page.click('[data-save="row-c"]')
    assert conflict.value.status == 409 and current("row-c")["device_id"] == "dev-a"
    expect(group).to_contain_text("请刷新并重新选择")
    refresh.click()
    expect(group).to_contain_text("row-b")
    assert not other.count()
    print("Reader/outside denied, editor saved, stale data and moved device both 409 PASS", flush=True)
    check_read_only_control(reader, base)
    check_new_agent(page, editor, base, api, scope, current)
    check_pending_count(page, base, scope)


def check_new_agent(page, editor, base, api, scope, current):
    from concurrent.futures import ThreadPoolExecutor
    import requests

    url = base + "/admin/projects/canvasqa/agents?env_key=development"
    assert page.goto(url, wait_until="domcontentloaded", timeout=20000).ok
    page.click("#btnCreateAgent")
    page.fill("#editAgentId", "row-b")
    page.fill("#editDisplayName", "不应覆盖")
    page.fill("#editDeviceId", "dev-other")
    page.fill("#editPort", "41365")
    save = page.locator("#btnSaveAgentEdit")
    with page.expect_response(api + "upsert") as result:
        save.click()
    found = current("row-b")
    print("Duplicate creation", result.value.status, found["device_id"], flush=True)
    assert result.value.status == 409 and found["device_id"] == "dev-b"
    assert found["desc"] == "另一会话修改"
    assert save.is_visible() and page.input_value("#editDisplayName") == "不应覆盖"
    page.fill("#editAgentId", "row-fresh")
    posts = []
    page.on("request", lambda req: posts.append(req.post_data_json) if req.url == api + "upsert" else None)
    with page.expect_response(api + "upsert") as created:
        save.evaluate("el => {el.click();el.click()}")
    assert created.value.ok and current("row-fresh")["device_id"] == "dev-other"
    assert len(posts) == 1
    sessions = [{x["name"]: x["value"] for x in tab.context.cookies(base)} for tab in (page, editor)]

    def attempt(index):
        body = dict(scope, agent_id="row-race", create_only=True, device_id=f"racer-{index}", port=41366)
        return requests.post(api + "upsert", json=body, cookies=sessions[index], timeout=10).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(attempt, (0, 1)))
    assert sorted(statuses) == [200, 409], statuses
    assert current("row-race")["device_id"] == "racer-" + str(statuses.index(200))
    print("Duplicate rejected, single retry and concurrent creation PASS", statuses, flush=True)

    assert page.request.post(api + "upsert", data=dict(scope, agent_id="row-fresh",
                                                       remote_game_server_port=51021)).ok
    page.reload(wait_until="domcontentloaded", timeout=20000)
    page.locator(".agent-card").filter(has_text="dev-other").locator("[data-edit-row]").click()
    assert page.input_value("#editPort") == "41365"
    page.fill("#editPort", "41367")
    with page.expect_response(api + "upsert") as updated:
        save.click()
    assert updated.value.ok
    row = current("row-fresh")
    assert row["port"] == 41367 and row["remote_game_server_port"] == 51021
    page.goto(base + "/admin/projects/canvasqa/agent-detail?env_key=development&agent_id=row-fresh", wait_until="domcontentloaded", timeout=20000)
    page.locator("#detailMetaLine").get_by_text("开发环境", exact=False).wait_for()
    page.click("#detailEditBtn")
    assert page.input_value("#detailEditPort") == "41367"
    page.fill("#detailEditPort", "65536")
    posts.clear()
    page.click("#detailSaveEdit")
    assert not posts and not page.locator("#detailEditPort").evaluate("el => el.validity.valid")
    page.fill("#detailEditPort", "41368")
    with page.expect_response(api + "upsert") as updated:
        page.locator("#detailSaveEdit").evaluate("el => {el.click();el.click()}")
    assert updated.value.ok and len(posts) == 1
    row = current("row-fresh")
    assert row["port"] == 41368 and row["remote_game_server_port"] == 51021
    print("Control and detail save Agent ports only, game port 51021 retained PASS", flush=True)

    check_control_binding(page, base, current, sessions)


def check_control_binding(page, base, current, sessions):
    from concurrent.futures import ThreadPoolExecutor
    import requests
    path = base + "/admin/projects/canvasqa/agents?env_key=development"
    page.goto(path, wait_until="domcontentloaded", timeout=20000)
    cards = page.locator(".agent-card")
    target = cards.filter(has_text="dev-other")
    target.locator("[data-select-row]").click()
    page.click("#btnBatchBind")
    page.wait_for_url("**/agent-detail?**", wait_until="domcontentloaded", timeout=20000)
    print("Binding destination", urlsplit(page.url).path, flush=True)
    assert urlsplit(page.url).path.endswith("/agent-detail")
    page.locator("#serviceFormServiceId").wait_for()
    page.fill("#serviceFormServiceId", "service-jump")
    page.fill("#serviceFormDisplayName", "目标服务")
    page.fill("#serviceFormPort", "41117")
    with page.expect_response("**/api/ops-platform/services/upsert") as result:
        page.click("#serviceSaveEdit")
    assert result.value.ok, result.value.text()[:170]
    body = result.value.request.post_data_json
    assert body["agent_id"] == "row-fresh"
    write_url = result.value.url
    for change, expected in ((dict(display_name="不应覆盖"), 409),
                             (dict(mode="edit", service_id="missing"), 409),
                             (dict(mode="edit", expected_device_id="dev-a"), 409),
                             (dict(mode="edit", service_port=-1), 400),
                             (dict(mode="edit", remote_game_server_port=65536), 400)):
        error = page.request.post(write_url, data=dict(body, **change))
        assert error.status == expected, (error.status, change)
    print("Duplicate, missing, wrong device and invalid service ports rejected PASS", flush=True)

    def create(index):
        data = dict(body, service_id="race-service", display_name=f"worker-{index}")
        return requests.post(write_url, json=data, cookies=sessions[index], timeout=10).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(create, (0, 1)))
    assert sorted(statuses) == [200, 409], statuses
    winners = [s["display_name"] for s in current("row-fresh")["services"] if s["service_id"] == "race-service"]
    assert winners == ["worker-" + str(statuses.index(200))], winners
    print("Concurrent service creation", statuses, "exact winner readback PASS", flush=True)
    page.reload(wait_until="domcontentloaded", timeout=20000)
    page.locator("#tab-services").get_by_text("目标服务", exact=False).first.wait_for()
    assert page.is_hidden("#serviceFormServiceId")
    assert any(s["service_id"] == "service-jump" for s in current("row-fresh")["services"])
    assert not any(s.get("service_id") == "service-jump" for s in current("row-b")["services"])
    page.goto(path, wait_until="domcontentloaded", timeout=20000)
    target.locator("[data-select-row]").click()
    cards.filter(has_text="dev-b").locator("[data-select-row]").click()
    assert page.is_disabled("#btnBatchBind")
    page.fill("#filterQuery", "dev-other")
    page.click("#btnApplyFilter")
    expect(page.locator("#selectedCountLabel")).to_have_text("1 项")
    page.fill("#filterQuery", "没有这台设备")
    page.click("#btnApplyFilter")
    expect(page.locator("#selectedCountLabel")).to_have_text("0 项")
    assert page.is_disabled("#btnBatchRestart") and page.is_disabled("#btnBatchBind")
    print("Single target binding, reload, filter and empty selection PASS", flush=True)


def check_read_only_control(page, base):
    path = base + "/admin/projects/canvasqa/"
    page.goto(path + "agents?env_key=development", wait_until="domcontentloaded", timeout=20000)
    page.locator(".agent-card").first.wait_for()
    for selector in ("#btnCreateAgent", "#btnProbeAllAgent", "#btnProbeRepairAllAgent",
                     "#btnBatchProbe", "#btnBatchRestart", "#btnBatchBind", "#btnCleanupExpired",
                     "#selectPage", "[data-select-row]", "[data-edit-row]", "[data-probe-row]",
                     '[data-menu-action="restart"]'):
        assert page.locator(selector).first.is_disabled(), selector
    assert page.locator('[data-menu-action="logs"]').first.is_enabled()
    page.click("#btnListView")
    assert page.locator("#agentList [data-edit-row]").first.is_disabled()
    page.fill("#filterQuery", "没有这台设备")
    page.click("#btnApplyFilter")
    assert page.locator("#agentList [data-agent-empty-create]").is_disabled()
    page.goto(path + "agent-detail?env_key=development&agent_id=row-b&preview=dev-b&action=bind-service&tab=services", wait_until="domcontentloaded", timeout=20000)
    page.get_by_text("绑定目标已变更或不可编辑", exact=False).first.wait_for()
    assert page.is_hidden("#serviceFormServiceId")
    print("Reader cards, list, empty state, actions and direct binding denied PASS", flush=True)


def check_pending_count(page, base, scope):
    from services.ops import storage

    path = base + "/admin/projects/canvasqa/agents?env_key=development"
    orders = [dict(job_id=f"queue-{n}", payload=scope, status="PENDING") for n in range(207)]
    others = [dict(job_id="other-env", payload=dict(scope, env_key="testing"), status="PENDING"),
              dict(job_id="other-project", payload=dict(scope, project_id="anotherqa"), status="PENDING"),
              dict(job_id="running", payload=scope, status="RUNNING")]
    storage._save_agent_jobs(orders + others)
    paths = []
    page.on("request", lambda req: paths.append(urlsplit(req.url).path))
    page.goto(path, wait_until="domcontentloaded", timeout=20000)
    meta = page.locator("#agentPanelMeta")
    expect(meta).to_contain_text("待执行")
    print("Scoped 207 pending jobs", meta.inner_text(), flush=True)
    assert "待执行 207" in meta.inner_text()
    assert "/api/ops-platform/agent/jobs" not in paths

    def refresh():
        page.click("#btnBatchMore")
        with page.expect_response("**/api/ops-platform/agents?*"):
            page.click("#btnRefreshNow")

    def offline(route):
        route.fulfill(status=503, json={"ok": False, "message": "读取中断"})

    page.route("**/api/ops-platform/agents?*", offline)
    refresh()
    expect(meta).to_contain_text("不可用")
    assert "列表已刷新" not in page.inner_text("body")
    page.unroute("**/api/ops-platform/agents?*", offline)
    delayed = []
    pattern = "**/api/ops-platform/agents?*"
    page.route(pattern, lambda route: delayed.append(route), times=1)
    page.click("#btnBatchMore")
    with page.expect_request(pattern):
        page.click("#btnRefreshNow")
    old = page.request.get(delayed[0].request.url)
    assert old.json()["pending_count"] == 207
    storage._save_agent_jobs([dict(order, status="DONE") for order in orders] + others)
    refresh()
    expect(meta).to_contain_text("待执行 0")
    with page.expect_response(pattern):
        delayed[0].fulfill(response=old)
    page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    assert "待执行 0" in meta.inner_text()
    print("Late 207 response cannot replace fresh zero PASS", flush=True)
    assert "/api/ops-platform/agent/jobs" not in paths
    print("Queue scoped total, offline unavailable, genuine zero and no job detail requests PASS", flush=True)
