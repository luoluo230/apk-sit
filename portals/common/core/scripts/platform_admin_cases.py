"""Extra administrative checks for platform_browser_gate's disposable site."""

import csv
import io
import secrets


def post(page, path, data, status=200):
    return mutate(page, "POST", path, data, status)


def mutate(page, method, path, data, status):
    result = page.evaluate("""async ([method,path,data]) => {
      const res = await fetch(path, {method, headers:{'Content-Type':'application/json'},
                                        body:data == null ? undefined : JSON.stringify(data)});
      return [res.status, res.ok ? await res.json() : null];
    }""", [method, path, data])
    assert result[0] == status, (path, result[0], status)
    return result[1]


def check_transfer(page, base):
    from repositories.admin.users_repo import get_user, verify_password

    page.goto(base + "/admin/users")
    password = secrets.token_urlsafe()
    data = f"username,password,role\nimportqa,{password},user\nimportqa,{password},admin\n"
    for contents, status in [(b"username,role\ninvalid,user\n", 400), (data.encode(), 200)]:
        with page.expect_response("**/admin/users/import") as event:
            page.set_input_files("#importFile", {"name": "qa.csv", "mimeType": "text/csv", "buffer": contents})
        assert event.value.status == status, event.value.status
    result = event.value.json()
    assert (result["created"], result["skipped"]) == (1, 1)
    assert get_user("importqa")["role"] == "user" and verify_password("importqa", password)
    export = page.request.get(base + "/admin/users/export")
    assert export.ok and password.encode() not in export.body()
    rows = list(csv.reader(io.StringIO(export.body().decode("utf-8-sig"))))
    assert [r[:2] for r in rows if r[0] == "importqa"] == [["importqa", "user"]]
    print("CSV headers, duplicate and export", flush=True)


def check_expiry_and_audit(page, peer, base, out, pid):
    from data.approvals import get_approved_approval, approval_records_db
    from data._store import APPROVALS_FILE
    from repositories.admin.shared_documents import edit

    def expire(aid):
        with edit((APPROVALS_FILE, list)) as (rows,):
            next(row for row in rows if row["id"] == aid)["expires_at"] = "2000-01-01T00:00:00Z"

    def create(target):
        return post(page, "/admin/approval/create", {
            "submission_id": secrets.token_hex(16), "type": "version_publish", "target_id": target, "project_id": pid})["id"]

    expired = create("expired-qa")
    expire(expired)
    post(page, f"/admin/approval/{expired}/approve", {}, 409)
    assert not approval_records_db.get(expired)
    page.goto(base + "/admin/approval?project_id=" + pid)
    assert page.locator("tr").filter(has_text="expired-qa").count() == 1
    assert "已过期" in page.locator("tr").filter(has_text="expired-qa").inner_text()
    page.screenshot(path=out / "expired.png")
    aid = create("approved-qa")
    link = "/admin/approval?approval_id=" + aid
    assert peer.request.get(base + "/admin/approval?project_id=" + pid).status == 403
    post(peer, "/admin/approval/create", {"project_id": pid, "type": "version_publish", "target_id": "越界申请"}, 403)
    assert peer.request.get(base + link).status == 403
    assert page.request.get(base + link + "-stale").status == 404
    page.reload()
    row = page.locator("#apPendingTable tr").filter(has_text="approved-qa")
    row.get_by_role("link", name="查看详情").click()
    assert "approved-qa" in page.locator("#approvalDetail").inner_text()
    page.locator("#approvalDetail").get_by_text("驳回", exact=True).click()
    page.locator("#approveModal").get_by_text("取消", exact=True).click()
    assert not approval_records_db.get(aid)
    page.locator("#approvalDetail").get_by_text("通过", exact=True).click()
    page.fill("#approveComment", "同意隔离验证")
    endpoint = f"**/admin/approval/{aid}/approve"
    page.route(endpoint, lambda route: route.abort(), times=1)
    page.click("#decisionSubmit")
    page.locator("#decisionError").get_by_text("已保留意见", exact=False).wait_for()
    assert page.input_value("#approveComment") == "同意隔离验证"
    with page.expect_response(endpoint) as decided:
        page.click("#decisionSubmit")
    assert decided.value.ok
    page.wait_for_function("document.querySelector('#approvalDetail')?.innerText.includes('同意隔离验证')")
    page.goto(base + "/admin/notifications?type=approval_result")
    page.locator(f'a[href="{link}"]').filter(has_text="审批已通过").click()
    assert "同意隔离验证" in page.locator("#approvalDetail").inner_text()
    page.screenshot(path=out / "approval-detail.png")
    assert get_approved_approval("version_publish", "approved-qa")
    expire(aid)
    assert not get_approved_approval("version_publish", "approved-qa")
    query = "?action=approval_approve&keyword=" + aid
    res = page.request.get(base + "/admin/audit-log/export" + query)
    rows = list(csv.reader(io.StringIO(res.body().decode("utf-8-sig"))))
    assert res.ok and len(rows) == 2 and rows[1][0] and rows[1][1:4] == ["林遥", "approval_approve", aid]
    page.goto(base + "/admin/audit-log" + query)
    assert aid in page.locator("body").inner_text()
    page.screenshot(path=out / "audit-filter.png")
    print("expired pending and approval, audit export and filter", flush=True)


