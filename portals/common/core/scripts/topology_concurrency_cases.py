"""Competing workbench saves against the disposable HTTP server."""


def check_concurrency(page, base, out):
    from playwright.sync_api import expect
    from topology_browser_gate import API, ENV, PROJECT, SCOPE

    url = base + f"/admin/projects/{PROJECT}/topologies/canvas?env_key={ENV}&topology_id=default-qa"
    api = base + API + "topology"
    scope = dict(SCOPE, topology_id="default-qa")

    def read(tid="default-qa"):
        result = page.request.get(api, params=dict(scope, topology_id=tid))
        assert result.ok
        return result.json()["topology"]

    def edit(tab, title):
        tab.goto(url)
        tab.locator('[data-topology-left-tab="nodes"]').click()
        tab.locator('[data-graph-node="game-01"]').click()
        tab.fill("#insNodeName", title)

    other = page.context.browser.new_page(storage_state=page.context.storage_state(), viewport={"width": 1440, "height": 900})
    other.set_default_timeout(7000)
    try:
        edit(page, "甲窗口")
        edit(other, "乙窗口草稿")
        before = read()
        with page.expect_response(api + "/node/update*") as ok:
            page.click("#btnSaveNode")
        assert ok.value.ok
        with other.expect_response(api + "/node/update*") as stale:
            other.click("#btnSaveNode")
        expect(other.locator("#opsToast")).to_contain_text("拓扑已更新")
        other.screenshot(path=out / "conflict.png")
        current = read()
        name = next(n["name"] for n in current["nodes"] if n["id"] == "game-01")
        print("Old browser tab", stale.value.status, "persisted", name, flush=True)
        stale_graph = other.request.post(api + "/save", data=dict(scope, topology=before))
        print("Old graph", stale_graph.status, flush=True)
        expected = before["meta"]["updated_at"]
        for operation, data in [
            ("node/clone", {"node_id": "game-01"}), ("node/delete", {"node_id": "game-01"}),
            ("node/disable", {"node_id": "game-01"}), ("node/bind-agent", {"node_id": "game-01"}),
            ("auto-bind-agents", {}), ("apply-blueprint", {"blueprint_id": "stale"}),
            ("edge/upsert", {"from": "game-01", "to": "auth-01"}),
        ]:
            reply = other.request.post(api + "/" + operation, data=dict(scope, expected_revision=expected, **data))
            assert reply.status == 409 and reply.json()["error"] == "topology_changed", (operation, reply.status)
        print("Seven stale node, edge, binding and blueprint writes rejected PASS", flush=True)
        for supplied in ({}, {"expected_revision": None}, {"expected_revision": False}):
            reply = other.request.post(api + "/node/update", data=dict(
                scope, node_id="game-01", patch={"name": "无版本写入"}, **supplied))
            assert reply.status == 409 and reply.json()["error"] == "topology_changed"
        unversioned = dict(current, meta={})
        reply = other.request.post(api + "/save", data=dict(scope, topology=unversioned))
        assert reply.status == 409 and reply.json()["error"] == "topology_changed"
        print("Missing, null, boolean and unversioned graph writes rejected PASS", flush=True)
        last = read()
        responses = page.evaluate("""async ({api,scope,revision})=>Promise.all(Array.from({length:8}, async (_,i)=>{
            const r=await fetch(api+"/node/update",{method:"POST",headers:{"Content-Type":"application/json"},
                body:JSON.stringify({...scope,node_id:"game-01",expected_revision:revision,patch:{name:"并发"+i}})});
            return [r.status,(await r.json()).error||""];
        }))""", dict(api=api, scope=scope, revision=last["meta"]["updated_at"]))
        title = next(n["name"] for n in read()["nodes"] if n["id"] == "game-01")
        print("Parallel writes", responses, "persisted", title, flush=True)
        assert responses.count([200, ""]) == 1 and responses.count([409, "topology_changed"]) == 7
        assert title == "并发" + str(responses.index([200, ""]))
        assert stale.value.status == stale_graph.status == 409 and name == "甲窗口" and last == current
        expect(other.locator("#insNodeName")).to_have_value("乙窗口草稿")
    finally:
        other.close()

def check_workers(sessions, project):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    sites = [(c, url.split("/api/projects/")[0] + "/api/ops-platform/topology") for c, url in sessions]

    def scope(suffix):
        return dict(project_id=project, env_key="development", topology_id=project + "-" + suffix)

    def read(which, suffix):
        client, url = sites[which]
        r = client.get(url, params=scope(suffix), timeout=12)
        assert r.ok, r.text[:120]
        graph = r.json()["topology"]
        name = next(n["name"] for n in graph["nodes"] if n["id"] == "game-01")
        return graph["meta"]["updated_at"], name

    def race(pool, suffixes, trial):
        barrier = Barrier(2)
        def submit(which):
            suffix = suffixes[which]
            revision, _ = read(which, suffix)
            client, url = sites[which]
            barrier.wait(12)
            result = client.post(url + "/node/update", timeout=20, json=dict(
                scope(suffix), expected_revision=revision, node_id="game-01",
                patch={"name": f"worker-{which}-{trial}-{suffix}"}))
            assert result.ok or (result.status_code == 409 and result.json()["error"] == "topology_changed"), result.text[:150]
            return result.status_code

        codes = list(pool.map(submit, range(2)))
        assert sorted(codes) == ([200, 409] if suffixes[0] == suffixes[1] else [200, 200]), codes
        for which, status in enumerate(codes):
            if status == 200:
                suffix = suffixes[which]
                actual = read(1 - which, suffix)
                assert actual[1] == f"worker-{which}-{trial}-{suffix}", actual
                assert actual == read(which, suffix)

    with ThreadPoolExecutor(max_workers=2) as pool:
        for trial in range(5):
            race(pool, "aa", trial)
            race(pool, "ab", trial)
    print("Two HTTP workers: five conflicting pairs, five independent pairs, cross-worker readback PASS", flush=True)
