"""Exercise scoped maintenance through the disposable Chrome site only."""
from urllib.parse import urlsplit

from playwright.sync_api import expect


def check_agent_scope(admin, tabs, base, out):
    from services.ops import storage
    from services.ops.topology_registry import _save_scope_agent_binding, _save_scope_service_binding

    root = base + "/api/ops-platform/"
    scope = dict(project_id="canvasqa", env_key="development")
    scopes = [scope, dict(scope, env_key="testing"), dict(scope, project_id="anotherqa")]
    targets = ["default-qa", "test-qa", "other-qa"]
    service = dict(service_id="same-service", node_id="same-node", service_type="gateway")
    data = dict(scope, agent_id="scope-0", **service)
    port = urlsplit(base).port
    url = base + "/admin/projects/canvasqa/agents?env_key=development"

    def post(tab, path, body, expected=200):
        res = tab.request.post(root + path, data=body)
        assert res.status == expected, (path, expected, res.status, res.text()[:250])
        return res.json()

    for idx, (owner, tid) in enumerate(zip(scopes, targets)):
        aid = f"scope-{idx}"
        record = dict(owner, agent_id=aid, device_id="same-device", host_name="127.0.0.1", port=port,
                      status="ONLINE", create_if_missing=True, services=[service])
        obj = post(admin, "agents/upsert", record)["agent"]
        assert obj["status"] != "ONLINE" and not obj["last_seen"] and obj["env_key"] == owner["env_key"]
        _save_scope_agent_binding(tid, "same-node", aid)
        _save_scope_service_binding(tid, "same-node", "same-service")
    from server_hub_cases import check_hub, check_events
    check_hub(admin, tabs, base, out)
    check_events(admin, tabs, base, out)
    post(admin, "agents/upsert", dict(data, agent_id="bad-port", port="bad", create_if_missing=True), 400)
    post(admin, "agents/cleanup-expired", {"project_id": "canvasqa"}, 400)
    post(admin, "agents/probe", dict(data, host_name="127.0.0.1", port=port+1), 409)
    jobs = storage._load_agent_jobs()
    storage._save_agent_jobs(jobs + [dict(job_id=f"scope-job-{n}", payload=owner, node_id="same-node",
                                         status="PENDING") for n, owner in enumerate(scopes)])
    for name in ("outside", "reader", "editor"):
        tab = tabs[name]
        expected = 403 if name == "outside" else 200
        response = tab.goto(url, wait_until="domcontentloaded", timeout=20000)
        assert response.status == expected, (name, response.status)
        for path in ("agent/jobs", "agent/detail", "agent/audit", "agents/devices", "agents"):
            res = tab.request.get(root + path, params=data)
            assert res.status == expected, (name, path, res.status, res.text()[:220])
            if expected == 200:
                assert "scope-1" not in res.text() and "scope-2" not in res.text(), path
                if path == "agent/jobs":
                    assert [j["job_id"] for j in res.json()["jobs"] if j["job_id"].startswith("scope-job")] == ["scope-job-0"]
        if name == "reader":
            with tab.expect_response(lambda r: "/agent/detail?" in r.url) as detail:
                tab.goto(base + "/admin/projects/canvasqa/agent-detail?agent_id=scope-0&env_key=development",
                         wait_until="domcontentloaded", timeout=20000)
            permissions = detail.value.json()["actions"]
            assert permissions and not any(permissions.values()), permissions
            tab.locator("#detailMetaLine").get_by_text("开发环境", exact=False).wait_for()
            tab.click('[data-tab="services"]')
            assert tab.locator("#detailEditBtn").is_disabled() and tab.locator("#detailRestartBtn").is_disabled()
            edit = tab.locator('#tab-services [data-service-action="edit"]').first
            assert edit.is_disabled() and edit.evaluate("el => getComputedStyle(el).cursor") == "not-allowed"
            expect(tab.locator("#detailEditBtn")).to_have_css("background-color", "rgb(238, 242, 247)", timeout=1500)
            assert tab.locator('#tab-services [data-service-action="logs"]').first.is_enabled()
            tab.screenshot(path=out / "agent-reader.png")
        if name != "editor":
            for path in ("agents/upsert", "agents/probe", "agents/restart", "agents/probe-all", "agents/probe-repair",
                         "agents/cleanup-expired", "services/upsert", "services/delete", "services/action"):
                post(tab, path, data, 403)
        else:
            for other in ("scope-1", "scope-2"):
                wrong = dict(data, agent_id=other, host_name="127.0.0.1", port=port)
                for path in ("agents/upsert", "agents/probe", "agents/restart", "services/upsert", "services/delete"):
                    post(tab, path, wrong, 409)
                post(tab, "services/action", wrong, 404)
                assert tab.request.get(root + "agent/detail", params=wrong).status == 404
            post(tab, "services/action", dict(data, topology_id="test-qa"), 409)
            post(tab, "services/action", dict(data, topology_id="default-qa", node_id="wrong"), 409)
            card = tab.locator(".agent-card").filter(has_text="same-device")
            card.wait_for()
            assert card.evaluate("""el => !el.classList.contains('is-unknown') ||
                getComputedStyle(el).borderLeftColor === 'rgb(152, 162, 179)'""")
            card.locator("[data-edit-row]").click()
            assert tab.input_value("#editAgentId") == "scope-0"
            tab.fill("#editDisplayName", "开发节点")
            with tab.expect_response(lambda r: r.url.endswith("/agents/upsert")) as result:
                tab.click("#btnSaveAgentEdit")
            assert result.value.json()["agent"]["display_name"] == "开发节点"
            with tab.expect_response(lambda r: r.url.endswith("/agents/probe")) as result:
                card.locator("[data-probe-row]").click()
            assert result.value.json()["probe_status"] == "PASS"
            tab.screenshot(path=out / "agent-edit.png")
            for path in ("agents/probe-all", "agents/probe-repair"):
                rows = post(tab, path, scope)["results"]
                assert [row["agent_id"] for row in rows if row["agent_id"].startswith("scope-")] == ["scope-0"]
            errors = []
            tab.on("console", lambda msg: errors.append(msg.text)
                   if msg.type == "error" and "[agent-detail]" in msg.text else None)
            tab.on("pageerror", lambda exc: errors.append(exc.stack))
            assets = {}

            def capture_scripts(response):
                if response.request.resource_type == "script":
                    assets[response.url] = response

            # Fetch this one document cold so validators cannot replace script bodies with 304s.
            dev = tab.context.new_cdp_session(tab)
            dev.send("Network.enable")
            dev.send("Network.setCacheDisabled", {"cacheDisabled": True})
            tab.on("response", capture_scripts)
            with tab.expect_response(lambda r: "/agent/detail?" in r.url) as result:
                tab.goto(base + "/admin/projects/canvasqa/agent-detail?agent_id=scope-0&env_key=development", wait_until="domcontentloaded", timeout=20000)
            assert "env_key=development" in result.value.url and result.value.ok
            from agent_lifecycle_cases import check_lifecycle
            assert result.value.json()["actions"]["can_edit"]
            assert "same-service" in [s["service_id"] for s in result.value.json()["services"]]
            tab.remove_listener("response", capture_scripts)
            dev.detach()
            check_lifecycle(tab, out, assets)
            assert not errors, errors
            assert post(tab, "services/delete", data)["removed_binding_nodes"] == ["default-qa::same-node"]
            post(tab, "services/upsert", data)
            _save_scope_service_binding("default-qa", "same-node", "same-service")
            reg = storage._load_agent_registry_v2()
            stale = reg["scope-0"]
            storage.save_agent_changes({"scope-0": dict(stale, last_seen="2026-12-29T00:00:00Z")})
            assert not storage.delete_agent_snapshots({"scope-0": stale})
            for idx in range(3):
                reg[f"scope-{idx}"]["last_seen"] = "2001-01-01T00:00:00Z"
            reg["no-time"] = dict(reg["scope-0"], agent_id="no-time", last_seen="invalid")
            storage._save_agent_registry_v2(reg)
            result = post(tab, "agents/cleanup-expired", scope)
            assert result["deleted_agent_ids"] == ["scope-0"], result
            assert result["removed_service_binding_count"] == result["removed_binding_count"] == 1
            reg = storage._load_agent_registry_v2()
            assert "scope-0" not in reg and {"scope-1", "scope-2", "no-time"} <= reg.keys(), sorted(reg)
            for i in (1, 2):
                key = targets[i] + "::same-node"
                assert storage._load_node_agent_bindings()[key] == f"scope-{i}"
                assert storage._load_node_service_bindings()[key] == "same-service"
        print("Agent scope", name, expected, "PASS", flush=True)
        tab.close()
    storage._save_agent_jobs(jobs)
