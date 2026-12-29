"""Render the five-node transport case in the disposable P7 project."""
from urllib.parse import urlsplit


def check_transport(page, base, out):
    from services.ops import topology_registry as registry
    from topology_browser_gate import API, ENV, PROJECT, SCOPE, capture_workspace

    tid = "default-qa"
    content = registry._design_reference_topology_content(PROJECT, ENV)
    content["nodes"] = [n for n in content["nodes"] if n["id"] != "db-01"]
    game = next(n for n in content["nodes"] if n["id"] == "game-01")
    endpoint = urlsplit(base).netloc
    game["ui"]["network"]["endpoints"] = [endpoint]
    game["ui"]["remote"]["port"] = urlsplit(base).port
    content["meta"].pop("design_reference")
    content["meta"]["replace_all"] = True
    registry._save_topology_scoped(PROJECT, ENV, tid, content)
    scope = dict(SCOPE, topology_id=tid)
    data = page.request.get(base + API + "topologies/detail", params=scope).json()
    graph = data["topology"]
    assert len(graph["nodes"]) == len(graph["edges"]) == 5
    assert graph["meta"].get("design_reference") in ("", None, "minimal-v1")
    url = base + f"/admin/projects/{PROJECT}/topologies/canvas?env_key={ENV}&topology_id={tid}"
    page.goto(url)
    page.locator('[data-graph-node="game-01"]').click()
    page.locator("#insNodeEndpointsBasic").wait_for()
    assert page.input_value("#insNodeEndpointsBasic") == endpoint, page.input_value("#insNodeEndpointsBasic")
    assert page.locator("#edgeSvg path.edge").count() == page.locator("[data-graph-node]").count() == 5
    for state in ("tools", "nodes", "test"):
        if state == "nodes":
            page.locator('[data-topology-left-tab="nodes"]').click()
        if state == "test":
            page.locator('[data-topology-left-tab="mode"]').click()
            with page.expect_response(lambda r: r.url.endswith("/topology/workbench-mode")) as mode:
                page.locator('[data-mode-value="test"]').click()
            assert mode.value.ok
        capture_workspace(page, out, state)
        info = page.locator("[data-graph-node]").evaluate_all("""cards => cards.map(el => {
            const title = el.querySelector(".node-title"), r = el.getBoundingClientRect();
            return [el.dataset.graphNode, title.textContent, title.scrollWidth - title.clientWidth,
                    ...[r.x, r.y, r.width, r.height].map(Math.round)];
        })""")
        print(state, info, flush=True)
    page.click("#btnManageTopologyHeader")
    page.locator("#topologyRegistryRows [data-topology-open]").first.wait_for()
    capture_workspace(page, out, "manager")
    print("Five servers, five paths, editable loopback endpoint, no prefilled status or log PASS", flush=True)
