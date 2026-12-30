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
    for value in ("test", "run"):
        mode(value)
        before = graph()
        enabled = page.locator(controls).evaluate_all("els=>els.filter(e=>!e.disabled).map(e=>e.id||e.className)")
        responses = [change(action).status for action in ("clone", "disable")]
        print(value, "enabled", enabled, "HTTP", responses, "graph changed", graph() != before, flush=True)
        assert not enabled and responses == [409, 409] and graph() == before
    mode("edit")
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
    assert next(n for n in graph() if n["id"] == "game-01") == next(n for n in before if n["id"] == "game-01")
    page.screenshot(path=out / "copy.png")
    print("One clone, separate service ID, no overlap, save, disable, restore, reload and source unchanged PASS", flush=True)
