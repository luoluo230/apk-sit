"""Real HTTP order actions on disposable records, without deployment or notifications."""
import os


def install_order_assets(app):
    @app.get("/order-assets/<name>")
    def order_asset(name):
        if name in {"config.json", "code.json"}:
            return {"files": [{"path": name + ".bin"}]}
        if name in {"catalog.bin", "config.json.bin", "code.json.bin"}:
            return b"isolated order asset"
        return "", 404


def seed(base):
    from models.db import get_cursor
    from repositories.admin.projects_repo import upsert_project
    from repositories import release_orders
    from services.release.storage import _upsert_bundle, upsert_scope
    from services.release.scope_ids import build_scope_id

    pid = "orderqa"
    scope = dict(project_id=pid, scope_id=build_scope_id(pid, "testing", "1001", "android"),
                 env_key="testing", channel_id="1001", platform="android")
    upsert_project(pid, dict(name="发版验证", game_id="orderqa", game_key="local-gate", server_mode="topology", created_by="林遥", viewers=["发布观察员"], platforms=["android"]))
    upsert_scope({**scope, "active_bundle_id": "pkg-current"})
    now = "2026-12-29T12:00:00"
    plan = dict(release_strategy="gray", gray_ratio="10", gray_success_action="manual")
    previous = dict(platform="android", version_name="1.0.0", version_code="100",
                    rollout_percentage=100, min_client_version="1.0.0", max_client_version="1.0.0",
                    force_update=False, is_revoked=False, catalog_file_name="catalog.bin",
                    resource_relative_path="Testing/official/android/1.0.0",
                    catalog_url=base + "/order-assets/catalog.bin",
                    config_manifest_url=base + "/order-assets/config.json",
                    code_manifest_url=base + "/order-assets/code.json")
    for i, (oid, status) in enumerate([("previous", "verified"), ("current", "published"),
                                       ("review", "awaiting_approval"), ("pending", "draft")]):
        version = {"id": "orderqa::" + oid, "version_name": "1.0." + str(i), "version_code": str(100 + i)}
        release_orders.insert(order_id=oid, project_id=pid, env_key="testing", channel_id="1001",
                              platform="android", version=version, scope=scope, binding={}, status=status,
                              reason="浏览器实测", record_payload=plan if i == 1 else {}, actor="qa", now=now)
        with get_cursor() as cur:
            if i < 2:
                cur.execute("UPDATE release_orders SET bundle_id=? WHERE release_order_id=?", ("pkg-" + oid, oid))
                _upsert_bundle(cur, {**scope, **version, **plan, "release_order_id": oid, "bundle_id": "pkg-" + oid,
                                     "publish_status": "published" if i else "superseded", "published_at": now,
                                     "published_by": "qa", "client": {"rollout_percentage": 10, "platform": "android"} if i else previous,
                                     "server": {"network_profile_snapshot": {"gateway_ws": "ws://127.0.0.1:15050/ws/"}}})
            if oid == "review":
                cur.execute("INSERT INTO release_approvals (approval_id,release_order_id,status,note,created_at,updated_at) "
                            "VALUES (?,?,'pending','tier:qa',?,?)", ("approve1", oid, now, now))
    return scope["scope_id"]