def check_admin_cases(page, peer, base, out, pid, username):
    check_transfer(page, base)
    check_expiry_and_audit(page, peer, base, out, pid)
    doc = post(page, "/docs", {"title": "隔离验收文档", "content": "可见范围", "project_id": pid})
    url = "/docs/" + doc["id"]
    assert peer.request.get(base + url).status == 403
    post(page, url + "/permissions", {"user": username, "role": "viewer"})
    assert peer.goto(base + url).ok and "隔离验收文档" in peer.locator("body").inner_text()
    assert peer.request.get(base + url + "/edit").status == 403
    peer.screenshot(path=out / "document-reader.png")
    print("document viewer access and edit refusal", flush=True)
    path = "/admin/reports/templates"
    data = {"name": "验收报表", "project_id": pid}
    post(peer, path, data, 403)
    post(page, path, {**data, "project_id": pid + "x"}, 400)
    tid = post(page, path, data)["id"]
    path = "/admin/reports/run/" + tid
    assert peer.request.get(base + path).status == 403
    peer.goto(base + "/admin/reports")
    assert "验收报表" not in peer.locator("body").inner_text()
    page.goto(base + "/admin/reports?project_id=" + pid)
    with page.expect_download() as download:
        page.locator(f'a[href="{path}"]').click()
    assert "下载次数" in download.value.path().read_text(encoding="utf-8-sig")
    page.reload()
    page.screenshot(path=out / "reports.png")
    print("project report restrictions and download", flush=True)
    page.goto(base + "/admin/products/new")
    product = page.evaluate("""async data => {
        const res = await fetch('/admin/products', {method: 'POST', body: new URLSearchParams(data)});
        return res.ok ? await res.json() : {status: res.status};
    }""", {"name": "隔离验收产品", "project_id": pid, "id": "qa-product", "draft_id": "qa-product"})
    assert product.get("id") == "qa-product", product.get("status")
    for path in ("project", "projects/list", "projects/get/" + pid, "projects/user-options",
                 "projects/validate-username?username=" + username, "users/list", "users/get/" + username,
                 "rbac/users/" + username, f"projects/{pid}/tasks/list"):
        result = page.request.get(base + "/admin/" + path)
        assert result.ok and "json" in result.headers["content-type"], (path, result.status)
        assert isinstance(result.json(), (list, dict)), path
        print("GET", path, result.status, flush=True)
    check_platform_readback(page, peer, base, out, pid, username)
    from task_browser_cases import check_tasks
    check_tasks(page, peer, base, out, pid, username)
    return url


