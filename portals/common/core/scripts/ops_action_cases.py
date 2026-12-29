"""End-to-end execution checks on a disposable portal without external Agents."""
from urllib.parse import urlencode

from report_browser_cases import check_widths


def check_actions(page, base, out):
    api = base + "/api/ops-platform/"
    url = base + "/admin/projects/canvasqa/actions?"
    scope = dict(project_id="canvasqa", env_key="development")
    catalogue = page.request.get(api + "action-targets", params=scope).json()
    target = next(t for t in catalogue["targets"] if t["target_type"] == "topology")
    key = target["target_key"]
    query = dict(env_key="development", target_key=key, action_type="health_check", topology_id=target["topology_id"])
    link = url + urlencode(query)
    page.set_default_timeout(7500)
    calls = []
    page.on("request", lambda req: calls.append(req.url) if req.method == "POST" else None)
    try:
        invalid = [url + urlencode({**query, **bad}) for bad in (
            dict(target_key="topology:missing"), dict(topology_id="test-qa"), dict(topology_id=""),
            dict(node_id="old-node"), dict(launch_visible_console="invalid"), dict(action_type="removed"))]
        invalid += [link + "&" + name + "=another" for name in
                    ("target_key", "action_type", "topology_id")]
        assert page.request.get(link + "&env_key=another").status == 400
        for bad_link in invalid:
            page.goto(bad_link)
            page.locator("#actTargetMeta").get_by_text("已失效", exact=False).wait_for()
            assert page.is_disabled("#btnExecute") and page.is_disabled("#btnValidate")
            assert page.input_value("#actTarget") == page.input_value("#actTargetKey") == ""
        page.select_option("#actType", "health_check")
        page.select_option("#actTargetKey", key)
        assert page.input_value("#actTarget") == target["service_id"] and "default-qa" in page.url
        assert "another" not in page.url and "node_id=" in page.url
        page.reload()
        page.wait_for_selector("#btnValidate:enabled")
        assert page.input_value("#actTargetKey") == key and not calls
        with page.expect_response(api + "actions/validate") as sample:
            page.locator("#btnValidate").evaluate("el=>{el.click();el.click()}")
        assert sample.value.ok and len(calls) == 1, (sample.value.text()[:140], calls)
        request = sample.value.request.post_data_json
        assert request["topology_id"] == "default-qa" and request["target_key"] == key
        page.locator("#execMeta").get_by_text("预检通过", exact=False).wait_for()
        stamp = page.evaluate("t => new Date(t).toLocaleString('zh-CN', {hour12:false})",
                              sample.value.json()["response_at"])
        assert stamp in page.inner_text("#execSummary") and page.inner_text("#execStatus") == "预检通过"
        assert "尚未执行动作" in page.inner_text("#execMeta")
        assert page.is_hidden("#actTicketForm")
        assert not {"ticket_id", "reason", "approver"}.intersection(request)
        snapshot = page.screenshot(path=out / "actions.png")
        (out / "surface-20-1440.png").write_bytes(snapshot)
        check_widths(page)
        token = page.locator('meta[name="csrf-token"]').first.get_attribute("content")
        headers = {"X-CSRFToken": token}
        for bad in (dict(node_id="changed"), dict(target_type="service"), dict(agent_id="another"),
                    dict(target_key="topology:removed"), dict(topology_id=""), dict(target="wrong"),
                    dict(payload={"desired_agent_id": "old-agent"}), dict(payload={"desired_service_id": "old-service"})):
            for operation in ("validate", "execute", "approval"):
                res = page.request.post(api + "actions/" + operation, data={**request, **bad}, headers=headers)
                assert res.status == 409, (bad, operation, res.status, res.text()[:110])
        page.click("#btnExecute")
        page.get_by_role("button", name="取消", exact=True).click()
        assert len(calls) == 1
        page.select_option("#actType", "stop")
        assert page.is_visible("#actTicket") and page.is_enabled("#btnCreateApproval")
        page.click("#btnValidate")
        page.locator("#execMeta").get_by_text("变更单", exact=False).wait_for()
        page.fill("#actTicket", "TEST-APPROVAL-ONLY")
        assert page.is_hidden("#execStatus") and not page.inner_text("#execSummary")
        page.fill("#actReason", "本机检查")
        page.fill("#actApprover", "林遥")
        with page.expect_response(api + "actions/approval") as approval:
            page.click("#btnCreateApproval")
        assert approval.value.ok
        page.locator("#execMeta").get_by_text(approval.value.json()["approval_id"], exact=False).wait_for()
        assert page.inner_text("#execStatus") == "待审批" and approval.value.json()["response_at"]
        check_approval_feedback(page, base, api, approval.value.json()["approval_id"], headers, out)
        assert not any(call.endswith("/execute") for call in calls)
        print("Stale links, manual selection, reload, validate once, stale POST, cancel and approval PASS", flush=True)
        page.goto(link + "#queue")
        page.locator("#queueTableWrap").get_by_text("暂无", exact=False).first.wait_for()
        check_widths(page)
        page.click('[data-ops-act-tab=policy]')
        page.wait_for_selector("#btnSavePolicy:enabled")
        page.fill("#polLease", "72")
        page.route("**/agent/policy", lambda route: route.abort(), times=1)
        page.click("#btnSavePolicy")
        page.locator("#policyResult").get_by_text("保存失败", exact=False).wait_for()
        assert page.input_value("#polLease") == "72"
        page.click("#btnSavePolicy")
        page.locator("#policyResult").get_by_text("已保存", exact=False).wait_for()
        page.reload()
        page.wait_for_selector("#btnSavePolicy:enabled")
        assert page.input_value("#polLease") == "72"
        check_widths(page)
        print("Queue link, policy retry and reload, all tabs six widths PASS", flush=True)
        page.goto(link)
        page.wait_for_selector("#btnValidate:enabled")
        from server_frameworks.topology_plane import open_topology
        from services.ops.topology_service import _runtime_default_topology_id
        generated = _runtime_default_topology_id("canvasqa", "development")
        open_topology("canvasqa", "development", generated, "自动拓扑", "林遥")
        switch = api + "topologies/set-default"
        assert page.request.post(switch, data=dict(scope, topology_id="old-qa"), headers=headers).ok
        actual = page.request.get(api + "overview", params=scope).json()["topology_id"]
        assert actual == "old-qa", actual
        with page.expect_response(api + "actions/validate") as stale:
            page.click("#btnValidate")
        assert stale.value.status == 409
        page.locator("#actTargetMeta").get_by_text("失效", exact=False).wait_for()
        assert page.input_value("#actTarget") == "" and page.is_disabled("#btnExecute")
        page.select_option("#actTargetKey", key)
        assert "topology_id=old-qa" in page.url, page.url
        with page.expect_response(api + "actions/validate") as latest:
            page.click("#btnValidate")
        assert latest.value.ok and latest.value.request.post_data_json["topology_id"] == "old-qa"
        print("Default changed despite auto-created topology, stale action denied, reselect PASS", flush=True)
        check_governance_display(page, base, scope, out)
        check_risk(page, api, scope, headers, calls, url + urlencode(dict(query, topology_id="old-qa")), out)
    except Exception:
        page.screenshot(path=out / "failure.png")
        raise


