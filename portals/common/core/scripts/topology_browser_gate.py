"""Test stale deep links against a disposable portal and real Chrome."""
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from threading import Thread
import json
import hashlib
import logging
import secrets
import sys
import tempfile

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from workstation_browser_gate import isolated_site

PROJECT = "canvasqa"
ENV = "development"
SCOPE = {"project_id": PROJECT, "env_key": ENV}
API = "/api/ops-platform/"


def login(page, base, password, username="林遥"):
    page.goto(base + "/login", wait_until="domcontentloaded", timeout=45000)
    page.locator('[name="username"]').fill(username, timeout=30000)
    page.locator('[name="password"]').fill(password, timeout=30000)
    # A locator action otherwise inherits the shorter control timeout during the redirect.
    # Dashboard callers need the CSRF bootstrap installed before their first same-page POST.
    with page.expect_navigation(wait_until="domcontentloaded", timeout=45000) as destination:
        with page.expect_response(lambda r: r.url == base + "/login" and r.request.method == "POST",
                                  timeout=20000) as submitted:
            page.locator('[name="password"]').press("Enter", timeout=45000)
    assert submitted.value.status in (302, 303), submitted.value.status
    assert destination.value and destination.value.ok and urlsplit(page.url).path != "/login", "Login failed"


def seed_scopes():
    from repositories.admin.projects_repo import upsert_project
    from server_frameworks.topology_plane import open_topology

    for pid in (PROJECT, "anotherqa"):
        upsert_project(pid, dict(name=pid, game_id=pid, server_mode="topology", created_by="林遥",
                                 editors=["editor"], viewers=["reader"], status="active"))
    open_topology(PROJECT, ENV, "default-qa", "保留的拓扑", "林遥")
    open_topology(PROJECT, ENV, "old-qa", "待删除的拓扑", "林遥")
    open_topology(PROJECT, "testing", "test-qa", "测试环境拓扑", "林遥")
    open_topology("anotherqa", ENV, "other-qa", "其他项目拓扑", "林遥")
    # Seed only the two disposable diagrams used for drag/save and stale-link tests.
    from services.ops import topology_registry as registry
    for tid in ("default-qa", "old-qa"):
        diagram = registry._core_minimal_topology_content(PROJECT, ENV)
        registry._save_topology_scoped(PROJECT, ENV, tid, diagram)
    return registry


def check_links(page, base, out):
    from server_frameworks.topology_plane import close_topology
    from services.ops.storage import _load_agent_jobs
    from models.db import get_audit_log_from_db

    registry = seed_scopes()
    api = base + API
    canvas = base + f"/admin/projects/{PROJECT}/topologies/canvas?env_key={ENV}"
    old_url = canvas + "&topology_id=old-qa"
    history = []
    page.on("response", lambda r: history.append((r.request.method, r.status, r.url.replace(base, "")))
            if API in r.url else None)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    with page.expect_response(lambda r: "/topology?" in r.url) as first:
        page.goto(old_url)
    assert first.value.json()["topology_id"] == "old-qa"
    node_rows = registry._load_nodes()
    page.locator("#nodeLayer > *").first.wait_for()
    jobs = _load_agent_jobs()
    audit = get_audit_log_from_db(action_filter="ops_platform_topology_save")
    # Delete after the click but before Flask receives the save. A background
    # refresh can otherwise detect deletion first and remove the workbench.
    def delete_before_save(route):
        assert close_topology("old-qa")
        route.continue_()

    page.route("**/api/ops-platform/topology/save", delete_before_save, times=1)
    with page.expect_response(lambda r: r.url.endswith("/topology/save")) as save:
        page.locator("#toolSave").click()
    assert save.value.status == 409
    page.get_by_text("该拓扑已失效，请重新选择", exact=True).wait_for()
    response = page.request.get(api + "topology", params={**SCOPE, "topology_id": "old-qa"})
    print("deleted ID read", response.status, response.json().get("topology_id"), flush=True)
    assert response.status == 409 and response.json()["error"] == "topology_mismatch"
    default = page.request.get(api + "topology", params=SCOPE).json()
    assert default["topology_id"] == "default-qa"
    from services.ops.storage import _upsert_runtime_run, _now_iso
    run = dict(SCOPE, topology_id="default-qa", run_id="qa-read", managed=True, op="stop",
               status="failed", items=[dict(node_id="a", status="FAILED")], logs=[],
               created_at=_now_iso(), updated_at=_now_iso())
    _upsert_runtime_run(run)
    wrong = dict(project_id=PROJECT, env_key="testing", topology_id="test-qa", run_id=run["run_id"])
    mismatch = page.request.get(api + "runtime/flow-status", params=wrong)
    assert mismatch.status == 409 and mismatch.json()["error"] == "run_scope_mismatch"
    for nodes, edges in [
        ([{"id": "a"}, {"id": "a"}], []),
        ([{"id": "a"}, {"id": "b", "server_id": "A"}], []),
        ([{"id": "a"}], [{"from": "a", "to": "b"}]),
        ([{"id": "a"}], [{"from": "a", "to": "a"}]),
    ]:
        bad = page.request.post(api + "topology/save", data={
            **SCOPE, "topology_id": "default-qa", "topology": dict(nodes=nodes, edges=edges)})
        assert bad.status == 400 and bad.json()["error"] == "topology_contract_invalid"
    for tid in ("old-qa", "test-qa", "other-qa"):
        scope = {**SCOPE, "topology_id": tid}
        assert page.request.get(api + "topology", params=scope).status == 409
        for route, body in [
            ("topology/save", {"topology": default["topology"]}),
            ("topology/node/update", {"node_id": "gateway"}),
            ("node/add-from-preset", {"preset_id": "gateway_http"}),
            ("runtime/flow-control", {"op": "start"}),
            ("runtime/flow-control", {"op": "stop"}),
            ("actions/execute", {"action_type": "health_check", "node_id": "gateway"}),
            ("topologies/delete", {}),
            ("topologies/set-default", {}),
        ]:
            result = page.request.post(api + route, data={**scope, **body})
            print(tid, route, result.status, flush=True)
            assert result.status == 409, (route, result.text()[:240])
    after = page.request.get(api + "topology", params=SCOPE).json()
    assert after["topology"] == default["topology"]
    assert jobs == _load_agent_jobs()
    assert registry._load_nodes() == node_rows
    assert audit == get_audit_log_from_db(action_filter="ops_platform_topology_save")
    history.clear()
    page.goto(old_url)
    page.reload()
    page.get_by_text("该拓扑已失效，请重新选择", exact=True).wait_for()
    assert page.locator(".ops-topology-app").count() == 0
    page.screenshot(path=out / "stale.png")
    assert not any("default-qa" in url or method == "POST" for method, _, url in history), history
    page.get_by_text("重新选择拓扑", exact=True).click()
    page.locator('a[href*="canvas?"][href*="default-qa"]').first.wait_for()
    assert page.locator("#taEnv").input_value() == ENV
    assert not page.locator('a[href*="canvas?"][href*="test-qa"]').count()
    with page.expect_response(lambda r: "/topology?" in r.url) as selected:
        page.locator('a[href*="canvas?"][href*="default-qa"]').first.click()
    assert selected.value.json()["topology_id"] == "default-qa"
    assert "env_key=development" in page.url and "topology_id=default-qa" in page.url
    (out / "requests.json").write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf8")
    print("reselected", page.url, flush=True)
    check_canvas(page, out)
    assert get_audit_log_from_db(action_filter="ops_platform_topology_save") != audit
    assert not errors, errors


