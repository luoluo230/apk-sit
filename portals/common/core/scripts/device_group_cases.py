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
    assert page.goto(path + "dev-b").ok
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
    assert outside.goto(path + "dev-b").status == 403
    assert reader.goto(path + "dev-b").ok
    read = reader.locator('[data-aid="row-b"][data-k="port"]')
    expect(read).to_have_value("41703")
    assert read.evaluate("el => el.readOnly") and not reader.locator("[data-save]").count()
    assert reader.request.post(api + "upsert", data=writes[0]).status == 403
    assert editor.goto(path + "dev-b").ok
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
    check_new_agent(page, editor, base, api, scope, current)


def check_new_agent(page, editor, base, api, scope, current):
    from concurrent.futures import ThreadPoolExecutor
    import requests

    url = base + "/admin/projects/canvasqa/agents?env_key=development"
    assert page.goto(url).ok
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
    page.reload()
    page.locator(".agent-card").filter(has_text="dev-other").locator("[data-edit-row]").click()
    assert page.input_value("#editPort") == "41365"
    page.fill("#editPort", "41367")
    with page.expect_response(api + "upsert") as updated:
        save.click()
    assert updated.value.ok
    row = current("row-fresh")
    assert row["port"] == 41367 and row["remote_game_server_port"] == 51021
    page.goto(base + "/admin/projects/canvasqa/agent-detail?env_key=development&agent_id=row-fresh")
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
