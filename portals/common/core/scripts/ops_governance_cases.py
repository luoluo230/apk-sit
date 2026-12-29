"""Governance and event visibility on the disposable topology site."""
from datetime import datetime, timedelta, timezone


def check_governance(admin, tabs, base, out):
    from services.ops import storage, diagnostics
    from services.ops.topology_registry import _load_topology_scoped

    api = base + "/api/ops-platform/"
    scope = dict(project_id="canvasqa", env_key="development")
    topology = dict(scope, topology_id="default-qa")
    node = _load_topology_scoped(**topology)["nodes"][0]["id"]
    now = datetime.now(timezone.utc)
    for n, context in enumerate((topology, dict(topology, env_key="testing"),
                                 dict(topology, project_id="anotherqa"), {}, dict(topology, topology_id="other"))):
        item = dict(context, id="audit-" + str(n), node_id=node, time=now.isoformat(),
                    action="deploy", risk="high", ok=False, trace_id="trace-" + str(n))
        diagnostics._append_event(item)
        diagnostics._append_trace(item)
        storage._save_agent_jobs([dict(job_id="log-" + str(n), payload=context, node_id=node, status="SUCCESS")])
    diagnostics._append_event(dict(topology, id="older", action="deploy", risk="high",
                                   time=(now - timedelta(hours=25)).isoformat()))
    freeze = api + "change-governance/freeze"
    assert admin.request.post(freeze, data=dict(scope, active="false")).status == 400
    assert admin.request.get(api + "events", params=dict(scope, env_key="retired")).status == 400
    assert admin.request.get(api + "events").status == 400
    for name, page in {"admin": admin, **tabs}.items():
        expected = 403 if name == "outside" else 200
        for key in ("overview", "events", "diagnostics/summary", "action-targets",
                    "change-governance/summary", "actions/trace-0"):
            res = page.request.get(api + key, params=scope)
            assert res.status == expected, (name, key, res.status, res.text()[:180])
            if expected != 200:
                continue
            data = res.json()
            if key == "events":
                ids = {e["id"] for e in data["events"]}
                assert {"audit-0", "audit-4", "older"} <= ids and ids.isdisjoint({"audit-1","audit-2","audit-3"}), ids
            if key == "change-governance/summary":
                assert data["metrics"]["change_events_24h"] == 2, data["metrics"]
                assert data["metrics"]["reported_results_24h"] == 2, data["metrics"]
                assert data["metrics"]["success_rate_24h"] == 0
                assert data["metrics"]["failure_rate_24h"] == 100
                assert data["can_edit"] == (name in ("admin", "editor"))
                assert data["window"]["topology_id"] == "default-qa", data["window"]
        if name != "admin":
            for key in ("control-plane/summary", "deployment-catalog"):
                assert page.request.get(api + key).status == 403
        if name in ("reader", "outside"):
            assert page.request.post(freeze, data=dict(scope, active=True)).status == 403
        if name != "outside":
            assert page.request.get(api + "actions/trace-1", params=scope).status == 404
            log = page.request.get(api + "topology/node/logs", params=dict(topology, node_id=node))
            assert log.ok, log.text()[:160]
            assert [item["job_id"] for item in log.json()["jobs"] if item["job_id"].startswith("log-")] == ["log-0"]
            assert [e["id"] for e in log.json()["events"] if e["id"].startswith("audit-")] == ["audit-0"]
        for path in ("ops", "actions", "diagnostics", "change-governance"):
            response = page.goto(base + "/admin/projects/canvasqa/" + path + "?env_key=development",
                                 wait_until="domcontentloaded", timeout=18000)
            assert response.status == expected, (name, path, response.status)
            if path == "actions" and name != "outside":
                page.click("[data-ops-act-tab=related]")
                page.locator("#execEvents").get_by_text("deploy", exact=False).first.wait_for(timeout=5000)
                page.click("[data-ops-act-tab=run]")
                assert page.locator("#btnExecute").is_disabled()
                page.select_option("#actTargetKey", "topology:" + node)
                assert page.input_value("#actTarget") == node
                assert page.locator("#btnExecute").is_disabled() == (name == "reader")
                assert page.locator("#btnRisk").is_disabled() == (name == "reader")
                assert page.locator("#btnSavePolicy").count() == int(name == "admin")
        print("Governance", name, expected, "overview, diagnostics, actions, logs, freeze", flush=True)
        if name == "outside":
            continue
        page.locator("#btnFreezeOn").wait_for(timeout=11000)
        if name == "reader":
            assert page.locator("#btnFreezeOn").is_disabled() and page.locator("#btnFlowStart").is_disabled()
    editor = tabs["editor"]
    check_approval(admin, editor, base, api, topology, node)
    requests = []
    editor.on("request", lambda req: requests.append(req.url) if req.url == freeze else None)
    dialog = editor.locator("dialog.p7-confirm")
    editor.click("#btnFreezeOn")
    assert dialog.get_by_text("全部环境", exact=True).is_visible()
    dialog.get_by_text("取消", exact=True).click()
    assert not requests and not diagnostics._change_freeze_for_project("canvasqa").get("active")
    editor.click("#btnFreezeOn")
    confirm = dialog.get_by_role("button", name="开启冻结")
    assert confirm.is_disabled()
    dialog.get_by_placeholder("请输入操作原因").fill("隔离冻结检查")
    confirm.click()
    editor.locator("#btnFreezeOff:enabled").wait_for()
    assert len(requests) == 1 and editor.locator("#btnFlowStart").is_disabled()
    assert not diagnostics._change_freeze_for_project("anotherqa").get("active")
    assert admin.request.post(api + "runtime/flow-control", data=dict(topology, op="start")).status == 423
    assert admin.request.post(api + "stress-test", data=dict(topology, node_id=node)).status == 423
    editor.reload()
    editor.locator("#govWindow", has_text="隔离冻结检查").wait_for()
    assert editor.locator("#govWindow .chip.high", has_text="冻结中").evaluate("el=>getComputedStyle(el).color") == "rgb(168, 7, 26)"
    editor.screenshot(path=out / "governance.png")
    for width in (1920, 1440, 1280, 768, 390, 375):
        editor.set_viewport_size({"width": width, "height": 900})
        assert editor.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    editor.set_viewport_size({"width": 1280, "height": 720})
    editor.click("#btnFreezeOff")
    dialog.get_by_role("button", name="解除冻结").click()
    editor.locator("#btnFreezeOn:enabled").wait_for()
    assert editor.locator("#govWindow .chip.low", has_text="可变更").evaluate("el=>getComputedStyle(el).color") == "rgb(35, 120, 4)"
    assert len(requests) == 2 and not diagnostics._change_freeze_for_project("canvasqa").get("active")
    editor.click("#btnFlowStart")
    assert dialog.get_by_text("default-qa", exact=True).is_visible()
    dialog.get_by_text("取消", exact=True).click()
    print("Dismiss, freeze, readback, denied startup and thaw verified", flush=True)