def check_canvas_grid(page, dots):
    result = page.locator(".ops-grid-bg").evaluate("""(layer, dots) => {
      const style = getComputedStyle(layer);
      const m = new DOMMatrix(document.getElementById('scene').style.transform);
      const step = parseFloat(style.getPropertyValue('--step'));
      const dx = (m.e - parseFloat(style.backgroundPositionX)) / step;
      const dy = (m.f - parseFloat(dots ? style.maskPositionY : style.backgroundPositionY)) / step;
      const gradients = style.backgroundImage.split("repeating-linear-gradient").length - 1;
      return [gradients === (dots ? 1 : 2) && style.maskImage.startsWith("repeating-linear-gradient") === dots,
              step - m.a * 20, dx - Math.round(dx), dy - Math.round(dy), step, m.a];
    }""", dots)
    assert result[0] and max(abs(n) for n in result[1:4]) < .001, result
    print("Grid", "dots" if dots else "lines", result[4:], flush=True)


def capture_workspace(page, out, state):
    assert page.locator(".ops-shell-nav-tree [aria-current=page]").inner_text() == "拓扑管理"
    for width in (1440, 1600):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(350)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, state)
        name = state if width == 1440 else f"{state}-wide"
        page.screenshot(path=out / (name + ".png"))
        if state == "manager":
            card = page.locator("#topologyManagerModal .topology-modal-card").bounding_box()
            print("manager", width, card, flush=True)
            assert abs(card["width"] - width * .63) <= 1 and abs(card["height"] - 810) <= 1
            assert abs(card["y"] - .073 * 900) <= 1
            assert abs(width - card["x"] - card["width"] - .012 * width) <= 1
            continue
        check_canvas_grid(page, state == "nodes")
        if state == "test":
            panel = page.locator("#runtimeSummaryCard")
            summary = panel.locator("summary")
            card = panel.locator(".topology-runtime-summary").bounding_box()
            box = summary.bounding_box()
            assert 12 <= box["y"] - card["y"] - card["height"] <= 14
            summary.press("Enter")
            info = panel.locator("#runtimeTopologyInfo")
            assert info.is_visible()
            details = info.inner_text().split(" · ")
            print("Runtime topology details", width, details, flush=True)
            assert len(details) == 3 and details[0] and details[1] == "开发环境" and details[2]
            assert panel.evaluate("e => e.scrollWidth <= e.clientWidth")
            summary.press("Space")
            assert not info.is_visible()
            page.locator(".topology-runtime-title").click()
        if state in ("tools", "nodes"):
            heading = page.get_by_role("heading", name="节点属性", exact=True)
            bounds = page.locator("#inspectorBody").evaluate("""body => {
              const edge = body.getBoundingClientRect();
              const rect = id => document.getElementById(id).getBoundingClientRect();
              return [body.scrollWidth - body.clientWidth, Math.round(edge.bottom - rect('insNodeNotes').bottom),
                      Math.round(edge.bottom - rect('insNodeEndpointsBasic').bottom), rect('insNodeRole').height];
            }""")
            print("Inspector overflow, space after notes / endpoint, role height", state, width, bounds, flush=True)
            assert bounds[0] == 0 and bounds[3] == 30, bounds
            if state == "nodes":
                assert bounds[1] >= 0 and page.locator(".topology-inspector-actions-nodes button").evaluate_all(
                    "els => els.length === 4 && new Set(els.map(e => e.offsetTop)).size === 1 && els.every(e => e.scrollWidth <= e.clientWidth)")
            assert heading.is_visible() and page.locator("#inspectorTitle").inner_text() != "节点属性"
            assert heading.bounding_box()["y"] < page.locator("#inspectorTitle").bounding_box()["y"]
        if state == "tools":
            assert page.locator("#btnSaveNodeTools").is_enabled()
            assert page.evaluate("""() => {
              const rect = id => document.getElementById(id).getBoundingClientRect();
              const actions = [...document.querySelectorAll('.topology-inspector-actions-tools button')];
              return actions.length === 5 && new Set(actions.map(x=>x.offsetTop)).size === 1
                && actions.every(x => x.scrollWidth <= x.clientWidth)
                && rect('insNodeRole').top === rect('insNodeBizStatus').top
                && rect('insNodeEndpointsBasic').bottom <= rect('inspectorBody').bottom;
            }"""), (width, "inspector alignment")
        elif state == "nodes":
            assert page.is_hidden("#btnSaveNodeTools") and page.is_visible("#btnSaveNode")
        left, canvas, right, log = page.evaluate("""() => [
          '.topology-left-panel','#canvasShell','.topology-right-panel','.topology-log-card'
        ].map(sel => {
          const {left,top,right,bottom} = document.querySelector(sel).getBoundingClientRect();
          return [left,top,right,bottom].map(Math.round);
        })""")
        print(state, width, left, canvas, right, log, flush=True)
        assert left[2] < canvas[0] < canvas[2] < right[0]
        assert left[1] == canvas[1] == right[1] and canvas[3] < log[1] < log[3] <= 900
        assert log[0] == (left[0] if state == "tools" else canvas[0])
        assert log[2] == (right[2] if state == "test" else canvas[2])
        assert left[3] == (canvas[3] if state == "tools" else log[3])
        assert right[3] == (canvas[3] if state == "test" else log[3])
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(350)


