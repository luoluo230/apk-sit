"""Render the five-node transport case in the disposable P7 project."""
from urllib.parse import urlsplit


def check_transport(page, base, out):
    from services.ops import topology_registry as registry
    from topology_browser_gate import API, ENV, PROJECT, SCOPE, capture_workspace, check_incoming_paths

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
    dev = page.context.new_cdp_session(page)
    validations = []
    dev.send("Network.enable")
    dev.on("Network.responseReceivedExtraInfo", lambda item: validations.append(item["headers"])
           if item.get("statusCode") == 304 else None)
    with page.expect_response(lambda item: urlsplit(item.url).path == "/ops-assets/workbench.js") as bundle:
        page.goto(url)
    loaded = bundle.value
    assert loaded.headers["content-encoding"] == "gzip" and loaded.headers.get("etag")
    page.locator('[data-graph-node="game-01"]').click()
    page.locator("#insNodeEndpointsBasic").wait_for()
    assert page.input_value("#insNodeEndpointsBasic") == endpoint, page.input_value("#insNodeEndpointsBasic")
    assert page.locator("#edgeSvg path.edge").count() == page.locator("[data-graph-node]").count() == 5
    page.locator('[data-graph-node="game-01"] .node-add-btn').evaluate("btn => btn.scrollIntoView({block:'start',inline:'start'})")
    offset = page.locator("#canvasShell").evaluate("el => [el.scrollLeft, el.scrollTop]")
    assert offset == [0, 0], offset
    print("Native focus scroll leaves canvas origin stable", offset, flush=True)
    check_edits(page, base + API, scope, out)
    check_incoming_paths(page)
    check_minimap(page)
    page.mouse.move(2, 2)
    page.screenshot(path=out / "compact.png")
    page.click("#spacingToggle")
    slider = page.locator("#layoutRowGapRange")
    assert slider.input_value() == "128", slider.input_value()
    slider.press("End")
    page.wait_for_function("""() => {
      const top = id => parseInt(document.querySelector('[data-graph-node="'+id+'"]').style.top);
      return top('ops-01') - top('auth-01') === 240;
    }""")
    page.keyboard.press("Escape")
    with page.expect_response(base + API + "topology/save") as saved:
        page.click("#toolSave")
    assert saved.value.ok
    page.reload()
    page.locator('[data-graph-node="game-01"]').click()
    assert slider.input_value() == "240"
    assert any(headers.get("ETag", headers.get("etag")) == loaded.headers["etag"] for headers in validations)
    dev.detach()
    print("Chrome used gzip then revalidated the same workbench with HTTP 304 PASS", flush=True)
    page.mouse.move(2, 2)
    print("Compact and expanded layouts persisted on reload PASS", flush=True)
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
        assert all(row[2] <= 1 for row in info), info
        check_incoming_paths(page)
    page.click("#btnManageTopologyHeader")
    page.locator("#topologyRegistryRows [data-topology-open]").first.wait_for()
    capture_workspace(page, out, "manager")
    print("Five servers, five paths, editable loopback endpoint, no prefilled status or log PASS", flush=True)