def check_platform_readback(page, peer, base, out, pid, username):
    from urllib.parse import urlencode
    prefix = f"/admin/projects/{pid}/version-groups/"
    scope = {"platform": "ios", "env_key": "development", "version_name": "2.1.0"}
    post(page, prefix + "create", scope)
    url = base + prefix + "build-config?" + urlencode(scope)
    with page.expect_response("**/version-groups/platform-config?**") as data:
        page.goto(url)
    assert data.value.ok
    page.click('[data-section-tab="artifact"]')
    page.fill("#iosTeamIdInput", "TESTTEAM01")
    with page.expect_response("**/version-groups/platform-config") as update:
        page.click("#btnSaveBuildConfig")
    assert update.value.ok
    member = {"username": username, "previous": "", "role": "viewer"}
    post(page, "/admin/projects/update", {"id": pid, "member_change": member})
    peer.goto(url)
    peer.wait_for_function("document.querySelector('#iosTeamIdInput').value === 'TESTTEAM01'")
    peer.click('[data-section-tab="artifact"]')
    assert peer.is_disabled("#iosTeamIdInput") and peer.is_disabled("#btnSaveBuildConfig")
    peer.screenshot(path=out / "ios-readonly.png")
    member.update(previous="viewer", role="remove")
    post(page, "/admin/projects/update", {"id": pid, "member_change": member})
    assert peer.request.get(url).status == 403
    print("iOS group write, viewer readback, removal", flush=True)