def check_node_toolbar(page):
    picker = page.locator("#canvasZoomSelect")
    grid = page.locator("#canvasViewGrid")
    align = page.locator("#canvasViewAlign")
    cards = page.locator("#nodeLayer [data-graph-node]")

    def positions():
        return cards.evaluate_all("els=>els.map(e=>[e.offsetLeft,e.offsetTop])")

    def camera():
        return page.locator("#scene").evaluate("""e=>{
          const m = new DOMMatrix(e.style.transform);
          const canvas = document.getElementById('canvasShell');
          return [(canvas.clientWidth/2-m.e)/m.a, (canvas.clientHeight/2-m.f)/m.a, m.a];
        }""")

    assert picker.is_visible() and align.is_enabled()
    check_canvas_grid(page, True)
    original = positions()
    x, y, _ = camera()
    picker.select_option("75")
    a, b, zoom = camera()
    check_canvas_grid(page, True)
    assert abs(a-x) < .01 and abs(b-y) < .01 and zoom == .75, (x, y, a, b, zoom)
    page.locator("#zoomLockBtn").click()
    assert picker.is_disabled()
    for tab in ("tools", "mode", "nodes"):
        page.locator(f'[data-topology-left-tab="{tab}"]').click()
        # The tab schedules a fit two animation frames later unless zoom is locked.
        page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done))))")
        check_canvas_grid(page, tab == "nodes")
        assert camera()[2] == zoom
    page.keyboard.press("Control+0")
    assert camera() == [a, b, zoom]
    page.locator("#zoomLockBtn").click()
    page.locator("#canvasQuickFocus").click()
    value = picker.locator("option:checked").text_content()
    print("Node mode zoom", value, flush=True)
    assert value == page.locator("#zoomLabel").text_content()
    assert abs(float(value[:-1]) - 100*camera()[2]) <= .51
    grid.press("Space")
    assert grid.get_attribute("aria-pressed") == "false" and page.is_hidden(".ops-grid-bg")
    grid.press("Enter")
    assert grid.get_attribute("aria-pressed") == "true" and page.is_visible(".ops-grid-bg")
    assert original == positions()
    first, second = [cards.nth(i).bounding_box() for i in (0, 1)]
    page.mouse.move(first["x"] + first["width"]/2, first["y"] + first["height"]/2)
    page.mouse.down()
    page.mouse.move(second["x"] + second["width"]/2, second["y"] + second["height"]/2, steps=5)
    page.mouse.up()
    stacked = positions()
    assert stacked != original
    align.click()
    page.locator("#opsToast").filter(has_text="对齐后节点会重叠").wait_for()
    assert positions() == stacked
    page.keyboard.press("Control+z")
    assert positions() == original
    align.click()
    aligned = positions()
    check_canvas_grid(page, True)
    assert original != aligned and all(x % 20 == y % 20 == 0 for x, y in aligned), aligned
    align.click()
    page.locator("#opsToast").filter(has_text="节点已在网格上").wait_for()
    page.locator("#canvasQuickUndo").click()
    assert positions() == original, (positions(), original)
    page.locator("#canvasQuickRedo").click()
    assert positions() == aligned
    with page.expect_response(lambda r: r.url.endswith("/topology/save")) as saved:
        page.locator("#toolSave").click()
    assert saved.value.ok
    page.reload()
    cards.first.wait_for()
    assert positions() == aligned, (positions(), aligned)
    page.locator('[data-topology-left-tab="nodes"]').click()
    print("Zoom center, lock, grid toggle, collision rejection, snap, undo, redo and saved positions PASS", flush=True)


