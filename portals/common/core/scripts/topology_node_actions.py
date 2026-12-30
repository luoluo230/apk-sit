"""Node actions in a disposable scoped diagram."""
from playwright.sync_api import expect


def check_node_actions(page, base, out):
    from topology_browser_gate import API, PROJECT, ENV, SCOPE
    scope = dict(SCOPE, topology_id="default-qa")
    page.goto(base + f"/admin/projects/{PROJECT}/topologies/canvas?env_key={ENV}&topology_id=default-qa")
    card = page.locator('[data-graph-node="game-01"]')
    card.click()
    tab = lambda name: page.locator(f'[data-topology-left-tab="{name}"]').click()
    def mode(value):
        tab("mode")
        with page.expect_response("**/topology/workbench-mode") as saved:
            page.locator(f'[data-mode-value="{value}"]').click()
        assert saved.value.ok
        tab("nodes")
        card.click()

    def graph():
        return page.request.get(base + API + "topologies/detail", params=scope).json()["topology"]["nodes"]

    def change(action, **kwargs):
        return page.request.post(base + API + "topology/node/" + action, data=dict(scope, node_id="game-01", **kwargs))

    controls = "#btnAddNodeTag,.topology-tag-remove,#btnCopyNode,#btnDisableNode,#btnDeleteNodeNodes,#btnSaveNode"
    def snapshot():
        data = page.request.get(base + API + "topologies/detail", params=scope).json()["topology"]
        links = page.request.get(base + API + "topology/node/bindings", params=scope).json()
        return data, links["bindings"], links["service_bindings"]

    stale = snapshot()[0]
    stale["nodes"][0]["name"] = "过期窗口"
    stale["meta"]["workbench_mode"] = "edit"
    node = {"node_id": "game-01"}
    edge = {"from": "game-01", "to": "auth-01"}
    preset = {"preset_id": "gateway_http"}
    writes = {
        "node/clone": node, "node/disable": node,
        "node/update": dict(node, patch={"name": "错误修改"}),
        "save": {"topology": stale}, "node/delete": node,
        "node/bind-agent": node, "node/bind-service": dict(node, service_id="svc-01"), "auto-bind-agents": {},
        "edge/upsert": edge, "edge/delete": {"edge_id": "old-edge"},
        "structured/delete-node": node, "structured/delete-edge": {"edge_id": "old-edge"},
        "structured/add-existing-target": edge, "structured/add-new-target": dict(edge, **preset),
        "apply-blueprint": {"blueprint_id": "old-blueprint"},
    }
    paths = {"topology/" + key: data for key, data in writes.items()}
    paths["node/add-from-preset"] = preset
    for value in ("test", "run"):
        mode(value)
        before = snapshot()
        enabled = page.locator(controls).evaluate_all("els=>els.filter(e=>!e.disabled).map(e=>e.id||e.className)")
        assert not enabled, enabled
        for path, data in paths.items():
            response = page.request.post(base + API + path, data=dict(scope, **data))
            assert response.status == 409 and response.json()["error"] == "not_edit_mode", (
                value, path, response.status, response.text()[:150])
        assert snapshot() == before
        print(value, len(paths), "stale writes rejected, graph and bindings unchanged PASS", flush=True)
    mode("edit")
    other = page.context.browser.new_page(storage_state=page.context.storage_state(), viewport={"width": 1440, "height": 900})
    other.set_default_timeout(6500)
    other.goto(page.url)
    other.locator('[data-topology-left-tab="nodes"]').click()
    other.locator('[data-graph-node="game-01"]').click()
    other.fill("#insNodeName", "另一个窗口的草稿")
    mode("test")
    tab("mode")
    with page.expect_response("**/workbench-mode") as locked:
        page.click(".mode-lock-switch")
    assert locked.value.ok
    before = snapshot()
    with other.expect_response("**/node/update*") as rejected:
        other.click("#btnSaveNode")
    assert rejected.value.status == 409 and snapshot() == before
    expect(other.locator("#opsToast")).to_contain_text("编辑模式")
    expect(other.locator("#insNodeName")).to_have_value("另一个窗口的草稿")
    other.locator('[data-topology-left-tab="mode"]').click()
    with other.expect_response("**/workbench-mode") as stale_mode:
        other.locator('[data-mode-value="run"]').click()
    print("Stale tab mode change", stale_mode.value.status, "graph changed", snapshot() != before, flush=True)
    assert stale_mode.value.status == 409 and snapshot() == before
    expect(other.locator("#modeLockSwitch")).to_be_checked()
    expect(other.locator('[data-mode-value="edit"]')).to_be_disabled()
    other.close()
    with page.expect_response("**/workbench-mode") as unlocked:
        page.click(".mode-lock-switch")
    assert unlocked.value.ok
    mode("edit")
    print("Two tabs: rejected save kept draft, stale switch preserved lock and explicit unlock PASS", flush=True)
    assert page.locator(controls).evaluate_all("els=>els.length>=5 && els.every(e=>!e.disabled)")
    long_tag = "测试标签" * 24
    page.once("dialog", lambda dialog: dialog.accept(long_tag))
    page.click("#btnAddNodeTag")
    chip = page.locator(".topology-tag-chip").filter(has_text=long_tag)
    expect(chip).to_be_visible()
    assert page.locator("#inspectorBody").evaluate("e=>e.scrollWidth<=e.clientWidth")
    chip.get_by_role("button").click()
    expect(chip).to_have_count(0)
    print("Long tag wrapped and removed in edit mode PASS", flush=True)

    before = graph()
    assert change("disable", disabled="false").status == 400
    for action in ("clone", "disable"):
        result = page.request.post(base + API + "topology/node/" + action,
                                   data=dict(scope, topology_id="expired", node_id="game-01"))
        assert result.status == 409 and "重新选择" in result.json()["message"], result.text()
    assert graph() == before
    calls = []
    page.on("request", lambda r: calls.append(r.url) if r.url.endswith("/node/clone") else None)
    with page.expect_response("**/node/clone") as copied:
        page.locator("#btnCopyNode").evaluate("e=>{e.click();e.click()}")
    assert copied.value.ok
    new_id = copied.value.json()["node_id"]
    expect(page.locator("#insNodeId")).to_have_value(new_id)
    copy = page.locator(f'[data-graph-node="{new_id}"]')
    expect(copy).to_be_visible()
    nodes = graph()
    assert len(nodes) == len(before) + 1 and len(calls) == 1
    clone = next(n for n in nodes if n["id"] == new_id)
    assert clone["server_id"] == new_id and not clone["ui"]["network"]["endpoints"]
    assert not clone["ui"]["remote"]["port"] and not clone["daemon_port"]
    assert copy.evaluate("""el=>{
      const a=el.getBoundingClientRect();
      return [...document.querySelectorAll("#nodeLayer [data-graph-node]")].every(other=>{
        const b=other.getBoundingClientRect();
        return other===el||a.right<=b.left||a.left>=b.right||a.top>=b.bottom||a.bottom<=b.top;
      });
    }""")
    page.fill("#insNodeName", "独立副本")
    with page.expect_response("**/node/update*") as saved:
        page.click("#btnSaveNode")
    assert saved.value.ok
    expect(page.locator("#btnDisableNode")).to_be_enabled()
    old_graph = snapshot()[0]
    old_node = next(n for n in old_graph["nodes"] if n["id"] == new_id)
    for disabled in (True, False):
        with page.expect_response("**/node/disable") as updated:
            page.click("#btnDisableNode")
        assert updated.value.ok
        expect(page.locator("#btnDisableNode")).to_have_text("恢复节点" if disabled else "禁用节点")
        page.reload()
        tab("nodes")
        copy.click()
        expect(page.locator("#insNodeName")).to_have_value("独立副本")
        expect(page.locator("#btnDisableNode")).to_have_text("恢复节点" if disabled else "禁用节点")
        assert next(n for n in graph() if n["id"] == new_id)["ui"]["disabled"] is disabled
        if disabled:
            before_attempt = snapshot()
            replies = [
                page.request.post(base + API + "topology/node/update",
                                  data=dict(scope, node_id=new_id, patch=old_node,
                                            expected_revision=before_attempt[0]["meta"]["updated_at"])),
                page.request.post(base + API + "topology/save", data=dict(scope, topology=old_graph)),
            ]
            print("Disabled stale node and graph", [r.status for r in replies], flush=True)
            assert all(r.status == 409 and r.json()["error"] == "node_state_changed" for r in replies)
            assert snapshot() == before_attempt
            mode("run")
            tab("mode")
            flows = []
            page.on("request", lambda r: flows.append(r.url) if r.url.endswith("/runtime/flow-control") else None)
            page.click("#btnRunStartAll")
            expect(page.locator("#opsToast")).to_contain_text(new_id)
            expect(page.locator("#btnRunStopAll")).to_be_enabled()
            assert not flows
            mode("edit")
            copy.click()
    assert next(n for n in graph() if n["id"] == "game-01") == next(n for n in before if n["id"] == "game-01")
    page.screenshot(path=out / "copy.png")
    chain = [new_id]
    for i in range(6):
        with page.expect_response("**/node/clone") as result:
            page.click("#btnCopyNode")
        assert result.value.ok, result.value.text()[:120]
        next_id = result.value.json()["node_id"]
        expect(page.locator("#insNodeId")).to_have_value(next_id)
        assert len(next_id) == len(new_id)
        chain.append(next_id)
        bounds = page.locator(f'[data-graph-node="{next_id}"]').evaluate("""el=>{
            const a=el.getBoundingClientRect(), s=document.getElementById("canvasShell").getBoundingClientRect();
            const overlaps=[...document.querySelectorAll("#nodeLayer [data-graph-node]")].some(other=>{
                const b=other.getBoundingClientRect();
                return other!==el && a.right>b.left && a.left<b.right && a.top<b.bottom && a.bottom>b.top;
            });
            return [a.left>=s.left && a.right<=s.right && a.top>=s.top && a.bottom<=s.bottom,!overlaps];
        }""")
        print("Clone", i+2, "ID length", len(next_id), "in viewport, clear", bounds, flush=True)
        assert all(bounds)
    page.screenshot(path=out / "chain.png")
    page.fill("#insNodeName", "连续复制终点")
    with page.expect_response("**/node/update*") as saved:
        page.click("#btnSaveNode")
    assert saved.value.ok
    page.reload()
    tab("nodes")
    page.locator(f'[data-graph-node="{chain[-1]}"]').click()
    expect(page.locator("#insNodeName")).to_have_value("连续复制终点")
    restored = {n["id"]: n for n in graph()}
    assert len(restored) == len(before) + len(chain) and len(set(chain)) == len(chain)
    assert all(restored[n["id"]] == n for n in nodes if n["id"] != new_id)
    assert restored[new_id]["name"] == "独立副本"
    assert len({restored[key]["name"] for key in chain}) == len(chain)
    for key in chain:
        row = restored[key]
        assert row["server_id"] == key and not row["daemon_port"] and not row["ui"]["network"]["endpoints"]
    print("Seven clones, separate service IDs, no overlap, save, disable, restore, reload and source unchanged PASS", flush=True)
