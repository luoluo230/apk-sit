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
    check_network_fields(page, base, scope, update, read, save, select)
    initial = read()["desc"]
    card = page.locator('[data-graph-node="game-01"]')
    def accent():
        return card.evaluate("el => el.style.getPropertyValue('--node-accent').trim().toLowerCase()")
    previous = accent()
    alternative = "#167f8a" if previous != "#167f8a" else "#765493"
    page.locator("#insNodeColorPicker").fill(alternative)
    assert accent() == alternative, accent()
    page.fill("#insNodeDesc", "未写入的描述")
    page.route(update, lambda route: route.fulfill(status=503, json={"ok": False, "message": "写入中断"}))
    page.click("#btnSaveNodeTools")
    expect(page.locator("#opsToast")).to_contain_text("写入中断")
    page.unroute(update)
    assert read()["desc"] == initial
    page.locator('[data-graph-node="auth-01"]').click()
    node.click()
    assert page.input_value("#insNodeDesc") == initial, page.input_value("#insNodeDesc")
    assert previous == accent(), (previous, accent())
    with page.expect_response(base + API + "topology/save") as whole:
        page.click("#toolSave")
    assert whole.value.ok and read()["ui"].get("color") != alternative
    print("Failed update did not mutate graph or server", flush=True)
    toggle = page.locator("#insNodePresetToggle")
    picker = page.locator("#insNodeColorPresets")
    for width in (1440, 390):
        page.set_viewport_size(dict(width=width, height=900))
        node.click()
        toggle.click()
        expect(picker).to_be_visible()
        assert picker.evaluate("el => el.getBoundingClientRect().right < innerWidth && el.scrollWidth <= el.clientWidth")
        page.screenshot(path=out / f"colors-{width}.png")
        page.keyboard.press("Escape")
        expect(picker).to_be_hidden()
        expect(toggle).to_be_focused()
        assert accent() == previous
    page.set_viewport_size(dict(width=1440, height=900))
    toggle.click()
    preset = picker.locator("button:not(.is-active)").first
    color = preset.get_attribute("data-color").lower()
    preset.click()
    expect(picker).to_be_hidden()
    assert accent() == color and read()["ui"].get("color") != color
    save("#btnSaveNodeTools")
    assert read()["ui"]["color"] == color
    page.reload()
    select("tools")
    expect(page.locator("#insNodeColorHex")).to_have_text(color)
    assert accent() == color and page.input_value("#insNodeColorPicker") == color
    page.locator("#insNodeColorPicker").fill(previous)
    save("#btnSaveNodeTools")
    assert read()["ui"]["color"] == previous
    print("Color cancel, preview, two widths, preset and custom persistence PASS", flush=True)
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
    check_binding(page, base, scope, select, read, out)


def check_binding(page, base, scope, select, read, out):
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

    empty = page.request.get(api + "agents", params=dict(project_id=scope["project_id"], env_key="testing"))
    assert not empty.json()["agents"]
    other = dict(agent, agent_id="inspector-test", device_id="inspector-test", env_key="testing", topology_id="test-qa")
    assert page.request.post(api + "agents/upsert", data=other).ok
    assert page.request.post(api + "agents/probe", data=other).json()["probe_status"] == "PASS"
    revision = page.request.get(api + "topology", params=scope).json()["topology"]["meta"]["updated_at"]
    node = dict(scope, node_id="game-01")
    for action in ("bind-agent", "bind-service"):
        attempt = page.request.post(api + "topology/node/" + action,
                                    data=dict(node, expected_revision=revision, agent_id=other["agent_id"], service_id="inspect-service"))
        assert attempt.status == 409, (action, attempt.status)
    good = page.request.post(api + "topology/node/bind-service",
                             data=dict(node, expected_revision=revision, agent_id=aid, service_id="inspect-service"))
    assert good.ok and good.json()["bindings"]["game-01"] == aid
    print("Cross-environment binding rejected for matching service IDs", flush=True)

    check_lifecycle(page, base, select, out, dict(node, agent_id=aid, service_id="inspect-service"))


