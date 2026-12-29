"""Exercise the authenticated agent protocol against a disposable loopback service."""
import secrets
from concurrent.futures import ThreadPoolExecutor

import requests


def check_dispatch(page, base):
    from services.ops.topology_registry import _load_nodes, _save_nodes

    root = base + "/api/ops-platform/"
    from repositories.admin.projects_repo import upsert_project

    for pid in ("alpha", "beta"):
        upsert_project(pid, {"name": pid, "created_by": "林遥"})
    old = _load_nodes()
    ids = [("alpha", "testing"), ("beta", "testing"), ("alpha", "development"), ("alpha", "testing")]
    keys = [secrets.token_hex(24) for _ in ids]
    nodes = [dict(id=f"qa-node-{n}", name=f"测试节点{n}", project_id=pid, env=env,
                  server_id="same-service", enabled=True, ops_write_key=keys[n])
             for n, (pid, env) in enumerate(ids)]
    import socket
    offline = socket.socket()
    offline.bind(("127.0.0.1", 0))
    nodes[0]["ops_base_url"] = f"http://127.0.0.1:{offline.getsockname()[1]}"
    _save_nodes(old + nodes)

    def send(n, action, expected=200, **data):
        body = dict(node_id=nodes[n]["id"], agent_id=f"agent-qa-{n}", device_id=f"device-qa-{n}")
        res = requests.post(root + "agent/" + action, json={**body, **data},
                            headers={"X-Agent-Token": keys[n]}, timeout=10)
        assert res.status_code == expected, (action, n, res.status_code, res.text[:140])
        return res.json()

    try:
        for n, (project, env) in enumerate(ids):
            send(n, "register", project_id=project, env_key=env)
            send(n, "heartbeat", services=[{"service_id": "same-service"}])
        send(1, "heartbeat", 403, agent_id="agent-qa-0")
        send(0, "register", 403, project_id="beta")
        print("Registered four scoped agents, rejected conflicting project and heartbeat", flush=True)
        data = dict(project_id="alpha", env_key="testing", node_id=nodes[0]["id"],
                    action_type="health_check", target="same-service", ticket_id="qa-health",
                    via_agent=True, reason="隔离验证", payload=dict(desired_service_id="same-service", desired_agent_id="agent-qa-0"))
        dispatched = page.evaluate("""async payload => await PortalUI.request('/api/ops-platform/actions/execute', {
            method: 'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)})""", data)
        job_id = dispatched["data"]["job_id"]
        assert send(0, "heartbeat")["pending_jobs"] == 1
        assert not send(1, "pull")["jobs"] and not send(2, "pull")["jobs"]
        assert not send(3, "pull")["jobs"]
        send(0, "report", 409, job_id=job_id, status="SUCCESS")
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(lambda _: send(0, "pull"), range(2)))
        jobs = [j for reply in replies for j in reply["jobs"]]
        assert len(jobs) == 1, ("leases", len(jobs))
        job, = jobs
        assert job["job_id"] == job_id and job["action_type"] == "health_check"
        assert job["payload"]["project_id"] == "alpha" and job["payload"]["env_key"] == "testing"
        send(1, "report", 404, job_id=job_id, status="SUCCESS")
        send(0, "report", 409, job_id=job_id, status="RUNNING", attempt=999)
        send(0, "report", job_id=job_id, status="RUNNING", attempt=job["attempt"])
        check = requests.get(base + "/health", timeout=5, allow_redirects=False)
        assert check.status_code == 200 and check.json()["status"] == "ok"
        result = dict(message="隔离站点 HTTP 检查通过", http_status=check.status_code, size=len(check.content))
        send(0, "report", job_id=job_id, status="SUCCESS", result=result)
        assert send(0, "report", job_id=job_id, status="SUCCESS")["duplicate"]
        send(0, "report", 409, job_id=job_id, status="FAILED")
        assert not send(0, "pull")["jobs"]
        summary = page.request.get(root + "agent/jobs", params=dict(node_id=nodes[0]["id"])).json()
        hit, = [item for item in summary["jobs"] if item["job_id"] == job_id]
        assert hit["status"] == "SUCCESS" and hit["result"] == result
        agents = {a["agent_id"]: a for a in summary["agents"]}
        for n, (project, env) in enumerate(ids):
            agent = agents[f"agent-qa-{n}"]
            assert agent["project_id"] == project and agent["env_key"] == env
            assert any(s["service_id"] == "same-service" for s in agent["services"])
        for project, env in (("alpha", "testing"), ("beta", "testing"), ("alpha", "development")):
            scoped = page.request.get(root + "agent/jobs", params=dict(project_id=project, env_key=env)).json()
            assert any(j["job_id"] == job_id for j in scoped["jobs"]) == ((project, env) == ids[0])
            assert {a["agent_id"] for a in scoped["agents"] if a["agent_id"].startswith("agent-qa-")} == {
                f"agent-qa-{i}" for i, owner in enumerate(ids) if owner == (project, env)}
        second = dict(data, ticket_id="qa-node-only", payload={"desired_service_id": "same-service"})
        pending = page.evaluate("""async payload => await PortalUI.request('/api/ops-platform/actions/execute', {
            method: 'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)})""", second)
        assert not send(1, "pull")["jobs"] and not send(2, "pull")["jobs"]
        assert not send(3, "pull")["jobs"]
        check_job, = send(0, "pull")["jobs"]
        assert check_job["job_id"] == pending["data"]["job_id"]
        send(0, "report", job_id=check_job["job_id"], status="CANCELED")
        print("Agent health check PASS", job_id, result, flush=True)
        check_approval_lease(page, base, root, data, send)
    finally:
        offline.close()
        _save_nodes(old)


def check_approval_lease(page, base, root, data, send):
    from data.approvals import APPROVALS_FILE
    from repositories.admin import shared_documents

    def post(path, payload, status=200):
        response = page.request.post(root + "actions/" + path, data=payload)
        assert response.status == status, (path, response.status, response.text()[:160])
        return response.json()

    failed = post("execute", dict(data, via_agent=False, payload={}), 502)
    assert not failed["ok"] and not failed["result"]["success"]
    token = page.locator('meta[name="csrf-token"]').first.get_attribute("content")
    for expire in (True, False):
        task = dict(data, action_type="stop", approver="林遥", ticket_id=f"lease-{expire}")
        aid = post("approval", task)["approval_id"]
        reply = page.request.post(base + "/admin/approval/" + aid + "/approve", data={},
                                  headers={"X-CSRFToken": token})
        assert reply.ok, reply.text()[:180]
        task["approval_id"] = aid
        for change in (dict(via_agent=False), dict(payload=dict(data["payload"], desired_agent_id="agent-qa-3"))):
            assert not post("validate", {**task, **change})["approved"]
        job_id = post("execute", task)["data"]["job_id"]
        if expire:
            with shared_documents.edit((APPROVALS_FILE, list)) as (rows,):
                next(row for row in rows if row["id"] == aid)["expires_at"] = "2020-01-01T00:00:00Z"
            assert not send(0, "pull")["jobs"]
        else:
            job, = send(0, "pull")["jobs"]
            assert job["job_id"] == job_id
            send(0, "report", job_id=job_id, status="CANCELED")
    print("Offline direct call failed, expired lease denied, approved lease isolated and canceled", flush=True)
