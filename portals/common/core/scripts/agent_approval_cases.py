"""Real approval storage, Agent registration, command paths and lease in the disposable portal."""
import hashlib
import secrets

from playwright.sync_api import expect

from topology_browser_gate import API, SCOPE


def check_commands(page, base):
    from data.approvals import approve_or_reject
    from repositories.admin.users_repo import upsert_user
    from services.ops import topology_registry as registry
    from services.ops.storage import _load_agent_jobs

    aid, nid = "command-agent", "game-01"
    agent = dict(SCOPE, agent_id=aid, node_id=nid, host_name="127.0.0.1", device_id="command-host")
    service = dict(service_id=nid, node_id=nid, service_port=41201, status="STOPPED", run_state="STOPPED")
    key = secrets.token_urlsafe()
    registry._save_nodes([dict(id=nid, env=SCOPE["env_key"], project_id=SCOPE["project_id"],
                               enabled=True, ops_write_key=key)])
    registry._save_scope_agent_binding("default-qa", nid, aid)
    registry._save_scope_service_binding("default-qa", nid, nid)
    api = base + API
    upsert_user("command-review", {"role": "admin", "password": hashlib.sha256(secrets.token_bytes()).hexdigest()})

    def send(path, body, expected=200):
        headers = {"X-Agent-Token": key} if path.startswith("agent/") else {}
        res = page.request.post(api + path, data=body, headers=headers, timeout=25000)
        assert res.status == expected, (path, res.status, res.text()[:150])
        return res.json()

    send("agent/register", agent)
    send("agent/heartbeat", dict(agent, services=[service]))
    restart = "agents/restart"
    service_path = "services/action"
    start = dict(agent, action="start", service_id=nid)
    from concurrent.futures import ThreadPoolExecutor
    import requests

    cookies = {c["name"]: c["value"] for c in page.context.cookies(base)}

    def request_restart(_):
        result = requests.post(api + restart, json=agent, cookies=cookies, timeout=25)
        assert result.status_code == 412
        return result.json()["approval_id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, other = pool.map(request_restart, range(2))
    assert first == other
    print("Concurrent requests reuse exactly one pending approval PASS", flush=True)
    assert send(restart, agent, 412)["approval_id"] == first
    hidden = send(restart, dict(agent, launch_visible_console=False), 412)["approval_id"]
    assert hidden != first
    assert approve_or_reject(first, "command-review", "reject")[0]
    pending = send(restart, agent, 412)["approval_id"]
    service_approval = send(service_path, start, 412)["approval_id"]
    assert len({service_approval, pending, hidden, first}) == 4
    assert not _load_agent_jobs() and not send("agent/pull", agent)["jobs"]
    print("Rejected, repeated, different console and service targets isolated, zero jobs PASS", flush=True)

    path = base + "/admin/projects/canvasqa/"
    page.goto(path + "agents?env_key=development", wait_until="domcontentloaded", timeout=30000)
    selector = page.locator(f'[data-select-row="{aid}"]').first
    selector.click(timeout=15000)
    button = page.locator("#btnBatchRestart")
    dialog = page.locator(".p7-confirm")
    button.click()
    expect(dialog).to_contain_text("Agent 进程")
    expect(dialog).to_contain_text(aid)
    dialog.get_by_role("button", name="取消").click()
    expect(dialog).to_have_count(0)
    assert not _load_agent_jobs()
    button.click()
    with page.expect_response(api + restart) as blocked:
        dialog.get_by_role("button", name="重启").click()
    assert blocked.value.status == 412
    expect(page.locator("#agentControlToast.is-warn")).to_contain_text(pending)
    assert not _load_agent_jobs()
    assert approve_or_reject(pending, "command-review", "approve")[0]
    assert send(restart, dict(agent, launch_visible_console=False), 412)["approval_id"] == hidden

    page.goto(path + "agent-detail?env_key=development&agent_id=" + aid + "&tab=services",
              wait_until="domcontentloaded", timeout=30000)

    def submit(selector, endpoint):
        page.locator(selector).first.click(timeout=15000)
        with page.expect_response(api + endpoint, timeout=15000) as request:
            page.click("#serviceConfirmSubmit")
        return request.value

    res = submit("#detailRestartBtn", restart)
    assert res.ok and res.json()["job_id"], res.text()[:150]
    job, = send("agent/pull", agent)["jobs"]
    assert job["job_id"] == res.json()["job_id"] and job["payload"]["restart_current_agent"]
    assert not job["payload"]["desired_service_id"] and job["payload"]["launch_visible_console"]
    assert send(restart, agent, 412)["approval_id"] != pending
    print("Batch cancel and approval, detail retry, exact Agent lease and no replay PASS", flush=True)
    selector = f'#tab-services [data-service-id="{nid}"][data-service-action="start"]'
    res = submit(selector, service_path)
    assert res.status == 412 and res.json()["approval_id"] == service_approval
    expect(page.locator("#detailFlash.is-warn")).to_contain_text(service_approval)
    assert len(_load_agent_jobs()) == 1
    assert approve_or_reject(service_approval, "command-review", "approve")[0]
    res = submit(selector, service_path)
    assert res.ok and res.json()["job_id"], res.text()[:150]
    expect(page.locator("#detailFlash")).to_contain_text("已入队")
    expect(page.locator(selector).first).to_be_enabled()
    row = next(j for j in _load_agent_jobs() if j["job_id"] == res.json()["job_id"])
    assert row["approval_id"] == service_approval and row["approved"] and row["status"] == "PENDING"
    assert row["payload"]["desired_service_id"] == nid and row["payload"]["desired_agent_id"] == aid
    print("Service held before approval, queued without invented probe success PASS", flush=True)
