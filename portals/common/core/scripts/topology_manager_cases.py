"""Check diagram creation over HTTP and through the real manager UI."""


from urllib.parse import parse_qs, urlsplit


def check_manager(page, base, out):
    scope = dict(project_id="canvasqa", env_key="development")
    api = base + "/api/ops-platform/"
    catalog = api + "topologies/"
    page.goto(base + "/admin/projects/canvasqa/topologies/canvas?env_key=development&topology_id=default-qa")
    page.locator("[data-graph-node]").first.wait_for()
    posts = []
    page.on("request", lambda r: posts.append(r.url) if r.url.startswith(catalog) and r.method == "POST" else None)

    def detail(tid, nodes, edges):
        result = page.request.get(catalog + "detail", params=dict(scope, topology_id=tid))
        assert result.ok, result.text()[:200]
        data = result.json()
        assert data["registry"]["owner"] == "林遥"
        assert not data["bindings"] and not data["service_bindings"]
        graph = data["topology"]
        ids = {n["id"] for n in graph["nodes"]}
        assert len(ids) == len(graph["nodes"]) == nodes, (tid, len(ids), nodes)
        assert all(n["project_id"] == "canvasqa" and n["env"] == "development" for n in graph["nodes"])
        assert len(graph["edges"]) == edges, (tid, len(graph["edges"]), edges)
        assert all(e["from"] in ids and e["to"] in ids for e in graph["edges"])
        return ids

    def submit(action, name):
        page.locator("#topologyCreateName").fill(name)
        before = len(posts)
        previous = page.url
        with page.expect_response(lambda r: r.url == catalog + action) as created:
            page.locator("#btnSubmitCreateTopology").evaluate("btn => {btn.click(); btn.click()}")
        assert created.value.ok, created.value.text()[:200]
        page.wait_for_url(lambda url: url != previous and "topology_id=topology-" in url)
        tid = parse_qs(urlsplit(page.url).query)["topology_id"][0]
        assert posts[before:] == [catalog + action]
        page.reload()
        page.wait_for_function("document.querySelectorAll('[data-graph-node]').length === 6")
        return tid

    def open_list():
        page.locator("#btnManageTopologyHeader").click()
        page.locator("#topologyRegistryRows [data-topology-open]").first.wait_for()

    open_list()
    page.locator("#btnCreateTopologyFromModal").click()
    page.locator("#topologyCopySource").select_option("default-qa")
    page.locator("#btnManageBlueprints").click()
    page.locator("#topologyBlueprintOptions button").filter(has_text="最小框架").click()
    assert not page.input_value("#topologyCopySource")
    assert page.input_value("#topologyCreateBlueprint") == "minimal_framework"
    source = submit("create", "最小框架")
    original = detail(source, 6, 6)
    open_list()
    page.locator("#topologyCreateBlueprint").select_option("medium_framework")
    page.locator('[data-topology-copy="' + source + '"]').click()
    assert not page.input_value("#topologyCreateBlueprint")
    assert page.input_value("#topologyCopySource") == source
    copy = submit("copy", "服务副本")
    assert detail(copy, 6, 6) == original
    open_list()
    page.screenshot(path=out / "manager-four.png")
    page.set_viewport_size({"width": 1600, "height": 900})
    assert page.locator("#topologyRegistryRows tr").count() == 4
    page.screenshot(path=out / "manager-four-wide.png")
    for width in (375, 390, 768, 1024, 1280, 1440, 1920):
        page.set_viewport_size({"width": width, "height": 900})
        card = page.locator("#topologyManagerModal .topology-modal-card")
        assert card.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width
        assert card.evaluate("el => el.getBoundingClientRect().right <= innerWidth"), width
    page.set_viewport_size({"width": 1440, "height": 900})
    print("Manager seven widths PASS", flush=True)
    page.locator("#btnCloseTopologyManager").click()
    print("Manager blueprint, copy, reload, owner, graph, single POST per double-click PASS", flush=True)

    def rows():
        return page.request.get(api + "topologies", params=scope).json()["topologies"]

    before = rows()
    for action, body, status in [
        ("create", dict(blueprint_id="gone"), 404),
        ("create", dict(env_key=""), 400),
        ("create", dict(env_key="deleted"), 400),
        ("create", dict(project_id="deleted"), 404),
        ("copy", dict(source_topology_id=source, env_key=""), 400),
        ("copy", dict(source_topology_id="other-qa"), 409),
        ("copy", dict(source_topology_id="test-qa"), 409),
        ("copy", dict(source_topology_id="gone"), 409),
        ("copy", dict(source_topology_id=source, blueprint_id="minimal_framework"), 400),
    ]:
        response = page.request.post(catalog + action, data=dict(scope, name="拒绝创建", **body))
        assert response.status == status, (action, status, response.status, response.text()[:200])
    for env in ("", "deleted"):
        response = page.request.post(api + "topology/apply-blueprint", data=dict(
            scope, env_key=env, topology_id=source, blueprint_id="minimal_framework"))
        assert response.status == 400
    assert rows() == before
    print("Invalid blueprint, conflicting inputs, stale/wrong scope copy leave registry unchanged PASS", flush=True)

    for bid, n, e in [("medium_framework", 9, 15), ("full_framework", 12, 26), ("pressure_test_framework", 3, 2)]:
        result = page.request.post(catalog + "create", data=dict(scope, name=bid, blueprint_id=bid, owner="错误账号"))
        assert result.ok, result.text()[:200]
        detail(result.json()["topology_id"], n, e)
        print(bid, n, e, "PASS", flush=True)
    for replace, count in [(True, 3), (False, 6)]:
        result = page.request.post(api + "topology/apply-blueprint", data=dict(
            scope, topology_id=copy, blueprint_id="pressure_test_framework", replace_existing=replace))
        assert result.ok, result.text()[:200]
        assert detail(copy, count, count // 3 * 2).isdisjoint(original)
    assert original == detail(source, 6, 6)
    print("Replacement and append with isolated source PASS", flush=True)

    for i in range(5):
        assert page.request.post(catalog + "create", data=dict(scope, name="分页" + str(i))).ok
    open_list()
    assert page.locator("#topologyRegistryRows tr").count() == 10
    page.locator("#topologyManagerNext").click()
    assert page.locator("#topologyRegistryRows tr").count() == 2
    page.locator("#topologyManagerPageSize").select_option("20")
    assert page.locator("#topologyRegistryRows tr").count() == 12
    print("Manager pagination 10 + 2, resize to 20 PASS", flush=True)
    page.locator('[data-topology-copy="' + source + '"]').click()
    assert page.request.post(catalog + "delete", data=dict(scope, topology_id=source)).ok
    page.locator("#topologyCreateName").fill("保留输入")
    with page.expect_response(lambda r: r.url == catalog + "copy") as stale:
        page.locator("#btnSubmitCreateTopology").click()
    assert stale.value.status == 409
    page.locator("#topologyCreateError").get_by_text("重新选择", exact=False).wait_for()
    assert page.input_value("#topologyCreateName") == "保留输入"
    assert page.is_enabled("#btnSubmitCreateTopology") and len(rows()) == 11
    print("Stale copy in open dialog keeps input and requires reselection PASS", flush=True)
