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
                                  StartArgs=f"--servers={service_id} --headless-seconds=160",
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
        reviewer.goto(base + "/admin/approval")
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
        if action == "start" and service.get("pid") in [p.pid for p in children]:
            break
        if action == "stop" and not children and not service.get("pid"):
            break
        time.sleep(.2)
    else:
        raise AssertionError(("Agent PID readback", action, service.get("status"), service.get("pid"), [p.pid for p in children]))
    print("ServerAgent action, job, actual child PID", action, job["job_id"], service.get("pid"), flush=True)
    return job["job_id"]