def check_risk(page, api, scope, headers, calls, link, out):
    page.goto(link)
    page.wait_for_selector("#btnRisk:enabled")
    assert page.is_hidden("#btnCreateApproval") and page.is_hidden("#execEvents")
    page.route("**/actions/validate", lambda route: route.abort(), times=1)
    page.click("#btnRisk")
    page.locator("#actRisk").get_by_text("未取得", exact=False).wait_for()
    before = len(calls)
    with page.expect_response(api + "actions/validate") as risk:
        page.locator("#btnRisk").evaluate("el=>{el.click();el.click()}")
    page.wait_for_selector("#btnRisk:enabled")
    assert risk.value.ok and len(calls) == before + 1
    assert "低风险，无需审批，项目未冻结" in page.inner_text("#actRisk")
    assert "尚未执行" in page.inner_text("#execMeta")
    page.select_option("#actType", "stop")
    assert "项目未冻结" not in page.inner_text("#actRisk")
    page.fill("#actTicket", "STOP-RISK")
    page.fill("#actApprover", "林遥")
    page.fill("#actReason", "仅核对冻结")
    for active in (True, False):
        res = page.request.post(api + "change-governance/freeze", headers=headers,
                                data=dict(scope, active=active, reason="本机风险分析"))
        assert res.ok, res.status
        with page.expect_response(api + "actions/validate") as risk:
            page.click("#btnRisk")
        page.wait_for_selector("#btnRisk:enabled")
        body = risk.value.json()
        assert risk.value.ok and body["project_frozen"] is active and not body["approved"]
        assert page.inner_text("#execStatus") == ("变更冻结" if active else "未获批准")
        assert ("不能执行" in page.inner_text("#actRisk")) == active
        if active:
            page.screenshot(path=out / "freeze-risk.png")
    assert all(url.endswith("/validate") for url in calls[before:]), calls[before:]
    page.route("**/ops-platform/events?*", lambda route: route.abort(), times=1)
    page.click("[data-ops-act-tab=related]")
    page.locator("#execEvents").get_by_text("加载失败", exact=False).wait_for()
    page.click("#refreshEvents")
    page.locator("#execEvents").get_by_text("本机风险分析", exact=True).first.wait_for()
    page.reload()
    page.locator("#execEvents").get_by_text("本机风险分析", exact=True).first.wait_for()
    page.screenshot(path=out / "related.png")
    check_widths(page)
    print("Scoped risk analysis, failure, retry, freeze, unfreeze, no dispatch and related events PASS", flush=True)