def check_orders(page, base, out):
    from services.release.order_crud import get_release_order
    from services.release.storage import find_scope

    assert os.getenv("RELEASE_FEISHU_NOTIFY") == "0"
    sid = seed(base)
    page.set_default_timeout(31000)
    page.set_viewport_size({"width": 1440, "height": 900})

    def visit(oid):
        assert page.goto(base + "/admin/projects/orderqa/release-orders/" + oid).ok
        page.locator("#orderActions > .ui-primary").wait_for()

    def operate(action, *, more=False, cancel=False, reject=False):
        if more:
            page.locator("[data-toggle-order-more]").click()
        page.locator(f'#orderActions [data-next-action="{action}"]').click()
        dialog = page.locator("dialog[open]")
        dialog.wait_for()
        assert "orderqa" in dialog.inner_text() and "1001" in dialog.inner_text()
        if action == "rollback":
            assert "pkg-current" in dialog.inner_text() and "pkg-previous" in dialog.inner_text()
        if cancel:
            page.keyboard.press("Escape")
            page.locator(f'#orderActions [data-next-action="{action}"]:focus').wait_for()
            return
        if dialog.locator("input[required]:not([type=checkbox])").count():
            dialog.locator("input[required]:not([type=checkbox])").fill("隔离验证")
        dialog.locator("input[type=checkbox]").check()
        if out:
            page.screenshot(path=out / f"order-{action}.png")
        with page.expect_response(lambda r: r.url.endswith("/" + action) and r.request.method == "POST") as call:
            dialog.get_by_role("button", name="确认执行").click()
        response = call.value
        if reject:
            assert response.status == 400, response.status
            return response.json()
        assert response.ok, (action, response.status, response.text()[:150])
        result = response.json()["data"]
        print(action, result.get("status"), flush=True)
        return result

    visit("review")
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        if out and width in (1440, 375):
            page.screenshot(path=out / f"order-{width}.png", full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth"), width
    page.set_viewport_size({"width": 1440, "height": 900})
    operate("approve", cancel=True)
    assert get_release_order("orderqa", "review")["status"] == "awaiting_approval"
    approved = operate("approve")
    assert approved["status"] == "approved"
    assert any(e["payload"].get("note") == "隔离验证" for e in approved["events"])
    page.locator('#orderActions [data-next-action="publish"]').wait_for()
    operate("publish", cancel=True)
    message = page.evaluate("""async () => {
        try {
          await PortalUI.request("/api/projects/orderqa/release-orders/review/publish", {
            method:"POST", headers:{"Content-Type":"application/json"},
            body:JSON.stringify({expected_live:"previous-package"}),
          });
        } catch (e) { return e.message; }
    }""")
    assert "线上版本已变更" in message
    assert get_release_order("orderqa", "review")["status"] == "approved"
    assert "版本不存在" in operate("publish", reject=True)["error"]
    page.locator('#orderActions [data-next-action="precheck"]').wait_for()
    assert get_release_order("orderqa", "review")["status"] == "publish_failed"
    assert find_scope(sid)["active_bundle_id"] == "pkg-current"
    page.locator('#orderActions [data-next-action="precheck"]').click()
    page.locator("#orderEvents", has_text="预检失败").wait_for()
    assert get_release_order("orderqa", "review")["status"] == "precheck_failed"
    visit("pending")
    assert operate("cancel", more=True)["status"] == "cancelled"
    assert any(x["payload"].get("reason") == "隔离验证" for x in get_release_order("orderqa", "pending")["events"])
    visit("current")
    assert operate("expand-gray", more=True)["payload"]["gray_ratio"] == "100"
    page.locator("#orderEvents", has_text="灰度扩量").wait_for()
    assert operate("verify")["status"] == "verify_failed"
    page.locator(".p7-notice[data-tone=error]", has_text="验证失败").wait_for()
    page.locator("#orderEvents", has_text="验证失败").wait_for()
    assert operate("rollback", more=True)["release_order_id"] == "previous"
    assert find_scope(sid)["active_bundle_id"] == "pkg-previous"
    prior = get_release_order("orderqa", "current")
    assert prior["status"] == "rolled_back"
    assert [x["payload"]["reason"] for x in prior["events"] if x["event_type"] == "rolled_back"] == ["隔离验证"]
    visit("previous")
    verified = operate("verify")
    assert verified["status"] == "verified", str(verified["events"][:1])[:1500]
    response = page.request.get(base + "/api/public/runtime-bootstrap", params={
        "game_id": "orderqa", "game_key": "local-gate", "env_key": "testing",
        "channel": "1001", "platform": "android", "version_code": "100",
    })
    assert response.ok, response.status
    assert response.json()["active_bundle_id"] == "pkg-previous"
    assert response.json()["bootstrap"]["catalog_url"] == base + "/order-assets/catalog.bin"
    from order_runtime_cases import check_runtime_publish
    check_runtime_publish(page, base, sid, visit, operate)
    print("Approval, failed publish, precheck, cancel, rollout, verification, rollback and bootstrap passed", flush=True)


def check_order_viewer(page, base, password):
    import hashlib
    from repositories.admin.users_repo import upsert_user

    upsert_user("发布观察员", {"role": "user", "allowed_modules": ["projects"],
                            "password": hashlib.sha256(password.encode()).hexdigest()})
    viewer = page.context.browser.new_page()
    try:
        viewer.goto(base + "/login")
        viewer.locator("[name=username]").fill("发布观察员")
        viewer.locator("[name=password]").fill(password)
        with viewer.expect_response(lambda r: r.url.endswith("/login") and r.request.method == "POST"):
            viewer.locator("[name=password]").press("Enter")
        viewer.wait_for_load_state("load")
        link = base + "/admin/projects/orderqa/release-orders/review"
        assert viewer.goto(link).ok
        viewer.locator("#orderActions .ui-primary:disabled", has_text="仅可查看").wait_for(timeout=12000)
        assert not viewer.locator('a[href*="/release-orders/review/edit"]').count()
        assert viewer.request.get(link + "/edit").status == 403
        status = viewer.evaluate("""async () => {
            try { await PortalUI.request("/api/projects/orderqa/release-orders/review/cancel", {method:"POST"}); }
            catch (e) { return e.status; }
        }""")
        assert status == 403, status
        print("Read-only order viewer and denied mutations passed", flush=True)
    finally:
        viewer.close()