def check_edits(page, api, scope, out):
    from playwright.sync_api import expect

    def select(name):
        path = page.locator("#edge-path-edge-" + name)
        probe = path.evaluate("""el => {
          const shell = document.getElementById("canvasShell");
          const misses = [];
          for (const ratio of [.8, .75, .6, .3, .15, .9, .4]) {
            const p = el.getPointAtLength(el.getTotalLength() * ratio).matrixTransform(el.getScreenCTM());
            const x = Math.round(p.x), y = Math.round(p.y);
            const target = document.elementFromPoint(x,y);
            if (target === el || target === el.previousElementSibling) return {point:[x,y]};
            misses.push([x,y,target?.tagName,target?.id,target?.getAttribute('class')]);
          }
          return {misses,scroll:[shell.scrollLeft,shell.scrollTop],shell:shell.getBoundingClientRect().toJSON(),
                  view:document.getElementById("scene").style.transform,d:el.getAttribute('d')};
        }""")
        assert probe.get("point"), (name, probe)
        page.mouse.click(*probe["point"])
        expect(page.locator("#edgeSvg path.edge.sel")).to_have_id("edge-path-edge-" + name)
        button = page.locator("#edgeLabelSvg .edge-remove")
        expect(button).to_be_visible()
        misses = button.evaluate("""el => {
          const b = el.getBoundingClientRect();
          const blocked = [];
          for (const [dx,dy] of [[0,0],[.16,0],[-.16,0],[0,.16],[0,-.16]]) {
            const x = b.x + b.width * (.5+dx), y = b.y + b.height * (.5+dy);
            const target = document.elementFromPoint(x,y);
            if (!el.contains(target)) blocked.push([x,y,target?.tagName,target?.id,target?.getAttribute("class")]);
          }
          return blocked;
        }""")
        assert not misses, (name, misses)
        return button

    def remove(name, code):
        button = select(name)
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_response(api + "topology/structured/delete-edge") as response:
            button.click()
        assert response.value.status == code, (name, response.value.status, response.value.json().get("message"))
        return response.value.json()

    def count():
        return len(page.request.get(api + "topologies/detail", params=scope).json()["topology"]["edges"])

    select("auth-game")
    held = page.evaluate_handle("""() => {
        const path = document.querySelector("#edge-path-edge-auth-game");
        return [path.previousElementSibling, path, document.querySelector("#edgeLabelSvg .edge-remove")];
    }""")
    select("auth-game")
    stable = held.evaluate("parts => parts.map(el => el.isConnected && el.getBoundingClientRect().width > 0)")
    held.dispose()
    print("Edge hit, stroke and deletion control retained on redraw", stable, flush=True)
    assert all(stable), stable
    page.screenshot(path=out / "link-selected.png")
    blocked = remove("game-tcp", 409)
    assert blocked["error"] == "edge_delete_blocked" and count() == 5
    assert remove("ops-game", 200)["ok"] and count() == 4
    expect(page.locator("#edgeSvg path.edge")).to_have_count(4)
    page.click("#canvasQuickUndo")
    expect(page.locator("#edgeSvg path.edge")).to_have_count(5)
    with page.expect_response(api + "topology/save") as saved:
        page.click("#toolSave")
    assert saved.value.ok and count() == 5
    page.reload()
    expect(page.locator("#edgeSvg path.edge")).to_have_count(5)
    page.locator('[data-graph-node="game-01"]').click()
    print("Both incoming links selectable, critical edge 409, alternate removed 5->4 and restored 4->5 PASS", flush=True)


def check_minimap(page):
    canvas = page.locator("#topologyMiniMap")
    # Find the center of the selected purple node from the rendered miniature itself.
    point = canvas.evaluate("""el => {
      const w = el.width, h = el.height;
      const pixels = el.getContext("2d").getImageData(0,0,w,h).data;
      const xs = [], ys = [];
      for(let i=0;i<pixels.length;i+=4){
        const [r,g,b] = pixels.subarray(i,i+3);
        if(b > 155 && r > g + 25 && b > r + 40){
          xs.push(i/4%w); ys.push(Math.floor(i/4/w));
        }
      }
      if (!xs.length) return null;
      const middle = a => (Math.min(...a)+Math.max(...a)+1)/2;
      return {x: middle(xs)*el.clientWidth/w, y: middle(ys)*el.clientHeight/h};
    }""")
    assert point
    canvas.click(position=point)
    delta = page.locator('[data-graph-node="game-01"]').evaluate("""el => {
      const node = el.getBoundingClientRect();
      const shell = document.getElementById("canvasShell").getBoundingClientRect();
      return [node.x+node.width/2-shell.x-shell.width/2, node.y+node.height/2-shell.y-shell.height/2];
    }""")
    print("Minimap rendered selection center error in CSS pixels", delta, flush=True)
    assert max(map(abs, delta)) < 10
    page.click("#canvasQuickFocus")
