"""Use an actual MA ServerAgent process on this machine with a private project and ephemeral ports."""
import json
from pathlib import Path
import time

import psutil

from isolated_gameserver_gate import allocate, spawn, wait_port

AGENT = "online-local-agent"


def register(stack, binary, root, base, node, key, project, env, topology):
    from services.ops import helpers, storage

    service_id = node["ServerId"]
    server = root / "game-server/bin/Debug/GameServer.GameServerApp.exe"
    assert server.is_file() and node["Host"] == "127.0.0.1"
    folder = root / "agent"
    folder.mkdir()
    config = folder / "agent-config.json"
    port = allocate()
    payload = dict(Host="127.0.0.1", Port=port, StatusIntervalSeconds=1,
                   Services=[dict(ServerId=service_id, Type="Gateway", StartCommand=str(server),
                                  WorkingDirectory=str(server.parent),
                                  StartArgs=f"--servers={service_id} --headless-seconds=420",
                                  PublicEndpoint=f"ws://127.0.0.1:{node['Port']}/ws")],
                   OpsPlatform=dict(Enabled=True, BaseUrl=base, NodeId=service_id, AgentId=AGENT,
                                    ProjectId=project, EnvKey=env, DeviceId="workstation-gate",
                                    HostName="127.0.0.1", HostIp="127.0.0.1", Token=key, PollIntervalSeconds=1))
    config.write_text(json.dumps(payload), encoding="utf8")
    proc = spawn(stack, folder, [binary, config])

    def cleanup():
        if proc.poll() is not None:
            return
        for child in psutil.Process(proc.pid).children():
            try:
                if Path(child.exe()).resolve() == server.resolve():
                    child.terminate()
                    child.wait(10)
            except psutil.NoSuchProcess:
                pass

    stack.callback(cleanup)
    wait_port(port, proc)
    for _ in range(75):
        record = helpers._load_agent_registry_v2().get(AGENT) or {}
        if any(s.get("service_id") == service_id for s in record.get("services", [])):
            assert record["project_id"] == project and record["env_key"] == env
            assert record["node_id"] == service_id and not record.get("stale")
            bindings = {topology + "::" + service_id: AGENT}
            storage._save_node_agent_bindings(bindings)
            storage._save_node_service_bindings({topology + "::" + service_id: service_id})
            print("Online ServerAgent registered with scoped gateway", proc.pid, service_id, flush=True)
            return proc, server
        time.sleep(.2)
    raise AssertionError(("Agent did not send scoped services", proc.poll(), list(record)))