def check_approval(admin, editor, base, api, topology, node):
    from data.approvals import APPROVALS_FILE
    from repositories.admin import shared_documents

    payload = dict(topology, target_type="topology", target_key="topology:" + node, node_id=node,
                   action_type="stop", target=node, ticket_id="qa-change", reason="隔离审批检查", approver="林遥")

    def post(page, path, data, status=200):
        token = page.locator('meta[name="csrf-token"]').first.get_attribute("content")
        response = page.request.post(path, data=data, headers={"X-CSRFToken": token})
        assert response.status == status, (path, response.status, response.text()[:180])
        return response.json()

    target = api + "actions/validate"
    assert not post(editor, target, payload)["approved"]
    aid = post(editor, api + "actions/approval", payload)["approval_id"]
    post(admin, base + "/admin/approval/" + aid + "/approve", {"comment": "仅验证校验接口"})
    approved = dict(payload, approval_id=aid)
    assert post(editor, target, approved)["approved"]
    assert post(editor, target, dict(approved, target="other"), 409)["error"] == "action_target_changed"
    for bad in (dict(ticket_id="foreign"), dict(action_type="restart"), dict(approval_id="invalid")):
        assert not post(editor, target, {**approved, **bad})["approved"]
    with shared_documents.edit((APPROVALS_FILE, list)) as (rows,):
        record = next(r for r in rows if r["id"] == aid)
        record["expires_at"] = "2020-01-01T00:00:00Z"
    assert not post(editor, target, approved)["approved"]
    execute = api + "actions/execute"
    post(editor, execute, approved, 412)
    preview = post(editor, execute, dict(approved, dry_run=True, via_agent=True))
    assert preview["dry_run"] and not preview.get("trace_id") and not preview.get("data", {}).get("job_id")
    print("Correct approval, wrong ticket, action, target, ID and expired approval verified", flush=True)
    from services.ops.diagnostics import _validate_ops_request
    from services.ops.runtime_approval import authorize_run

    runtime_node = dict(topology, id=node)
    def retry(ticket, agent="qa-agent"):
        req = dict(payload, ticket_id=ticket, via_agent=True, payload={"desired_agent_id": agent})
        return authorize_run(req, runtime_node, "editor", _validate_ops_request(req, runtime_node))

    first = retry("OPS-RUN-first")
    assert not first["approved"] and retry("OPS-RUN-again")["approval_id"] == first["approval_id"]
    post(admin, base + "/admin/approval/" + first["approval_id"] + "/approve", {})
    assert not retry("OPS-RUN-other", "another-agent")["approved"]
    accepted = retry("OPS-RUN-retry")
    assert accepted["approved"] and accepted["ticket_id"] == "OPS-RUN-first"
    assert not retry("OPS-RUN-later")["approved"]
    print("Pending run reused, other agent denied, approved retry claimed once", flush=True)
