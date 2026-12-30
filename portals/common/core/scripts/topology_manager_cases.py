"""Check diagram creation over HTTP and through the real manager UI."""


from urllib.parse import parse_qs, urlsplit


def check_manager(page, base, out):
    from repositories.admin.projects_repo import upsert_project
    from models.data import projects_db

    project_name = '画布联调 "甲" & 乙'
    upsert_project("canvasqa", dict(projects_db["canvasqa"], name=project_name))
    scope = dict(project_id="canvasqa", env_key="development")
    api = base + "/api/ops-platform/"
    catalog = api + "topologies/"
    delayed = []

    def hold_blueprints(route):
        print("holding blueprints", flush=True)
        delayed.append(route)

    page.context.route(api + "topology-blueprints", hold_blueprints)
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
        assert all(created.value.request.post_data_json[k] == v for k, v in scope.items())
        page.wait_for_url(lambda url: url != previous and "topology_id=topology-" in url)
        tid = parse_qs(urlsplit(page.url).query)["topology_id"][0]
        assert posts[before:] == [catalog + action]
        page.reload()
        page.wait_for_function("document.querySelectorAll('[data-graph-node]').length === 6")
        return tid

    def open_list():
        page.locator("#btnManageTopologyHeader").click()
        page.locator("#topologyRegistryRows [data-topology-open]").first.wait_for()

    late = []
    page.route("**/api/ops-platform/topologies?*", lambda route: late.append(route), times=1)
    page.locator("#btnManageTopologyHeader").click()
    dialog = page.get_by_role("dialog", name="拓扑图管理")
    assert dialog.is_visible()
    assert page.input_value("#topologyCreateProjectName") == project_name
    assert page.evaluate("document.activeElement.id") == "btnCloseTopologyManager"
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("document.activeElement.id") == "btnSubmitCreateTopology"
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "btnCloseTopologyManager"
    page.keyboard.press("Escape")
    assert not dialog.is_visible()
    assert page.evaluate("document.activeElement.id") == "btnManageTopologyHeader"
    open_list()
    assert len(late) == 1
    with page.expect_response(lambda r: r.url == late[0].request.url):
        late[0].fulfill(status=200, json={"ok": True, "topologies": []})
    page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    assert page.locator("#topologyRegistryRows [data-topology-open]").count() == 2
    print("Manager keyboard focus, Escape, reopen and stale list response PASS", flush=True)
    page.select_option("#topologyCopySource", "default-qa")
    page.fill("#topologyCreateName", "保留重试草稿")
    page.keyboard.press("Escape")
    page.route("**/api/ops-platform/topologies?*", lambda route: route.abort(), times=1)
    page.click("#btnManageTopologyHeader")
    page.locator("#topologyRegistryRows").get_by_text("列表加载失败", exact=False).first.wait_for()
    print("Failure pager state", page.inner_text("#topologyManagerPageInfo"),
          page.is_disabled("#topologyManagerPageSize"), flush=True)
    assert page.is_disabled("#topologyManagerPageSize")
    assert page.is_disabled("#topologyManagerPrev") and page.is_disabled("#topologyManagerNext")
    assert "共" not in page.inner_text("#topologyManagerPageInfo")
    assert not page.locator("#topologyRegistryRows [data-topology-open]").count()
    assert page.is_disabled("#topologyCopySource")
    before = len(posts)
    page.click("#btnSubmitCreateTopology")
    assert len(posts) == before
    page.screenshot(path=out / "list-unavailable.png")
    page.get_by_role("button", name="重新加载列表").click()
    page.locator("#topologyRegistryRows [data-topology-open]").first.wait_for()
    assert page.is_enabled("#topologyManagerPageSize")
    assert page.input_value("#topologyCopySource") == "default-qa"
    assert page.input_value("#topologyCreateName") == "保留重试草稿"
    print("No stale pagination or implicit create, retry retains source and draft PASS", flush=True)
    def change_target():
        before = len(posts)
        page.select_option("#topologyCreateEnv", "testing")
        source = page.locator("#topologyCopySource")
        assert not source.locator('option[value="default-qa"]').count()
        page.click("#btnSubmitCreateTopology")
        page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        print("Switched target POSTs", posts[before:], flush=True)
        assert len(posts) == before
        assert "明确选择不复制" in page.inner_text("#topologyCreateError")
        assert source.is_enabled()
        assert page.input_value("#topologyCreateName") == "保留重试草稿"
        return source

    change_target()
    page.select_option("#topologyCreateEnv", "development")
    assert not page.input_value("#topologyCopySource")
    page.select_option("#topologyCopySource", "default-qa")
    page.keyboard.press("Escape")
    page.route("**/api/ops-platform/topologies?*", lambda route: route.abort(), times=1)
    page.click("#btnManageTopologyHeader")
    page.get_by_role("button", name="重新加载列表").wait_for()
    switch = change_target()
    switch.select_option(label="不复制，创建新拓扑")
    assert not page.inner_text("#topologyCreateError")
    page.select_option("#topologyCreateEnv", "development")
    page.get_by_role("button", name="重新加载列表").click()
    page.locator("#topologyRegistryRows [data-topology-open]").first.wait_for()
    print("Environment switch requires explicit choice, including pending retry PASS", flush=True)
    page.locator("#btnCreateTopologyFromModal").click()
    page.locator("#topologyCopySource").select_option("default-qa")
    page.fill("#topologyCreateName", "保留编辑中的名称")
    page.locator("#btnManageBlueprints").click()
    options = page.locator("#topologyBlueprintOptions")
    print("Delayed blueprint panel", options.inner_text(), flush=True)
    assert "正在加载蓝图" in options.inner_text()
    page.screenshot(path=out / "blueprints-loading.png")
    for _ in range(100):
        if delayed:
            break
        page.wait_for_timeout(100)
    assert len(delayed) == 1
    delayed[0].fulfill(status=503, json={"ok": False})
    page.context.unroute(api + "topology-blueprints", hold_blueprints)
    retry = options.get_by_role("button", name="蓝图加载失败，点击重试")
    retry.wait_for()
    page.screenshot(path=out / "blueprints-retry.png")
    with page.expect_response(lambda r: r.url.startswith(api + "topology-blueprints")) as loaded:
        retry.click()
    assert loaded.value.ok and len(loaded.value.json()["blueprints"]) >= 4
    button = options.get_by_role("button").filter(has_text="最小框架")
    button.wait_for()
    assert page.input_value("#topologyCreateName") == "保留编辑中的名称"
    assert page.input_value("#topologyCopySource") == "default-qa"
    print("Retry loaded blueprints in the open dialog, copy and draft preserved PASS", flush=True)
    button.click()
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
    boxes = page.locator(
        "#topologyManagerModal :is(.topology-modal-card, tr, .topology-form-grid, #btnSubmitCreateTopology)"
    ).evaluate_all("""items => items.map(item => {
        const {y,height,bottom} = item.getBoundingClientRect();
        return [Math.round(y),Math.round(height),Math.round(bottom)];
    })""")
    print("Manager panel, table, form and action bounds", boxes, flush=True)
    columns = page.locator(".topology-manager-table th").evaluate_all(
        "cells => cells.map(cell => Math.round(cell.getBoundingClientRect().width))")
    print("Manager column widths", columns, flush=True)
    assert all(len(value) == 19 for value in page.locator("#topologyRegistryRows td:nth-child(5)").all_inner_texts())
    page.screenshot(path=out / "manager-four-wide.png")
    assert all(abs(actual - target) <= 2 for actual, target in
               zip(columns, [154, 94, 89, 67, 155, 87, 63, 63, 194], strict=True)), columns
    assert [box[1] for box in boxes[1:6]] == [45, 49, 49, 49, 49], boxes
    assert boxes[0][2] - boxes[-1][2] >= 32, boxes
    assert page.locator("#topologyCreateNameCount").evaluate("""el => {
        const input = document.querySelector('#topologyCreateName').getBoundingClientRect();
        const count = el.getBoundingClientRect();
        return Math.abs(input.top + input.height / 2 - count.top - count.height / 2) <= 1;
    }""")
    for width in (375, 390, 768, 1024, 1280, 1440, 1535, 1536, 1600, 1920):
        page.set_viewport_size({"width": width, "height": 900})
        card = page.locator("#topologyManagerModal .topology-modal-card")
        assert card.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width
        assert card.evaluate("el => el.getBoundingClientRect().right <= innerWidth"), width
        if width >= 1536:
            assert page.locator(".topology-manager-table-wrap").evaluate("el=>el.scrollWidth<=el.clientWidth+1"), width
            assert page.locator("#topologyRegistryRows td").evaluate_all(
                "cells => cells.every(el=>el.scrollWidth<=el.clientWidth+1)"), width
    page.set_viewport_size({"width": 1440, "height": 900})
    print("Manager ten widths and desktop column fit PASS", flush=True)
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
        current = page.request.get(api + "topology", params=dict(scope, topology_id=copy)).json()["topology"]
        result = page.request.post(api + "topology/apply-blueprint", data=dict(
            scope, topology_id=copy, expected_revision=current["meta"]["updated_at"],
            blueprint_id="pressure_test_framework", replace_existing=replace))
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
    page.locator("#topologyCreateDesc").fill("跨会话复制说明")
    with page.expect_response(lambda r: r.url == catalog + "copy") as stale:
        page.locator("#btnSubmitCreateTopology").click()
    assert stale.value.status == 409
    page.locator("#topologyCreateError").get_by_text("重新选择", exact=False).wait_for()
    assert page.input_value("#topologyCreateName") == "保留输入"
    assert page.is_enabled("#btnSubmitCreateTopology") and len(rows()) == 11
    assert page.evaluate("document.activeElement.id") == "topologyCopySource"
    assert not page.locator(f'#topologyCopySource option[value="{source}"]').count()
    assert not page.locator(f'#topologySelector option[value="{source}"]').count()
    assert not page.locator(f'[data-topology-copy="{source}"]').count()
    before = len(posts)
    page.locator("#btnSubmitCreateTopology").click()
    page.locator("#topologyCreateError").get_by_text("明确选择不复制", exact=False).wait_for()
    assert len(posts) == before and len(rows()) == 11
    page.locator("#topologyCopySource").select_option("default-qa")
    assert page.input_value("#topologyCreateName") == "保留输入"
    assert page.input_value("#topologyCreateDesc") == "跨会话复制说明"
    recovered = submit("copy", "保留输入")
    assert detail(recovered, 6, 6) == detail("default-qa", 6, 6)
    assert len(rows()) == 12
    print("Stale source removed, no implicit create, input retained and explicit copy retry PASS", flush=True)

    open_list()
    page.select_option("#topologyCopySource", copy)
    page.fill("#topologyCreateName", "关闭后保留草稿")
    page.keyboard.press("Escape")
    assert page.request.post(catalog + "delete", data=dict(scope, topology_id=copy)).ok
    open_list()
    page.locator("#topologyCreateError").get_by_text("重新选择", exact=False).wait_for()
    assert page.input_value("#topologyCreateName") == "关闭后保留草稿"
    assert not page.input_value("#topologyCopySource")
    assert not page.locator(f'#topologySelector option[value="{copy}"]').count()
    before = len(posts)
    page.click("#btnSubmitCreateTopology")
    page.locator("#topologyCreateError").get_by_text("明确选择不复制", exact=False).wait_for()
    assert len(posts) == before and len(rows()) == 11
    print("Reopening after external deletion requires an explicit selection PASS", flush=True)

    page.select_option("#topologyCreateEnv", "testing")
    page.select_option("#topologyCopySource", label="不复制，创建新拓扑")
    with page.expect_response(lambda r: r.url == catalog + "create") as fresh:
        page.click("#btnSubmitCreateTopology")
    created = fresh.value
    assert created.ok, created.text()[:160]
    data = created.request.post_data_json
    assert data["env_key"] == "testing" and data["project_id"] == "canvasqa"
    assert not data.get("source_topology_id") and not data["blueprint_id"]
    assert len(posts) == before + 1 and len(rows()) == 11
    page.wait_for_url(lambda url: "env_key=testing" in url and "topology_id=topology-" in url)
    target = parse_qs(urlsplit(page.url).query)["topology_id"][0]
    result = page.request.get(catalog + "detail", params=dict(scope, env_key="testing", topology_id=target))
    assert result.ok and result.json()["registry"]["name"] == "关闭后保留草稿"
    assert not result.json()["topology"]["nodes"] and not result.json()["topology"]["edges"]
    page.wait_for_function("id => document.querySelector('#topologySelector').value === id", arg=target)
    assert page.locator(".ops-topology-app").get_attribute("data-env-key") == "testing"
    assert page.input_value("#topologyCreateEnv") == "testing"
    assert not page.locator("[data-graph-node]").count()
    print("Explicit new topology in testing, development unchanged PASS", flush=True)