def check_directory(page, base, out):
    from repositories.admin.users_repo import get_user
    names = ["顾南", "周晓雨", "徐帆", "许安", "陆衡", "夏晨", "陈梦", "qa-'<样本>", *[f"验收{i}" for i in range(8)]]
    for name in names:
        post(page, "/admin/users/create", {"username": name, "password": secrets.token_urlsafe(),
                                         "role": "user", "allowed_modules": ["projects", "docs"]})
    post(page, "/admin/users/update", {"username": "夏晨", "disabled": True})
    page.goto(base + "/admin/users")
    table = page.locator("#usersTable")
    rows = table.locator("tr[data-username]")
    search = page.locator("#userSearch")
    pager = page.locator(".account-pager")
    pager.get_by_text("共 18 条").wait_for()
    assert rows.count() == 8 and pager.get_by_label("上一页").is_disabled()
    assert not table.locator('[data-username="admin"] button').count()
    assert page.locator("#importFile").is_hidden()
    assets = page.evaluate("""performance.getEntriesByType('resource').map(r=>new URL(r.name).pathname)""")
    assert "/static/project_ui/pm-modal.css" in assets
    assert not any(path.endswith(("ops_workspace_pages.css", "project_environment_detail.css",
                                  "pm-kpi.css", "pm-table.css", "pm-drawer.css",
                                  "pm-filter-bar.css", "pm-stepper.css")) for path in assets)
    capture = page.screenshot(path=out / "directory.png", timeout=15000)
    (out / "surface-19-1440.png").write_bytes(capture)
    for width in (1920, 1440, 1280, 1024, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width in (1440, 375):
            if width == 1440:
                print(page.evaluate("""() => ['.account-heading','.account-filter','.account-card',
                    '.account-scroll th','.account-scroll td','.account-pager'].map(s => {
                    const e=document.querySelector(s), r=e.getBoundingClientRect();
                    return [s,r.x,r.y,r.width,r.height]})"""), flush=True)
            summary = rows.last.locator("summary")
            summary.click()
            menu = rows.last.locator(".account-menu")
            menu.wait_for()
            page.wait_for_function("""() => document.querySelector('details[open] .account-menu')?.style.top""")
            rect = menu.bounding_box()
            assert rect["x"] >= 0 and rect["x"] + rect["width"] <= width and rect["y"] + rect["height"] <= 900, rect
            page.screenshot(path=out / f"menu-{width}.png", timeout=15000)
            page.keyboard.press("Escape")
            assert not menu.is_visible() and summary.evaluate("el => el === document.activeElement")
    page.set_viewport_size({"width": 1440, "height": 900})
    pager.get_by_label("下一页").click()
    assert rows.count() == 8
    pager.get_by_label("下一页").click()
    assert rows.count() == 2 and pager.get_by_label("下一页").is_disabled()
    search.fill("普通用户")
    assert rows.count() == 8 and pager.get_by_label("上一页").is_disabled()
    search.fill("无匹配样本")
    assert "没有匹配" in table.inner_text()
    search.fill("qa-")
    assert rows.count() == 1 and rows.locator("strong").inner_text() == names[7]
    search.fill("")
    delayed = []
    url = "**/admin/users/get/**"
    page.route(url, lambda route: delayed.append(route) if not delayed else route.continue_())
    for name in names[:2]:
        table.locator(f'[data-username="{name}"] [data-action="edit"]').click()
        if name == names[0]:
            page.wait_for_timeout(80)
            assert delayed
    page.locator("#editUserModal").wait_for()
    with page.expect_response(url):
        delayed[0].continue_()
    page.wait_for_load_state("networkidle")
    page.unroute(url)
    assert page.locator("#editUserName").inner_text() == names[1]
    page.check('#editModulesList input[value="reports"]')
    with page.expect_response("**/admin/users/update") as response:
        page.click('button[onclick="saveEditUser()"]')
    assert response.value.ok
    assert "reports" in get_user(names[1])["allowed_modules"]
    assert "reports" not in get_user(names[0])["allowed_modules"]
    page.route("**/admin/users/list", lambda route: route.abort(), times=1)
    page.reload()
    table.get_by_text("重试").click()
    pager.get_by_text("共 18 条").wait_for()
    print("Directory 7 widths, paging, menu, literal name, reversed reads, permission writeback and retry PASS", flush=True)

    search.fill("顾南")
    row = table.locator('[data-username="顾南"]')

    def pick(action):
        row.locator("summary").click()
        row.locator(f'[data-action="{action}"]').click()

    page.route("**/admin/users/update", lambda route: route.abort(), times=1)
    pick("toggle")
    page.locator(".p7-notice[role=alert]").get_by_text("关闭").first.wait_for()
    assert not get_user(names[0]).get("disabled")
    assert "正常" in row.inner_text()
    page.locator(".p7-notice[role=alert]").get_by_text("关闭").first.click()
    for disabled in (True, False):
        with page.expect_response("**/admin/users/update") as changed:
            pick("toggle")
        assert changed.value.ok
        row.get_by_text("停用" if disabled else "正常", exact=True).wait_for()
        assert bool(get_user(names[0])["disabled"]) == disabled
    pick("delete")
    dialog = page.locator("dialog.p7-confirm")
    assert names[0] in dialog.inner_text()
    dialog.get_by_text("取消").click()
    assert get_user(names[0])
    pick("delete")
    with page.expect_response("**/admin/users/delete/*") as removed:
        dialog.get_by_role("button", name="删除", exact=True).click()
    assert removed.value.ok and not get_user(names[0])
    table.get_by_text("没有匹配", exact=False).wait_for()
    print("Offline write rejected, disable, enable, cancel, delete and readback PASS", flush=True)
    check_concurrent_account_creation(page)


def check_concurrent_account_creation(page):
    from repositories.admin.users_repo import list_users, verify_password

    name = "same-name-qa"
    passwords = [secrets.token_urlsafe() for _ in range(2)]
    result = page.evaluate("""async ([username, first, second]) => {
      const csv = new FormData();
      const text = ["username,password,role", username+","+second+",user",
                    username+","+second+",admin", "other-qa,"+second+",user"].join(String.fromCharCode(10));
      csv.append("file", new Blob([text], {type:"text/csv"}), "accounts.csv");
      const [single, batch] = await Promise.all([
        fetch("/admin/users/create", {method:"POST", headers:{"Content-Type":"application/json"},
              body:JSON.stringify({username,password:first,role:"admin"})}),
        fetch("/admin/users/import", {method:"POST", body:csv})
      ]);
      const data = await batch.json();
      return [single.status, batch.status, data.created, data.skipped];
    }""", [name, *passwords])
    assert result in ([200, 200, 1, 2], [409, 200, 2, 1]), result
    winner = int(result[0] == 409)
    rows = list_users()
    assert rows[name]["role"] == ("user" if winner else "admin")
    assert rows["other-qa"]["role"] == "user"
    assert verify_password(name, passwords[winner]) and not verify_password(name, passwords[1-winner])
    post(page, "/admin/users/create", {"username": name, "password": passwords[1-winner]}, 409)
    assert verify_password(name, passwords[winner])
    print("Concurrent account and CSV, one winner, counts and unchanged role/password PASS", result, flush=True)
