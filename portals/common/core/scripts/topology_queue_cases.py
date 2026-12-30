"""Exercise persisted queue transitions with no listener on the bound service port."""
from contextlib import closing
import secrets
import socket
from urllib.parse import urlencode

import requests
from playwright.sync_api import expect


def check_queue(page, base, out):
    from services.ops import topology_registry as registry
    from services.ops.storage import _now_iso, _upsert_runtime_run
    from topology_browser_gate import API, PROJECT, SCOPE

    nid, tid, agent_id = "game-01", "default-qa", "queue-test"
    scope = dict(SCOPE, topology_id=tid)
    key = secrets.token_urlsafe()
    registry._save_nodes([dict(id=nid, env=SCOPE["env_key"], project_id=PROJECT, enabled=True, ops_write_key=key)])
    registry._save_scope_agent_binding(tid, nid, agent_id)
    registry._save_scope_service_binding(tid, nid, nid)
    with closing(socket.socket()) as port:
        port.bind(("127.0.0.1", 0))
        agent = dict(SCOPE, agent_id=agent_id, node_id=nid, device_id=agent_id, host_name="127.0.0.1")
        for verb in ("register", "heartbeat"):
            if verb == "heartbeat":
                agent["services"] = [dict(service_id=nid, service_port=port.getsockname()[1],
                                          status="STOPPED", run_state="STOPPED")]
            result = requests.post(base + API + "agent/" + verb, headers={"X-Agent-Token": key}, json=agent, timeout=10)
            assert result.ok, result.status_code

        result = page.request.post(base + API + "topology/workbench-mode", data=dict(scope, workbench_mode="run"))
        assert result.ok, result.status
        run_id = "stop-queued-qa"
        run = dict(scope, run_id=run_id, managed=True, op="stop", status="running", logs=[], created_at=_now_iso())

        def set_status(value):
            run.update(status="failed" if value == "FAILED" else "running",
                       updated_at=_now_iso(), items=[dict(node_id=nid, status=value, seq=1)])
            _upsert_runtime_run(run)

        mixed = [
            dict(node_id="held", status="FAILED", approval_id="approval-before-dispatch"),
            dict(node_id="after", status="FAILED", approval_id="used", job_id="sent"),
            dict(node_id="timeout", status="TIMEOUT"),
            dict(node_id="skip", status="SKIPPED"),
        ]
        _upsert_runtime_run(dict(run, run_id="mixed-failure", status="failed", items=mixed))
        check = page.request.get(base + API + "runtime/flow-status", params=dict(scope, run_id="mixed-failure"))
        assert check.ok
        counts = check.json()
        assert counts["approval_ids"] == ["approval-before-dispatch"]
        assert counts["execution_failed"] == 2 and counts["failed"] == 3 and counts["warn"] == 1
        print("Pre-dispatch approval, sent failure, timeout and skipped counted separately PASS", flush=True)

        set_status("PENDING")
        storage_key = "ops_topology_runtime_v1:" + urlencode(scope)
        page.evaluate("([key,runId]) => localStorage.setItem(key, JSON.stringify({runId, requestedOp:'stop'}))",
                      [storage_key, run_id])
        canvas = base + f"/admin/projects/{PROJECT}/topologies/canvas?" + urlencode(scope)
        with page.expect_response(lambda r: "/runtime/flow-status?" in r.url, timeout=35000) as first:
            page.goto(canvas, wait_until="domcontentloaded", timeout=30000)
        assert first.value.ok, first.value.status
        card = page.locator(f'[data-graph-node="{nid}"]')
        for value, label, tone in (("PENDING", "待停止", "pending"), ("RUNNING", "停止中", "busy"),
                                   ("FAILED", "停止失败", "error")):
            if value != "PENDING":
                set_status(value)
            # Observe the transient task and the actual probe in the same animation frame.
            page.wait_for_function("""([nid, label, tone]) => {
              const card = document.querySelector('[data-graph-node="' + nid + '"]');
              const chip = card?.querySelector('.node-queue');
              return chip?.textContent.trim() === label && chip.dataset.tone === tone &&
                chip.scrollWidth <= chip.clientWidth + 1 &&
                card.querySelector('.node-probe')?.textContent.trim() === '已停止' &&
                !card.querySelector('.status-ok') && !card.classList.contains('live-running');
            }""", arg=[nid, label, tone], timeout=10000)
            print("Offline service stays stopped", value, label, tone, flush=True)
            page.screenshot(path=out / f"queue-{value}.png")
        expect(card.locator(".node-queue")).to_have_count(0, timeout=6000)
        expect(card.locator(".node-probe")).to_have_text("已停止")
        print("Failure replay never turned a closed listener green PASS", flush=True)

        # A failed connection alone does not establish that the service process stopped.
        for run_state, label in (("RUNNING", "探测失败"), ("STOPPED", "已停止")):
            agent["services"][0].update(run_state=run_state, status=run_state, probe_status="FAIL")
            response = requests.post(base + API + "agent/heartbeat", headers={"X-Agent-Token": key},
                                     json=agent, timeout=10)
            assert response.ok
            live = page.request.get(base + API + "agents", params=dict(scope, live=1))
            assert live.ok
            row = next(a for a in live.json()["agents"] if a["agent_id"] == agent_id)
            service = next(s for s in row["services"] if s["service_id"] == nid)
            print("Live endpoint", service["run_state"], service["probe_status"], flush=True)
            assert service["run_state"] == run_state and service["probe_status"] == "FAIL"
            expect(card.locator(".node-probe")).to_have_text(label, timeout=12000)
            if run_state == "RUNNING":
                expect(page.locator("#runtimeStatusPill")).not_to_have_text("已停止")
            assert not card.locator(".status-ok").count()
            print("Heartbeat", run_state, "probe FAIL", label, flush=True)