def check_lifecycle(page, base, select, out, target):
    from services.ops.storage import _load_agent_jobs
    from services.ops.diagnostics import _save_change_freeze

    api = base + "/api/ops-platform/"
    start = api + "topology/node/start-remote"
    jobs = _load_agent_jobs()
    from services.ops.topology_registry import _save_scope_agent_binding
    _save_scope_agent_binding(target["topology_id"], target["node_id"], "inspector-test")
    try:
        scope = {k: target[k] for k in ("project_id", "env_key", "topology_id")}
        for path in ("agents", "topology/node/bindings"):
            view = page.request.get(api + path, params=scope).json()
            assert target["node_id"] not in view["bindings"] and target["node_id"] not in view["service_bindings"]
        catalogue = page.request.get(api + "action-targets", params=scope).json()
        assert not any(t["target_key"] == "topology:game-01" for t in catalogue["targets"])
        for path in ("topology/node/start-remote", "runtime/flow-control"):
            attempt = page.request.post(api + path, data=dict(target, op="start", agent_id="inspector-test"))
            assert attempt.status == 409 and attempt.json()["error"] == "agent_scope_mismatch"
    finally:
        _save_scope_agent_binding(target["topology_id"], target["node_id"], target["agent_id"])
    for change, status in [({"agent_id": "inspector-test"}, 409), ({"service_id": "old"}, 409), ({}, 412),
                           (dict(reason="本机检查", approver="林遥", ticket_id="not-approved"), 412)]:
        reply = page.request.post(start, data={**target, **change})
        assert reply.status == status, (reply.status, reply.text()[:120])
    _save_change_freeze(target["project_id"], True, "本机检查", "林遥")
    try:
        assert page.request.post(start, data=target).status == 423
    finally:
        _save_change_freeze(target["project_id"], False, "检查结束", "林遥")
    page.reload()
    select("tools")
    expect(page.locator("#insNodePrimaryAgentBasic")).to_have_value(target["agent_id"])
    for button, action in [("btnStartRemoteNode", "start"), ("btnRestartNode", "restart")]:
        with page.context.expect_page(timeout=6000) as opened:
            page.click("#" + button)
        tab = opened.value
        try:
            tab.set_default_timeout(7500)
            expect(tab.locator("#actTargetKey")).to_have_value("topology:game-01")
            assert tab.input_value("#actType") == action and tab.input_value("#actTarget") == target["service_id"]
            tab.fill("#actTicket", "TEST-INSPECTOR")
            tab.fill("#actReason", "本机检查")
            tab.fill("#actApprover", "林遥")
            with tab.expect_response(api + "actions/validate") as validation:
                tab.click("#btnValidate")
            assert validation.value.ok and validation.value.json()["require_approval"]
            assert validation.value.request.post_data_json["payload"]["launch_visible_console"] is True
            assert all(validation.value.request.post_data_json[k] == v for k, v in target.items())
            assert _load_agent_jobs() == jobs
            if action == "restart":
                check_disabled_node(page, api, scope, target, validation.value.request.post_data_json, select)
                with tab.expect_response(api + "actions/approval") as request:
                    tab.click("#btnCreateApproval")
                approval = request.value.json()["approval_id"]
                token = tab.locator('meta[name="csrf-token"]').first.get_attribute("content")
                decision = tab.request.post(base + "/admin/approval/" + approval + "/approve",
                                            data={}, headers={"X-CSRFToken": token})
                assert decision.ok
                tab.route("**/api/ops-platform/agent/jobs?*", lambda route: route.abort(), times=1)
                with tab.expect_response(api + "actions/execute") as executed:
                    tab.click("#btnExecute")
                    tab.get_by_role("button", name="确认执行", exact=True).click()
                assert executed.value.ok, executed.value.text()[:200]
                job_id = executed.value.json()["data"]["job_id"]
                expect(tab.locator("#execStatus")).to_have_text("已入队")
                expect(tab.locator("#execSummary")).to_contain_text(job_id)
                expect(tab.locator("#queueTableWrap")).to_contain_text("队列读取失败")
                expect(tab.locator("#btnExecute")).to_be_enabled()
                expect(tab.locator("#execMeta")).to_contain_text("已入队")
                assert "成功" not in tab.inner_text("#execMeta") and executed.value.json()["response_at"]
                tab.evaluate("window.scrollTo(0, 0)")
                tab.screenshot(path=out / "queued.png", full_page=True)
                tab.click('[data-ops-act-tab="related"]')
                expect(tab.locator("#execEvents")).to_be_visible()
                expect(tab.locator("#execEvents")).to_contain_text(job_id)
                tab.click('[data-ops-act-tab="queue"]')
                tab.click("#btnRefreshQueue")
                expect(tab.locator("#queueTableWrap")).to_contain_text(job_id)
                print("Receipt survives queue outage, event and refreshed job ID agree", flush=True)
                queued = _load_agent_jobs()
                assert len(queued) == len(jobs) + 1
                job = next(row for row in queued if row["job_id"] == job_id)
                assert job["action_type"] == "restart" and job["node_id"] == target["node_id"]
                assert job["payload"]["desired_service_id"] == target["service_id"]
                assert job["payload"]["desired_agent_id"] == target["agent_id"]
                jobs = queued
                print("Approved restart queued once with exact binding in disposable database", flush=True)
            tab.goto(tab.url.replace("inspect-service", "changed-service"))
            expect(tab.locator("#actTargetMeta")).to_contain_text("已失效")
            assert tab.is_disabled("#btnExecute")
        finally:
            tab.close()
    assert _load_agent_jobs() == jobs
    print("Selected Agent/service, start vs restart, stale link, freeze, no unapproved jobs PASS", flush=True)