def approve(page, base, approval, action):
    import hashlib
    import secrets
    from repositories.admin.users_repo import upsert_user
    from services.ops import helpers
    from topology_browser_gate import login

    assert not any(j["action_type"] == action for j in helpers._load_agent_jobs())
    password = secrets.token_urlsafe()
    name = "review-" + action
    upsert_user(name, {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
    reviewer = page.context.browser.new_page()
    try:
        login(reviewer, base, password, name)
        reviewer.goto(base + "/admin/approval", wait_until="domcontentloaded")
        csrf = reviewer.locator('meta[name="csrf-token"]').first.get_attribute("content")
        response = reviewer.request.post(base + "/admin/approval/" + approval + "/approve",
                                         headers={"X-CSRFToken": csrf}, data={"comment": "隔离进程启停测试"})
        assert response.ok, response.status
        print("Isolated approval by second session", name, approval, flush=True)
    finally:
        reviewer.close()


def verify_result(handle, action, service_id):
    from services.ops import helpers

    agent, server = handle
    assert agent.poll() is None
    jobs = [job for job in helpers._load_agent_jobs() if job["action_type"] == action]
    assert len(jobs) == 1, [(j["job_id"], j["status"]) for j in jobs]
    job = jobs[0]
    assert job["status"] == "SUCCESS" and job["node_id"] == service_id
    assert job["payload"]["desired_agent_id"] == AGENT
    assert job["payload"]["desired_service_id"] == service_id
    assert job["result"]["action_type"] == action
    for _ in range(60):
        record = helpers._load_agent_registry_v2()[AGENT]
        service = next(s for s in record["services"] if s.get("service_id") == service_id)
        children = []
        for child in psutil.Process(agent.pid).children():
            try:
                if Path(child.exe()).resolve() == server.resolve():
                    children.append(child)
            except psutil.NoSuchProcess:
                pass
        if action in ("start", "restart") and [service.get("pid")] == [p.pid for p in children]:
            break
        if action == "stop" and not children and not service.get("pid"):
            break
        time.sleep(.2)
    else:
        raise AssertionError(("Agent PID readback", action, service.get("status"), service.get("pid"), [p.pid for p in children]))
    print("ServerAgent action, job, actual child PID", action, job["job_id"], service.get("pid"), flush=True)
    return job["job_id"]


def check_live_metrics(page, base, handle, service_id, scope, child_pid):
    from playwright.sync_api import expect

    project, env = scope["project_id"], scope["env_key"]
    query = f"env_key={env}&agent_id={AGENT}"
    tab = page.context.new_page()
    try:
        with tab.expect_response(lambda r: "/agent/detail?" in r.url, timeout=60000) as response:
            tab.goto(f"{base}/admin/projects/{project}/agent-detail?{query}", wait_until="domcontentloaded", timeout=30000)
        data = response.value.json()
        agent = data["agent"]
        assert agent["metrics_live"] and agent["metrics_expires_in_ms"] > 0
        assert "Windows" in agent["os"] and agent["arch"] in ("X64", "Arm64")
        readings = agent["metrics"]["control"]
        assert all(0 <= readings[k] <= 100 for k in ("cpu_percent", "mem_percent", "disk_percent"))
        assert readings["rtt_ms"] >= 0 and readings["qps"] >= 0
        history = data["metrics_history"]["points"]
        assert len(history) >= 2 and len({p["time"] for p in history}) == len(history)
        service = next(s for s in data["services"] if s["service_id"] == service_id)
        memory = service["metrics"]["service_memory_mb"]
        process = psutil.Process(child_pid)
        assert process.ppid() == handle[0].pid
        rss = process.memory_info().rss / 1024**2
        assert memory > 0 and abs(memory - rss) < max(12, rss * .3), (memory, rss)
        footer = tab.locator("#tab-overview .agent-system-footer")
        expect(footer).to_contain_text(agent["os"])
        expect(footer).to_contain_text(agent["arch"])
        expect(tab.locator("#tab-overview .agent-chart-head strong").first).to_contain_text("%")
        expect(tab.locator("#tab-overview tr[data-service-id]").first).to_contain_text("MB")
        print("Live Agent", agent["os"], agent["arch"], "gateway", child_pid, "MB", memory,
              "OS RSS MB", round(rss, 2), "history", len(history), "CPU", readings["cpu_percent"],
              "RTT", readings["rtt_ms"], flush=True)
    finally:
        tab.close()


def restart_from_inspector(page, base, handle, service_id, scope, cluster):
    from playwright.sync_api import expect
    from gameserver_cluster_gate import probe
    from services.ops import helpers

    def pid():
        services = helpers._load_agent_registry_v2()[AGENT]["services"]
        return next(s["pid"] for s in services if s["service_id"] == service_id)

    previous = pid()
    assert previous and psutil.Process(previous).ppid() == handle[0].pid
    check_live_metrics(page, base, handle, service_id, scope, previous)
    page.locator('[data-topology-left-tab="tools"]').click()
    page.locator(f'[data-graph-node="{service_id}"]').click()
    with page.context.expect_page() as opened:
        page.click("#btnRestartNode")
    tab = opened.value
    api = base + "/api/ops-platform/actions/"
    try:
        expect(tab.locator("#actTargetKey")).to_have_value("topology:" + service_id)
        expect(tab.locator("#actType")).to_have_value("restart")
        tab.fill("#actTicket", "QA-LOCAL-RESTART")
        tab.fill("#actApprover", "review-restart")
        tab.fill("#actReason", "本机隔离网关重启验证")
        with tab.expect_response(api + "approval") as approval:
            tab.click("#btnCreateApproval")
        assert approval.value.ok, approval.value.status
        approve(page, base, approval.value.json()["approval_id"], "restart")
        with tab.expect_response(api + "validate") as checked:
            tab.click("#btnValidate")
        assert checked.value.json()["approved"] and pid() == previous
        with tab.expect_response(api + "execute") as executed:
            tab.click("#btnExecute")
            tab.get_by_role("button", name="确认执行", exact=True).click()
        assert executed.value.ok, executed.value.status
        request = executed.value.request.post_data_json
        assert all(request[k] == v for k, v in scope.items())
        job_id = executed.value.json()["data"]["job_id"]
        expect(tab.locator("#execMeta")).to_contain_text("已入队")
        tab.click("[data-ops-act-tab=related]")
        expect(tab.locator("#execEvents")).to_be_visible()
        expect(tab.locator("#execEvents")).to_contain_text(job_id)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            job = next(j for j in helpers._load_agent_jobs() if j["job_id"] == job_id)
            if job["status"] not in ("PENDING", "RUNNING", "LEASED"):
                break
            tab.wait_for_timeout(300)
        assert job["status"] == "SUCCESS", (job["status"], str(job.get("message"))[:130])
        assert verify_result(handle, "restart", service_id) == job_id
        assert pid() != previous and not psutil.pid_exists(previous)
        tab.click('[data-ops-act-tab="queue"]')
        tab.click("#btnRefreshQueue")
        expect(tab.locator(".ops-queue-card").filter(has_text=job_id)).to_contain_text("成功")
        for _ in range(30):
            if probe({"gateway": cluster["gateway"]})["gateway_ws"]:
                break
            tab.wait_for_timeout(300)
        else:
            raise AssertionError("No gateway handshake after restart")
        print("Approved inspector restart verified via queue, WS and PID", previous, "->", pid(), flush=True)
    finally:
        tab.close()
