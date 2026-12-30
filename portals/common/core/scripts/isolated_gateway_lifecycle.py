"""Verify the canvas controls using a real portal-owned gateway and loopback dependencies."""
import time
import json
from pathlib import Path

from gameserver_cluster_gate import probe


def check_lifecycle(page, base, pid, env, tid, node, cluster, agent=None):
    from services.ops import local_processes as owned
    from services.ops.storage import _find_runtime_run

    scope = dict(project_id=pid, env_key=env, topology_id=tid)
    endpoint = base + "/api/ops-platform/runtime/"
    service_id = node["ServerId"]
    observed = []
    guarded = set()

    def observe(response):
        if response.url.startswith(endpoint + "flow-status?"):
            observed.append((time.monotonic(), response))

    def toggle(action, approved=False):
        if approved and action == "start":
            page.route("**/runtime/flow-status?*", lambda route: route.abort(), times=1)
        observed.clear()
        with page.expect_response(lambda r: r.url == endpoint + "flow-control", timeout=30000) as hit:
            page.locator("#btnRun" + action.title() + "All").click()
        body = hit.value.json()
        assert hit.value.ok, (action, body.get("error"))
        run_id = body["run_id"]
        print("Gateway", action, run_id, flush=True)
        if approved and (_find_runtime_run(run_id) or {}).get("status") == "running":
            attempt = page.request.post(base + "/api/ops-platform/topology/workbench-mode",
                                        data=dict(scope, workbench_mode="edit", workbench_locked_mode=""))
            print("During", action, run_id, "switch to edit", attempt.status, attempt.json().get("error"), flush=True)
            assert attempt.status == 409 and attempt.json().get("run_id") == run_id
            for path in ("node/disable", "node/delete", "node/bind-agent"):
                rejected = page.request.post(base + "/api/ops-platform/topology/" + path,
                                             data=dict(scope, node_id=service_id))
                assert rejected.status == 409 and rejected.json().get("run_id") == run_id, (path, rejected.text()[:140])
            guarded.add(action)
            print("In-flight edit, disable, delete and binding blocked", action, run_id, flush=True)
        if approved and action == "start":
            page.locator("#runtimeStatusPill").filter(has_text="跟踪中断").wait_for(timeout=6000)
            assert page.locator(".node-status-line.status-ok").count() == 0
            print("Flow status disconnected, awaiting retry for", run_id, flush=True)
        deadline = time.monotonic() + 145
        read = 0
        while time.monotonic() < deadline:
            page.wait_for_timeout(250)
            if observed and time.monotonic() - observed[-1][0] > 20:
                print("Polling stalled", page.locator("#runtimeStatusPill").text_content(), flush=True)
                break
            while read < len(observed):
                when, res = observed[read]
                read += 1
                status = res.json()
                assert res.ok, (res.status, status.get("error"))
                if status.get("run_id") != run_id:
                    continue
                assert all(status[k] == v for k, v in scope.items())
                print(action, round(when - observed[0][0], 2), status["status"], status["done"], flush=True)
                if status["status"] == "failed":
                    messages = [row["message"][:180] for row in status["logs"][-5:]]
                    if agent and not approved and status["approval_ids"]:
                        from online_agent_gate import approve
                        pending, = status["approval_ids"]
                        item, = status["items"]
                        assert item["approval_id"] == pending and not item.get("job_id")
                        assert status["execution_failed"] == 0 and status["failed"] == 1
                        assert not any(row["level"] == "error" for row in status["logs"]), messages
                        notice = page.locator("#runtimeApprovalNotice").filter(has_text=pending)
                        notice.wait_for(timeout=8000)
                        assert "审批通过后请重新" in notice.inner_text()
                        assert page.locator("#runtimeFailedCount").text_content() == "0"
                        assert page.locator("#runtimeWarnCount").text_content() == "1"
                        page.locator(".node-queue").filter(has_text="待审批").first.wait_for(timeout=5000)
                        if action == "stop":
                            from online_agent_gate import verify_result
                            verify_result(agent, "restart", service_id)
                            # Require a fresh successful handshake while the stop remains unapproved.
                            for attempt in range(6):
                                if probe({"gateway": cluster["gateway"]})["gateway_ws"]:
                                    break
                                page.wait_for_timeout(2000)
                            else:
                                raise AssertionError("Gateway unreachable before approval")
                            page.locator(".node-probe").filter(has_text="运行中").first.wait_for(timeout=15000)
                            print("Live PID and handshake while stop awaits approval PASS", attempt + 1, flush=True)
                        print("Approval held before dispatch, UI warning without failure", action, flush=True)
                        approve(page, base, pending, action)
                        return toggle(action, approved=True)
                    raise AssertionError(messages)
                if status["status"] != "success":
                    card = page.locator(f'[data-graph-node="{service_id}"]')
                    # A heartbeat can redraw the queue between two browser calls.
                    values = card.evaluate("""el => {
                        const chip = el.querySelector(".node-queue");
                        if (!chip) return null;
                        const line = el.querySelector(".node-status-line");
                        return [el.querySelector(".node-probe").innerText, chip.innerText,
                                line.classList.contains("status-ok"), chip.scrollWidth - chip.clientWidth];
                    }""")
                    if values:
                        print("Probe and queue", action, values, flush=True)
                        assert values[1] == "待审批" or ("停止" if action == "stop" else "启动") in values[1]
                        assert values[2] == (values[0] == "运行中") and values[3] <= 1
                    continue
                assert not status["approval_ids"] and not status["execution_failed"]
                page.locator("#runtimeApprovalNotice").wait_for(state="hidden", timeout=5000)
                assert status["done"] == status["success"] == status["total"] == 1
                assert status["items"][0]["node_id"] == service_id
                active = page.request.get(endpoint + "active", params=scope).json()
                expected = action == "start"
                if active["active"] != expected:
                    from services.ops import helpers, runtime_readiness
                    from services.business_test_catalog import resolve_gateway_endpoint
                    graph = runtime_readiness.topology_nodes(pid, env, tid)
                    bindings = helpers._load_scope_agent_bindings(tid)
                    registry = helpers._load_agent_registry_v2()
                    print("Gateway diagnostics", cluster["gateway"], probe({"gateway": cluster["gateway"]})["gateway_ws"],
                          resolve_gateway_endpoint({"nodes": graph})["port"], bindings,
                          [(a, v.get("project_id"), v.get("stale")) for a, v in registry.items()],
                          [(n.get("id"), n.get("env"), n.get("project_id")) for n in graph], flush=True)
                assert active["active"] == expected, active
                if probe({"gateway": cluster["gateway"]})["gateway_ws"] != expected:
                    from services.ops import runtime_orchestrator as runtime
                    port, path = cluster["gateway"]
                    raise AssertionError((action, "gateway_ws", runtime._ws_handshake_probe("127.0.0.1", port, path)))
                if agent:
                    from online_agent_gate import verify_result
                    assert not owned.owned_pid(service_id, scope)
                    assert verify_result(agent, action, service_id) == status["items"][0]["job_id"]
                else:
                    assert bool(owned.owned_pid(service_id, scope)) == expected
                return
        raise AssertionError((run_id, (_find_runtime_run(run_id) or {}).get("status"), read))

    page.on("response", observe)
    try:
        assert not probe({"gateway": cluster["gateway"]})["gateway_ws"]
        page.locator('[data-topology-left-tab="mode"]').click()
        with page.expect_response(lambda r: r.url.endswith("/topology/workbench-mode")) as mode:
            page.locator('[data-mode-value="run"]').click()
        assert mode.value.ok
        toggle("start")
        if agent:
            res = page.request.get(base + "/api/ops-platform/agents", params={**scope, "live": 1})
            assert res.ok
            agents = res.json()["agents"]
            assert any(s["service_id"] == service_id and s["probe_status"] == "PASS" and
                       int(s["service_port"]) == cluster["gateway"][0] for a in agents for s in a["services"])
            for row in agents:
                print("Live service probes", row.get("agent_id"), [(s.get("service_id"), s.get("service_port"),
                      s.get("probe_status")) for s in row["services"]], flush=True)
        page.locator("#runtimeSuccessCount").get_by_text("1", exact=True).wait_for()
        if agent:
            page.locator("#modeLog").get_by_text("已恢复编排跟踪", exact=False).first.wait_for()
            print("Same approved run resumed automatically PASS", flush=True)
        page.locator("#runtimeStatusPill").filter(has_text="运行中").wait_for(timeout=15000)
        page.locator(".node-status-line").filter(has_text="运行中").wait_for()
        agent_url = "**/api/ops-platform/agents?*"
        page.route(agent_url, lambda route: route.abort())
        page.locator("#runtimeStatusPill").filter(has_text="探活中断").wait_for()
        page.unroute(agent_url)
        page.locator("#runtimeStatusPill").filter(has_text="运行中").wait_for()
        assert probe({"gateway": cluster["gateway"]})["gateway_ws"]
        print("Gateway UI running, interrupted, recovered PASS", flush=True)
        if agent:
            from online_agent_gate import restart_from_inspector
            restart_from_inspector(page, base, agent, service_id, scope, cluster)
            page.locator('[data-topology-left-tab="mode"]').click()
        toggle("stop")
        page.locator("#runtimeStatusPill").filter(has_text="已停止").wait_for(timeout=15000)
        page.locator(".node-probe").filter(has_text="已停止").first.wait_for()
        assert not page.locator(".node-queue, .node-status-line.status-ok").count()
        print("Agent-owned Gateway lifecycle PASS" if agent else "Portal-owned Gateway lifecycle PASS", flush=True)
        if agent:
            assert guarded == {"start", "stop"}, guarded
        page.locator('[data-topology-left-tab="mode"]').click()
        with page.expect_response("**/topology/workbench-mode") as switched:
            page.locator('[data-mode-value="edit"]').click()
        assert switched.value.ok, switched.value.text()[:140]
        page.locator('[data-topology-left-tab="nodes"]').click()
        page.locator(f'[data-graph-node="{service_id}"]').click()
        page.fill("#insNodeName", "停服后编辑回读")
        with page.expect_response("**/topology/node/update*") as saved:
            page.click("#btnSaveNode")
        assert saved.value.ok, saved.value.text()[:140]
        current = page.request.get(base + "/api/ops-platform/topology", params=scope).json()["topology"]
        assert current["nodes"][0]["name"] == "停服后编辑回读"
        print("After stop edit, save and scoped readback PASS", flush=True)
        verify_import(page, base, pid, env, tid, service_id)
    finally:
        if owned.owned_pid(service_id, scope):
            owned.stop(service_id, scope)


