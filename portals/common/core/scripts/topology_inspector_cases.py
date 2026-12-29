"""Read back edits through the scoped API and a freshly loaded canvas."""
from playwright.sync_api import expect


def check_inspector(page, base, out):
    from topology_browser_gate import API, ENV, PROJECT, SCOPE, capture_workspace
    scope = dict(SCOPE, topology_id="default-qa")
    canvas = f"{base}/admin/projects/{PROJECT}/topologies/canvas?env_key={ENV}&topology_id=default-qa"
    node = page.locator('[data-graph-node="game-01"]')
    update = base + API + "topology/node/update"

    def read():
        data = page.request.get(base + API + "topology", params=scope).json()
        return next(n for n in data["topology"]["nodes"] if n["id"] == "game-01")

    def select(tab):
        page.locator(f'[data-topology-left-tab="{tab}"]').click()
        node.click()

    def save(button):
        with page.expect_response(update) as result:
            page.locator(button).click()
        assert result.value.ok, result.value.status
        expect(page.locator("#opsToast")).to_have_text("节点属性已保存")

    binding_calls = []
    page.on("request", lambda r: binding_calls.append(r.url) if "/topology/node/bind-" in r.url else None)
    page.goto(canvas)
    select("tools")
    capture_workspace(page, out, "tools")
    initial = read()["desc"]
    page.fill("#insNodeDesc", "未写入的描述")
    page.route(update, lambda route: route.fulfill(status=503, json={"ok": False, "message": "写入中断"}))
    page.click("#btnSaveNodeTools")
    expect(page.locator("#opsToast")).to_contain_text("写入中断")
    page.unroute(update)
    assert read()["desc"] == initial
    page.locator('[data-graph-node="auth-01"]').click()
    node.click()
    assert page.input_value("#insNodeDesc") == initial, page.input_value("#insNodeDesc")
    print("Failed update did not mutate graph or server", flush=True)
    for desc, group, notes in [("隔离描述", "灰度组", "待核对"), ("", "", "")]:
        select("tools")
        page.fill("#insNodeDesc", desc)
        save("#btnSaveNodeTools")
        assert read()["desc"] == desc
        select("nodes")
        page.fill("#insNodeOwner", group)
        page.fill("#insNodeNotes", notes)
        save("#btnSaveNode")
        current = read()
        assert [current.get(k) for k in ("desc", "group", "notes")] == [desc, group, notes]
        page.reload()
        select("nodes")
        for key, expected in [("Desc", desc), ("Owner", group), ("Notes", notes)]:
            expect(page.locator("#insNode" + key)).to_have_value(expected)
        print("Persisted and reloaded", desc, group, notes, flush=True)

    assert not binding_calls, binding_calls
    check_binding(page, base, scope, select, read)


def check_binding(page, base, scope, select, read):
    from urllib.parse import urlsplit

    api = base + "/api/ops-platform/"
    aid = "inspector-local"
    agent = dict(scope, agent_id=aid, device_id=aid, host_name="127.0.0.1", port=urlsplit(base).port,
                 create_if_missing=True, services=[dict(service_id="inspect-service", node_id="game-01")])
    assert page.request.post(api + "agents/upsert", data=agent).ok
    page.reload()
    select("tools")
    primary = page.locator("#insNodePrimaryAgentBasic")
    primary.select_option(aid)
    page.fill("#insNodeDesc", "绑定探活")
    with page.expect_response(api + "topology/node/bind-agent") as failed:
        page.click("#btnSaveNodeTools")
    assert failed.value.status == 412, failed.value.status
    expect(page.locator("#opsToast")).to_contain_text("节点属性已保存，绑定失败")
    assert read()["desc"] == "绑定探活"
    assert page.request.post(api + "agents/probe", data=agent).json()["probe_status"] == "PASS"
    for value in (aid, ""):
        if not value:
            primary.select_option("")
        with page.expect_response(api + "topology/node/bind-agent") as saved:
            page.click("#btnSaveNodeTools")
        assert saved.value.ok and saved.value.json()["bindings"].get("game-01", "") == value
        expect(page.locator("#opsToast")).to_have_text("节点与绑定信息已保存")
        page.reload()
        select("tools")
        expect(primary).to_have_value(value)
    print("Agent probe failure, retry and unbind PASS", flush=True)