def check_network_fields(page, base, scope, update, read, save, select):
    from urllib.parse import urlsplit
    host = urlsplit(base)
    main = page.locator('[data-inspector-tab="agentPanel"]')
    basic = page.locator('[data-inspector-tab="basicInfoPanel"]')
    original = read()["ui"]
    revision = page.request.get(update.removesuffix("/node/update"), params=scope).json()["topology"]["meta"]["updated_at"]
    for port in (-1, 0.5, True, 65536, "bad"):
        payload = dict(scope, node_id="game-01", expected_revision=revision, patch={"ui": {"remote": {"port": port}}})
        result = page.request.post(update, data=payload)
        assert result.status == 400 and result.json()["error"] == "invalid_port", result.status
    assert read()["ui"] == original
    main.click()
    page.fill("#insNodeRemotePort", "65536")
    page.click("#btnSaveNodeTools")
    expect(page.locator("#opsToast")).to_contain_text("65535")
    assert read()["ui"] == original
    for suffix, endpoint, port in (("", host.netloc, str(host.port)), ("Basic", "", "")):
        (basic if suffix else main).click()
        page.fill("#insNodeRemotePort" + suffix, port)
        page.fill("#insNodeEndpoints" + suffix, endpoint)
        for other in ("", "Basic"):
            expect(page.locator("#insNodeRemotePort" + other)).to_have_value(port)
            expect(page.locator("#insNodeEndpoints" + other)).to_have_value(endpoint)
            assert page.is_disabled("#btnCopyEndpoint" + other) == (not endpoint)
        save("#btnSaveNodeTools")
        actual = read()["ui"]
        assert actual["remote"]["port"] == int(port or 0), actual
        assert actual["network"]["endpoints"] == ([endpoint] if endpoint else []), actual
        page.reload()
        select("tools")
        basic.click()
        expect(page.locator("#insNodeRemotePortBasic")).to_have_value(port)
        expect(page.locator("#insNodeEndpointsBasic")).to_have_value(endpoint)
        assert page.is_disabled("#btnCopyEndpointBasic") == (not endpoint)
    print("Port validation, two-way network editing, save, reload and clear PASS", flush=True)

def check_disabled_node(page, api, scope, target, request, select):
    from services.ops.storage import _load_agent_jobs
    jobs = _load_agent_jobs()

    def toggle(label):
        select("nodes")
        expect(page.locator("#btnDisableNode")).to_have_text(label)
        with page.expect_response(api + "topology/node/disable") as saved:
            page.click("#btnDisableNode")
        assert saved.value.ok
        expect(page.locator("#btnDisableNode")).to_have_text("恢复节点" if label == "禁用节点" else "禁用节点")
        select("tools")

    toggle("禁用节点")
    for path, body in [
        ("topology/node/start-remote", target),
        ("actions/validate", request), ("actions/approval", request),
        ("actions/execute", request), ("runtime/flow-control", dict(scope, op="start")),
    ]:
        result = page.request.post(api + path, data=body)
        print("Disabled", path, result.status, result.json().get("error"), flush=True)
        assert result.status == 409 and result.json()["error"] == "node_disabled"
    stop = page.request.post(api + "actions/validate", data=dict(request, action_type="stop"))
    assert stop.ok, stop.text()[:140]
    for key in ("btnStartRemoteNode", "btnRestartNode"):
        expect(page.locator("#" + key)).to_be_disabled()
    expect(page.locator("#btnProbeNode")).to_be_enabled()
    toggle("恢复节点")
    for key in ("btnStartRemoteNode", "btnRestartNode"):
        expect(page.locator("#" + key)).to_be_enabled()
    assert _load_agent_jobs() == jobs
    print("Disabled node blocked start and restart, stop preflight available, no jobs, restored PASS", flush=True)