def verify_import(page, base, pid, env, tid, service_id):
    from services.ops import topology_registry as registry
    from services.ops.cluster_importer import CLUSTER_JSON_PATH

    url = base + "/api/ops-platform/cluster/sync"
    path = Path(CLUSTER_JSON_PATH)
    original = path.read_bytes()
    before = registry._load_topology_contents()
    assert len(before[tid]["nodes"]) == 1
    try:
        doc = json.loads(original)
        for row in doc["Servers"]:
            row["Metadata"].update(ProjectId=pid, EnvKey=env, TopologyId=tid)
        path.write_text(json.dumps(doc), encoding="utf-8")
        rejected = page.request.post(url, data={"project_id": "another-project"})
        assert rejected.status == 409, rejected.status
        assert registry._load_topology_contents() == before
        result = page.request.post(url, data={"project_id": pid})
        assert result.ok, (result.status, result.text()[:200])
        assert result.json()["sync"]["topology"]["topology_id"] == tid
        after = registry._load_topology_contents()
        assert all(after[k] == v for k, v in before.items() if k != tid)
        assert service_id in {n["id"] for n in after[tid]["nodes"]}
        assert len(after[tid]["nodes"]) == len(doc["Servers"])
        assert all(n["env"] == env for n in after[tid]["nodes"])
        print("Scoped cluster import and foreign project rejection PASS", flush=True)
    finally:
        path.write_bytes(original)