def check_governance_display(page, base, scope, out):
    from services.ops.diagnostics import _append_event
    from services.ops.storage import _now_iso

    page.goto(base + "/admin/projects/canvasqa/change-governance?env_key=development")
    page.locator("#btnFreezeOn").wait_for()
    counts = page.locator("#govMetrics strong")
    assert counts.all_text_contents()[1:] == ["—", "—", "0"], counts.all_text_contents()
    for i, fields in enumerate([dict(ok=True), dict(ok=False), {}]):
        _append_event(dict(**scope, **fields, id=f"op-{i}", actor="林遥", time=_now_iso(),
                           action="部署检查", message="查看本机治理记录"))
    page.click("#btnRefreshGov")
    page.locator("#govEvents tbody tr").first.wait_for()
    assert counts.all_text_contents()[1:] == ["50%", "50%", "3"]
    assert sorted(page.locator("#govEvents tbody td:last-child").all_inner_texts()) == sorted(["成功", "失败", "—"])
    check_widths(page)
    page.set_viewport_size(dict(width=1440, height=900))
    page.evaluate("window.scrollTo(0,0)")
    assert page.locator("#govWindow .gov-row").last.get_by_text("本环境默认拓扑", exact=False).count()
    controls = page.locator("#govWindow .record-btn:visible")
    assert controls.count() == 4
    assert len(set(controls.evaluate_all("nodes => nodes.map(el => el.offsetTop)"))) == 1
    cards = page.locator(".op-cols .op-box").evaluate_all(
        "els => els.map(el => [el.offsetTop,el.offsetWidth,el.offsetHeight])")
    assert cards == [[286, 560, 230], [286, 560, 230]], cards
    print("Governance cards", cards, flush=True)
    page.screenshot(path=out / "surface-24-1440.png")
    page.locator("#govEvents summary").first.click()
    assert "查看本机治理记录" in page.inner_text("#govEvents")
    page.set_viewport_size(dict(width=1440,height=900))
    page.screenshot(path=out / "governance.png")
    page.route("**/change-governance/summary?*", lambda route: route.abort(), times=1)
    page.click("#btnRefreshGov")
    page.locator("#govWindow").get_by_text("读取状态失败", exact=False).wait_for()
    assert page.locator("#btnFreezeOn").count() == 0
    assert counts.all_text_contents() == ["—"] * 4
    page.click("#btnRefreshGov")
    page.locator("#btnFreezeOn").wait_for()
    assert counts.all_text_contents()[1:] == ["50%", "50%", "3"]
    print("Governance missing result excluded, details, outage and recovery PASS", flush=True)


def check_approval_feedback(page, base, api, aid, headers, out):
    def inspect(approved, expected):
        with page.expect_response(api + "actions/validate") as validation:
            page.click("#btnValidate")
        body = validation.value.json()
        assert validation.value.ok and body["require_approval"] and body["approved"] is approved
        page.locator("#execMeta").get_by_text("预检通过", exact=False).wait_for()
        page.locator("#btnValidate:enabled").wait_for()
        assert page.get_attribute("#execMeta", "data-tone") == ("ok" if approved else "warn")
        assert ("未获批准" in page.inner_text("#execMeta")) == (not approved)
        feedback = page.inner_text("#actRisk")
        print("approval", approved, "risk", feedback, flush=True)
        return expected in feedback

    pending = inspect(False, "尚未通过审批")
    result = page.request.post(base + "/admin/approval/" + aid + "/approve",
                               headers=headers, data={"comment": "本机仅验证预检反馈，不执行停服"})
    assert result.ok, result.status
    approved = inspect(True, "审批已通过")
    page.screenshot(path=out / "approved.png")
    assert page.locator("#actRisk").evaluate("el=>getComputedStyle(el).color") == "rgb(183, 40, 55)"
    page.click("#btnExecute")
    page.get_by_role("button", name="取消", exact=True).click()
    page.wait_for_selector("#btnValidate:enabled")
    assert "审批已通过" in page.inner_text("#actRisk")
    page.fill("#actTicket", "OTHER-CHANGE")
    assert "审批已通过" not in page.inner_text("#actRisk")
    assert page.locator("#execRawWrap").is_hidden()
    changed = inspect(False, "尚未通过审批")
    assert pending and approved and changed, (pending, approved, changed)
    original = page.input_value("#actTargetKey")
    page.select_option("#actTargetKey", index=2)
    assert not any(page.input_value("#" + field) for field in ("actTicket", "actApprover", "actReason"))
    page.select_option("#actTargetKey", original)
    assert page.input_value("#actTicket") == "OTHER-CHANGE"
    page.select_option("#actType", "health_check")
    assert not page.is_visible("#actTicketForm")
    with page.expect_response(api + "actions/validate") as readonly:
        page.click("#btnValidate")
    assert readonly.value.ok
    assert not {"ticket_id", "reason", "approver"}.intersection(readonly.value.request.post_data_json)
    page.wait_for_selector("#btnValidate:enabled")
    page.select_option("#actType", "stop")
    assert page.input_value("#actReason") == "本机检查" and page.input_value("#actApprover") == "林遥"
    print("Ticket drafts isolated by action and target, no ticket fields on health check PASS", flush=True)
    page.select_option("#actTargetKey", index=2)
    assert "尚未通过审批" not in page.inner_text("#actRisk")
    assert page.locator("#execRawWrap").is_hidden()
    assert "已选择动作和目标" in page.inner_text("#execMeta")
    print("Pending, approved, cancel, changed ticket, changed node and no execution PASS", flush=True)