def check_incoming_paths(page):
    entries = page.evaluate("""() => {
      const game = document.querySelector('[data-graph-node="game-01"]').getBoundingClientRect();
      const entries = [];
      for (const path of document.querySelectorAll('#edgeSvg path.edge')) {
        if (path.previousElementSibling?.getAttribute('d') !== path.getAttribute('d')) return ['hit mismatch'];
        const end = path.getPointAtLength(path.getTotalLength()).matrixTransform(path.getScreenCTM());
        if (end.x <= game.left || end.x >= game.right) continue;
        if (Math.abs(end.y - game.top) < 6) entries.push('top');
        if (Math.abs(end.y - game.bottom) < 6) entries.push('bottom');
      }
      return entries.sort();
    }""")
    assert entries == ["bottom", "top"], entries
    print("Separated incoming links with matching hit paths", entries, flush=True)


def check_canvas(page, out):
    page.locator("#nodeLayer > *").first.wait_for()
    selector = page.locator("#topologySelector")
    assert selector.is_visible() and selector.input_value() == "default-qa"
    assert "测试环境拓扑" not in selector.inner_text()
    page.wait_for_timeout(450)
    print("nodes", page.locator("#nodeLayer > *").count(), "edges", page.locator("#edgeSvg path").count())
    script = page.evaluate("""() => performance.getEntriesByType('resource').find(
        item => new URL(item.name).pathname === '/ops-assets/workbench.js'
            && item.initiatorType === 'script' && item.decodedBodySize > 0)?.name""")
    assert script and script.endswith("/ops-assets/workbench.js?v=20261230-inspector-v41")
    print("Canvas script loaded", script.split("/ops-assets/")[1], flush=True)
    for asset in ("ops_platform_topology_workbench.css", "topology_inspector.css"):
        assert page.evaluate("""name => performance.getEntriesByType('resource').some(
          entry => entry.name.includes(name+'?v=20261230-inspector-v41'))""", asset), asset
    assert page.locator('[data-graph-node="auth-01"]').bounding_box()["y"] < page.locator(
        '[data-graph-node="ops-01"]').bounding_box()["y"]
    assert page.locator("#edgeLabelSvg .edge-remove").count() == 0
    capture_workspace(page, out, "tools")
    check_incoming_paths(page)
    page.click("#spacingToggle")
    assert page.is_visible("#spacingPanel")
    page.keyboard.press("Escape")
    assert page.is_hidden("#spacingPanel") and page.locator("#spacingToggle").evaluate("el => el === document.activeElement")
    field = page.locator("#insNodeDesc")
    original = field.input_value()
    field.fill("未保存的节点说明")
    agent_url = "**/api/ops-platform/agents?*"
    page.route(agent_url, lambda route: route.abort())
    page.locator("#nodeLayer").get_by_text("探活中断").first.wait_for()
    page.unroute(agent_url)
    page.locator("#nodeLayer").get_by_text("探活中断").first.wait_for(state="hidden")
    page.locator("#nodeLayer > *").first.wait_for()
    assert field.input_value() == "未保存的节点说明"
    field.fill(original)
    print("Agent polling disconnected and recovered, draft retained", flush=True)
    overflow = []
    for width in (1920, 1440, 1280, 1024, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(300)
        metrics = page.evaluate("""() => [document.documentElement.scrollWidth,
            document.querySelector('#canvasShell').clientWidth]""")
        print("viewport", width, metrics, flush=True)
        if metrics[0] > width:
            overflow.append((width, metrics[0]))
        assert page.locator("#canvasShell").bounding_box()["height"] >= 280
        clashes = page.evaluate("""() => {
          const boxes = list => Array.from(document.querySelectorAll(list), el => el.getBoundingClientRect());
          const cards = boxes('#nodeLayer [data-graph-node]');
          const tools = boxes('.topology-canvas-zoombar,.topology-canvas-float-left,.topology-mini-map-card,#edgeLabelSvg .edge-route-label text');
          return cards.filter(a => tools.some(b => b.width && b.height &&
              a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top)).length
        }""")
        assert not clashes, (width, "overlapping tools or edge labels", clashes)
        page.screenshot(path=out / f"canvas-{width}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(350)
    level = page.locator("#zoomLabel")
    before = level.text_content()
    page.locator("#zoomInBtn").click()
    assert level.text_content() != before, before
    page.locator("#canvasQuickFocus").click()
    page.locator("#zoomLockBtn").click()
    assert page.locator("#zoomInBtn").is_disabled()
    page.locator("#zoomLockBtn").click()
    scene = page.locator("#scene")
    transform = scene.evaluate("el => el.style.transform")
    page.locator("#topologyMiniMap").click(position={"x": 12, "y": 15})
    assert scene.evaluate("el => el.style.transform") != transform
    page.locator("#canvasQuickFocus").click()
    card = page.locator("[data-graph-node]").first
    node_id = card.get_attribute("data-graph-node")
    old_pos = card.evaluate("el=>[el.style.left,el.style.top]")
    box = card.bounding_box()
    x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y-34, steps=6)
    page.mouse.up()
    new_pos = card.evaluate("el=>[el.style.left,el.style.top]")
    assert old_pos != new_pos, (old_pos, new_pos)
    page.locator("#canvasQuickUndo").click()
    assert card.evaluate("el=>[el.style.left,el.style.top]") == old_pos
    page.locator("#canvasQuickRedo").click()
    assert card.evaluate("el=>[el.style.left,el.style.top]") == new_pos
    page.locator("#btnValidateTopology").click()
    check_log_tools(page)
    page.locator("#btnClearModeLogs").click()
    assert not page.locator("#modeLog").inner_text().strip()
    with page.expect_response(lambda r: r.url.endswith("/topology/save")) as saved:
        page.locator("#toolSave").click()
    print("save", saved.value.status, saved.value.json().get("message"))
    assert saved.value.ok and saved.value.json()["registry"]["topology_id"] == "default-qa"
    assert saved.value.json()["sync"]["ok"] is False
    page.locator("#modeLog .warn").filter(has_text="拓扑已保存，服务器未同步").first.wait_for()
    from models.db import get_audit_log_from_db
    audit = get_audit_log_from_db(action_filter="ops_platform_topology_save")
    page.locator("#btnClearModeLogs").click()
    assert audit and get_audit_log_from_db(action_filter="ops_platform_topology_save") == audit
    page.reload()
    page.locator("#nodeLayer > *").first.wait_for()
    actual = page.locator(f'[data-graph-node="{node_id}"]').evaluate("el=>[el.style.left,el.style.top]")
    assert actual == new_pos, (actual, new_pos)
    print("drag/undo/redo/save/reload", node_id, old_pos, actual)
    page.wait_for_timeout(350)
    point = page.locator("#edgeSvg .edge").evaluate_all("""paths => {
      for (const path of paths) {
        for (const ratio of [0.3, 0.7, 0.5, 0.15, 0.85]) {
          const p = path.getPointAtLength(path.getTotalLength()*ratio).matrixTransform(path.getScreenCTM());
          if (document.elementFromPoint(p.x,p.y)?.matches('.edge,.edge-hit')) return [p.x,p.y];
        }
      }
    }""")
    assert point, "no selectable link"
    page.mouse.click(*point)
    page.locator("#edgeSvg .edge.sel").first.wait_for()
    assert page.locator("#edgeLabelSvg .edge-remove").count() == 1
    card.click()
    assert not page.locator("#edgeSvg .edge.sel, #edgeLabelSvg .edge-remove").count()
    assert page.locator("#nodeLayer .sel").count() == 1
    assert page.locator("#insNodeId").input_value() == node_id
    page.locator('[data-topology-left-tab="nodes"]').click()
    page.wait_for_timeout(250)
    names = page.locator("#presetQuickBar .quick-name")
    assert names.count() and names.evaluate_all("items => items.every(el => el.scrollWidth <= el.clientWidth)")
    capture_workspace(page, out, "nodes")
    check_node_toolbar(page)
    assert page.locator("#runtimeNodeCount").inner_text() == "（6）"
    assert page.locator(".preset-group-grid").count() == 4
    for width in (1920, 1440, 1280, 1024, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(350)
        metrics = page.locator('[data-left-panel="nodes"]').evaluate(
            "el => [el.clientWidth, el.scrollWidth, document.documentElement.scrollWidth]")
        assert page.evaluate("""() => {
          const shell = document.querySelector('#canvasShell').getBoundingClientRect();
          const rects = selector => Array.from(document.querySelectorAll(selector), el => el.getBoundingClientRect());
          const top = rects('.topology-canvas-zoombar,.topology-canvas-float-left,.topology-mini-map-card,#edgeLabelSvg .edge-route-label text');
          return rects('#nodeLayer [data-graph-node]').every(a =>
            a.left >= shell.left && a.right <= shell.right && a.top >= shell.top && a.bottom <= shell.bottom &&
            !top.some(b => b.width && b.height &&
              a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top));
        }"""), (width, "node mode canvas bounds")
        tools = page.locator(".topology-canvas-float-left")
        assert tools.evaluate("""bar => {
          const rect = bar.getBoundingClientRect();
          const zoom = document.querySelector('.topology-canvas-zoombar').getBoundingClientRect();
          return rect.right < zoom.left &&
            [...bar.querySelectorAll('button,select')].every(item => {
              const r = item.getBoundingClientRect();
              return r.width >= 28 && r.bottom <= rect.bottom && r.right <= rect.right &&
                item.scrollHeight <= item.clientHeight && item.scrollWidth <= item.clientWidth + 1;
            });
        }"""), (width, "toolbar overflow")
        if width in (375, 1440):
            page.locator("#canvasShell").screenshot(path=out / f"node-grid-{width}.png")
        print("node library", width, metrics, flush=True)
        assert metrics[1] <= metrics[0] and metrics[2] <= width
        if width == 1024:
            assert metrics[0] >= 280
    page.set_viewport_size({"width": 1440, "height": 900})
    page.locator('[data-category="业务服务"]').click()
    assert page.locator(".preset-tile").count() == 3
    page.locator(".preset-group-hd").click()
    assert page.locator(".preset-tile").count() == 0
    page.locator(".preset-group-hd").click()
    page.locator("#presetSearch").fill("Ops")
    assert page.locator(".preset-tile").count() == 1
    page.locator("#presetSearch").fill("")
    page.locator('[data-category=""]').first.click()
    row = page.locator("[data-node-open]").nth(1)
    second = row.get_attribute("data-node-open")
    row.click()
    assert page.input_value("#insNodeId") == second
    page.locator("[data-node-probe]").nth(1).click()
    page.locator("#nodeLogModalBody").filter(has_text=second).wait_for()
    page.locator("#btnCloseNodeLogModal").click()
    print("Template group, search, open and probe PASS", flush=True)
    page.locator('[data-topology-left-tab="mode"]').click()
    with page.expect_response(lambda r: r.url.endswith("/topology/workbench-mode")) as mode:
        page.locator('[data-mode-value="run"]').click()
    assert mode.value.ok
    assert all(page.is_disabled("#" + key) for key in ("canvasQuickUndo", "canvasQuickRedo", "canvasViewAlign"))
    page.screenshot(path=out / "run.png")
    with page.expect_response(lambda r: r.url.endswith("/topology/workbench-mode")) as mode:
        page.locator('[data-mode-value="test"]').click()
    assert mode.value.ok
    with page.expect_response(lambda r: r.url.endswith("/topology/workbench-mode")) as mode:
        page.locator(".mode-lock-switch").click()
    assert mode.value.ok
    page.reload()
    page.locator("[data-graph-node]").first.wait_for()
    page.locator('[data-topology-left-tab="mode"]').click()
    assert page.locator("#modeLockSwitch").is_checked()
    assert page.locator('[data-mode-value="edit"]').is_disabled()
    with page.expect_response(lambda r: r.url.endswith("/topology/workbench-mode")) as mode:
        page.locator(".mode-lock-switch").click()
    assert mode.value.ok
    page.wait_for_timeout(250)
    capture_workspace(page, out, "test")
    assert page.is_disabled("#canvasViewAlign")
    assert page.locator("#modeHint").is_visible()
    assert page.locator("#testStartNode").is_visible() and page.is_disabled("#testStartNode")
    page.locator('[name="testScope"][value="segment"]').check()
    assert page.is_enabled("#testStartNode") and page.is_enabled("#testEndNode")
    page.select_option("#testEndNode", page.input_value("#testStartNode"))
    page.locator("#btnTestSmoke").click()
    print("invalid path feedback", page.locator("#testPathHint").evaluate(
        "el => [el.outerHTML, el.getBoundingClientRect().width, getComputedStyle(el).display]"),
        page.locator("#opsToast").inner_text(), flush=True)
    page.locator("#testPathHint").filter(has_text="起点和终点不能相同").wait_for()
    assert page.locator("#opsToast").inner_text() == "起点和终点不能相同"
    page.locator('[name="testScope"][value="full"]').check()
    assert page.is_disabled("#testEndNode")
    page.locator('#btnManageTopologyHeader').click()
    page.locator('#topologyRegistryRows [data-topology-open]').first.wait_for()
    assert "测试环境拓扑" not in page.locator("#topologyRegistryRows").inner_text()
    assert page.is_disabled("#topologyManagerPrev") and page.is_disabled("#topologyManagerNext")
    capture_workspace(page, out, "manager")
    page.locator("#btnCreateTopologyFromModal").click()
    page.locator("#topologyCreateName").fill("新建隔离拓扑")
    with page.expect_response(lambda r: r.url.endswith("/topologies/create")) as created:
        page.locator("#btnSubmitCreateTopology").click()
    assert created.value.ok, created.value.status
    page.wait_for_url("**/*topology_id=topology-*")
    new_id = parse_qs(urlsplit(page.url).query)["topology_id"][0]
    assert page.locator(".ops-topology-app").get_attribute("data-topology-id") == new_id
    page.locator("#nodeLayer").wait_for(state="attached")
    fresh = page.request.get(page.url.split("/admin/")[0] + API + "topology",
                             params={**SCOPE, "topology_id": new_id})
    assert fresh.ok and fresh.json()["topology"]["nodes"] == []
    page.locator('[data-topology-left-tab="nodes"]').click()
    with page.expect_response(lambda r: r.url.endswith("/node/add-from-preset")) as add:
        page.locator('.preset-tile[data-preset-id="gateway_http"] .preset-tile-add').click()
    assert add.value.ok, add.value.text()[:200]
    added = add.value.json()["node"]["id"]
    assert add.value.json()["node"]["topology_id"] == new_id
    assert not add.value.json()["node"]["ops_base_url"]
    page.locator("#modeLog").get_by_text("新增节点成功: " + added, exact=False).first.wait_for()
    page.reload()
    page.locator("[data-graph-node]").first.wait_for()
    assert page.locator("[data-graph-node]").count() == 1
    assert page.locator("[data-graph-node]").first.get_attribute("data-graph-node") == added
    print("Empty diagram -> add preset -> save -> reload PASS", flush=True)
    selector.select_option("default-qa")
    page.wait_for_url("**/*topology_id=default-qa")
    page.locator("#nodeLayer > *").first.wait_for()
    assert selector.input_value() == "default-qa"
    assert not overflow, overflow


def check_log_tools(page):
    page.locator("#btnValidateTopology").evaluate("btn => { for(let i=0; i<52; i++) btn.click() }")
    assert page.locator("#modeLog .mode-log-line").count() > 50
    page.locator("#btnLogSettings").click()
    page.select_option("#logLimit", "50")
    assert page.locator("#modeLog .mode-log-line").count() == 50
    page.keyboard.press("Escape")
    assert page.locator("#logSettings").is_hidden()
    page.locator("#btnLogFullscreen").click()
    assert page.locator(".topology-log-card.is-fullscreen").is_visible()
    with page.expect_download() as download:
        page.locator("#btnExportLogs").click()
    assert download.value.path().read_text(encoding="utf-8") == page.locator("#modeLog").inner_text()
    page.keyboard.press("Escape")
    assert page.locator(".topology-log-card.is-fullscreen").count() == 0
    assert page.locator("#btnLogFullscreen svg").is_visible()
    print("Minimap, retention, fullscreen and exported log content PASS", flush=True)


def check_sample(page, base, out):
    import requests
    from services.ops import topology_registry as registry
    from time import perf_counter

    if page.is_disabled("#toolSave"):
        page.locator('[data-topology-left-tab="mode"]').click()
        with page.expect_response(lambda r: r.url.endswith("/topology/workbench-mode")):
            page.locator('[data-mode-value="edit"]').click()
    card = page.locator("[data-graph-node]").first
    nid = card.get_attribute("data-graph-node")
    password = secrets.token_urlsafe()
    agent = "canvas-monitor"
    previous = registry._load_nodes()
    registry._save_nodes([dict(id=nid, project_id=PROJECT, env=ENV, enabled=True, ops_write_key=password)])
    registry._save_scope_agent_binding("default-qa", nid, agent)

    def send(action, **data):
        res = requests.post(base + API + "agent/" + action, headers={"X-Agent-Token": password},
                            json=dict(node_id=nid, agent_id=agent, device_id="canvas-device", **data), timeout=5)
        assert res.status_code == 200, (action, res.status_code)

    try:
        send("register", **SCOPE)
        card.click()
        page.locator('[data-inspector-tab="monitorPanel"]').click()
        for _ in range(2):
            start = perf_counter()
            assert requests.get(base + "/health", timeout=5).ok
            rtt = round(1000 * (perf_counter() - start), 3)
            send("heartbeat", metrics={"rtt_ms": rtt})
            with page.expect_response(lambda r: "/api/ops-platform/agents?" in r.url) as res:
                page.wait_for_timeout(200)
            data = res.value.json()
            print("sample", rtt, data.get("bindings", {}).get(nid),
                  [(a["agent_id"], a.get("heartbeat_sample")) for a in data["agents"]], flush=True)
            page.locator("#insNodeMonitorBody").get_by_text(f"{rtt:.3f}".rstrip("0").rstrip(".") + " ms", exact=True).wait_for()
        page.screenshot(path=out / "sample.png")
        send("heartbeat")
        page.locator("#insNodeMonitorEmpty").get_by_text("暂无实时采样", exact=True).wait_for()
        assert not page.locator("#insNodeMonitorBody").inner_text()
        print("Live heartbeat and missing sample PASS", flush=True)
    finally:
        registry._save_nodes(previous)
        registry._save_scope_agent_binding("default-qa", nid, "")


def check_access(browser, base, password, *, canvas_ui=True):
    from repositories.admin.users_repo import upsert_user
    canvas = base + f"/admin/projects/{PROJECT}/topologies/canvas?env_key={ENV}&topology_id=default-qa"
    scope = {**SCOPE, "topology_id": "default-qa"}
    tabs = {}
    for name in ("reader", "outside", "editor"):
        upsert_user(name, {"role": "user", "allowed_modules": ["gm_ops", "projects"],
                           "password": hashlib.sha256(password.encode()).hexdigest()})
        tab = browser.new_page()
        tab.set_default_timeout(7000)
        login(tab, base, password, name)
        read = tab.request.get(base + API + "topology", params=scope)
        assert read.status == (403 if name == "outside" else 200), (name, read.status)
        if name != "outside" and canvas_ui:
            tab.goto(canvas, wait_until="domcontentloaded", timeout=20000)
            tab.locator("[data-graph-node]").first.wait_for()
            assert tab.locator("#toolSave").is_disabled()
            tab.locator('[data-topology-left-tab="mode"]').click()
            tab.locator('[data-mode-value="edit"]').click()
            assert tab.locator("#toolSave").is_enabled() == (name == "editor")
            assert tab.locator("#canvasViewAlign").is_enabled() == (name == "editor")
            tab.locator('[data-topology-left-tab="tools"]').click()
            tab.locator('[data-graph-node="game-01"]').click()
            assert tab.locator("#btnSaveNodeTools").is_enabled() == (name == "editor")
            assert tab.locator("#insNodePresetToggle").is_enabled() == (name == "editor")
            assert tab.locator("#insNodeColorPicker").is_enabled() == (name == "editor")
            for selector in ("#btnAddNodeTag", "#btnCopyNode", "#btnDisableNode", "#btnDeleteNodeNodes"):
                assert tab.locator(selector).is_enabled() == (name == "editor"), (name, selector)
        write = tab.request.post(base + API + "topology/workbench-mode",
                                 data={**scope, "workbench_mode": "edit"})
        print(name, "read", read.status, "write", write.status, flush=True)
        assert write.status == (200 if name == "editor" else 403)
        if name != "editor":
            assert tab.request.post(base + API + "cluster/sync", data=scope).status == 403
            assert tab.request.post(base + API + "node/add-from-preset",
                                    data={**scope, "preset_id": "gateway_http"}).status == 403
        tabs[name] = tab
    return tabs


def main(out):
    out.mkdir(exist_ok=True, parents=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root, sync_playwright() as pw:
        password = secrets.token_urlsafe()
        app, db = isolated_site(Path(root), password)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        base = f"http://127.0.0.1:{server.server_port}"
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(6500)
            login(page, base, password)
            if "--concurrent" in sys.argv:
                from topology_concurrency_cases import check_concurrency
                seed_scopes()
                check_concurrency(page, base, out)
                browser.close()
                return
            if "--node-actions" in sys.argv:
                from topology_node_actions import check_node_actions
                seed_scopes()
                check_node_actions(page, base, out)
                browser.close()
                return
            if "--asset" in sys.argv:
                from topology_asset_cases import check_workbench_asset
                check_workbench_asset(page, base, Path(root))
                browser.close()
                return
            if "--actions" in sys.argv:
                from ops_action_cases import check_actions
                seed_scopes()
                check_actions(page, base, out)
                browser.close()
                return
            if "--diagnostics" in sys.argv:
                from ops_diagnostic_cases import check_diagnostics
                seed_scopes()
                check_diagnostics(page, base, out)
                browser.close()
                return
            if "--transport" in sys.argv:
                from topology_transport_cases import check_transport
                seed_scopes()
                check_transport(page, base, out)
                browser.close()
                return
            if "--agent-approval" in sys.argv:
                from agent_approval_cases import check_commands
                seed_scopes()
                check_commands(page, base)
                browser.close()
                return
            if "--queue" in sys.argv:
                from topology_queue_cases import check_queue
                seed_scopes()
                check_queue(page, base, out)
                browser.close()
                return
            if "--sampling" in sys.argv:
                from agent_sampling_cases import check_metrics
                seed_scopes()
                check_metrics(page, base, out)
                browser.close()
                return
            if "--entries" in sys.argv:
                from platform_entry_cases import check_entries
                seed_scopes()
                check_entries(page, base, out)
                browser.close()
                return
            if "--inspector" in sys.argv:
                from topology_inspector_cases import check_inspector
                seed_scopes()
                check_inspector(page, base, out)
                from topology_deployment_cases import check_deployments
                check_deployments(page, browser, base, password, app, out)
                browser.close()
                return
            if "--manager" in sys.argv:
                from topology_manager_cases import check_manager
                seed_scopes()
                check_manager(page, base, out)
                browser.close()
                return
            if "--device" in sys.argv:
                from device_group_cases import check_device_groups
                seed_scopes()
                check_device_groups(page, check_access(browser, base, password, canvas_ui=False), base, out)
                browser.close()
                return
            if "--agent" in sys.argv:
                from agent_scope_cases import check_agent_scope
                seed_scopes()
                check_agent_scope(page, check_access(browser, base, password, canvas_ui=False), base, out)
                browser.close()
                return
            check_links(page, base, out)
            tabs = check_access(browser, base, password)
            from ops_governance_cases import check_governance
            governance = browser.new_page(viewport={"width": 1440, "height": 900})
            login(governance, base, password)
            governance.set_default_timeout(10000)
            check_governance(governance, tabs, base, out)
            from agent_scope_cases import check_agent_scope
            check_agent_scope(governance, tabs, base, out)
            governance.close()
            check_sample(page, base, out)
            browser.close()
        finally:
            server.shutdown()
            server.server_close()
            db.reset_db_connection(close_all=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
