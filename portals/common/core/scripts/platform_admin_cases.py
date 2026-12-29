"""Extra administrative checks for platform_browser_gate's disposable site."""

import csv
import io
import secrets


def post(page, path, data, status=200):
    result = page.evaluate("""async ([path,data]) => {
      const res = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
                                        body:JSON.stringify(data)});
      return [res.status, res.ok ? await res.json() : null];
    }""", [path, data])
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


def check_expiry_and_audit(page, base, out, pid):
    from repositories.admin.approvals_repo import find_approval
    from data.approvals import get_approved_approval, approval_records_db

    def create(target):
        return post(page, "/admin/approval/create", {
            "type": "version_publish", "target_id": target, "project_id": pid})["id"]

    expired = create("expired-qa")
    find_approval(expired)["expires_at"] = "2000-01-01T00:00:00Z"
    post(page, f"/admin/approval/{expired}/approve", {}, 409)
    assert not approval_records_db.get(expired)
    page.goto(base + "/admin/approval?project_id=" + pid)
    assert page.locator("tr").filter(has_text="expired-qa").count() == 1
    assert "已过期" in page.locator("tr").filter(has_text="expired-qa").inner_text()
    page.screenshot(path=out / "expired.png")
    aid = create("approved-qa")
    post(page, f"/admin/approval/{aid}/approve", {})
    assert get_approved_approval("version_publish", "approved-qa")
    find_approval(aid)["expires_at"] = "2000-01-01T00:00:00Z"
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
    check_expiry_and_audit(page, base, out, pid)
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
    }""", {"name": "隔离验收产品", "project_id": pid, "id": "qa-product"})
    assert product.get("id") == "qa-product", product.get("status")
    for path in ("project", "projects/list", "projects/get/" + pid, "projects/user-options",
                 "projects/validate-username?username=" + username, "users/list", "users/get/" + username,
                 "rbac/users/" + username, f"projects/{pid}/tasks/list"):
        result = page.request.get(base + "/admin/" + path)
        assert result.ok and "json" in result.headers["content-type"], (path, result.status)
        assert isinstance(result.json(), (list, dict)), path
        print("GET", path, result.status, flush=True)
    check_platform_readback(page, peer, base, out, pid, username)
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
