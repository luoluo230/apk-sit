"""Isolated deployment queue history in the actual workbench."""
from flask import session
from playwright.sync_api import expect


def check_deployments(page, browser, base, password, app, out):
    from topology_browser_gate import API, PROJECT, ENV, SCOPE, check_access
    from services.ops.server_deploy_dispatch import enqueue_deploy_server_artifact
    from services.ops.storage import _save_agent_jobs

    scope = dict(SCOPE, topology_id="default-qa")
    query = dict(scope, node_id="game-01")
    api = base + API + "topology/node/deployments"
    page.goto(base + f"/admin/projects/{PROJECT}/topologies/canvas?env_key={ENV}&topology_id=default-qa")
    page.click('[data-topology-left-tab="tools"]')
    page.click('[data-graph-node="game-01"]')
    trigger = page.locator("#btnInsDeployHistory")
    listing = page.locator("#deploymentHistoryList")
    trigger.click()
    expect(listing).to_have_text("该节点暂无部署记录")
    page.keyboard.press("Escape")
    expect(trigger).to_be_focused()

    with app.test_request_context("/"):
        session["user"] = "林遥"
        jobs = enqueue_deploy_server_artifact(
            **scope, server_release_id="SRO-inspector", actor="林遥",
            artifact=dict(artifact_id="qa", bundle_path="private-bundle", version_label="qa-1.0"),
            target_services=["game-01", "auth-01"],
        )
        original = jobs[0]
        older = dict(original, job_id="earlier", status="FAILED", created_at="2025-02-03T04:05:06Z",
                     payload=dict(original["payload"], version_label="qa-0.9", server_release_id="SRO-older"))
        other = []
        # Page past a full batch of more recent deployments to a different topology.
        for index, fields in enumerate([{"env_key": "testing"}, {"project_id": "anotherqa"},
                                        {"service_id": "auth-01"}] + [{"topology_id": "old-qa"}] * 51):
            other.append(dict(original, job_id=f"other-{index}", status="FAILED",
                              payload=dict(original["payload"], version_label="unrelated", **fields)))
        _save_agent_jobs([older] + other)
    result = page.request.get(api, params=query)
    assert result.status == 200 and "no-store" in result.headers["cache-control"], result.status
    rows = result.json()["entries"]
    assert [entry["version"] for entry in rows] == ["qa-1.0", "qa-0.9"], len(rows)
    assert all(set(row) == {"created_at", "status", "release_id", "version"} for row in rows)
    assert page.request.get(api, params=scope).status == 400
    assert page.request.get(api, params=dict(query, topology_id="other-qa")).status == 409
    assert page.request.get(api, params=dict(query, node_id="gone")).status == 404
    assert page.request.get(api + "?node_id=auth-01", params=query).status == 400
    assert len(page.request.get(api, params=dict(query, topology_id="old-qa")).json()["entries"]) == 20
    tabs = check_access(browser, base, password, canvas_ui=False)
    for name, tab in tabs.items():
        test = tab.request.get(api, params=query)
        assert test.status == (403 if name == "outside" else 200), (name, test.status)
        tab.close()
    print("Deployment history: scoped projection across 50+ jobs, stale links and access PASS", flush=True)

    page.route(api + "?*", lambda route: route.abort(), times=1)
    trigger.click()
    page.click("#retryDeploymentHistory")
    expect(listing).to_contain_text("SRO-older")
    expect(listing).to_contain_text("排队中")
    expect(listing).to_contain_text("失败")
    expect(listing).not_to_contain_text("unrelated")
    for width in (1600, 390):
        page.set_viewport_size(dict(width=width, height=900))
        box = page.locator("#nodeDeploymentHistory")
        assert box.evaluate("el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().x >= 15")
        page.screenshot(path=out / f"deployments-{width}.png")
    page.click("#closeDeploymentHistory")
    page.set_viewport_size(dict(width=1440, height=900))
    held = []
    page.route(api + "?*", lambda route: held.append(route), times=1)
    trigger.click()
    expect(listing).to_contain_text("正在加载")
    page.wait_for_function("() => document.querySelector('#nodeDeploymentHistory').open")
    page.keyboard.press("Escape")
    page.click('[data-graph-node="auth-01"]')
    trigger.click()
    expect(listing).to_contain_text("qa-1.0")
    with page.expect_response(lambda r: "node_id=game-01" in r.url and api in r.url):
        held[0].continue_()
    expect(listing).not_to_contain_text("SRO-older")
    expect(page.locator("#deploymentHistoryScope")).to_contain_text("auth-01")
    page.keyboard.press("Escape")
    print("Deployment dialog: empty, retry, focus, two widths and stale response PASS", flush=True)
