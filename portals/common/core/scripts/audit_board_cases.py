"""Dated fixtures and invalid filters against the isolated admin portal."""
import csv
import io
from urllib.parse import urlencode

from platform_admin_cases import post


def seed():
    from data._store import AUDIT_LOG_FILE
    from repositories.admin.shared_documents import append

    actors = ["林遥", "顾南", "周晓雨", "徐帆", "许安", "陆衡", "夏晨", "陈梦"]
    actions = ["project_member", "task_handoff", "jenkins_update", "system_settings_update",
               "version_publish", "approval_approve", "task_comment", "task_upload"]
    projects = ["云岸来信", "星野漫游", "风之原", "云岸来信", "星野漫游", "云岸来信", "风之原", "云岸来信"]
    times = ["29T16:08", "29T15:48", "29T15:02", "29T14:36", "29T14:19", "29T12:17", "29T10:18", "28T19:56"]
    details = ["顾南 · 管理员", "联机验证", "构建机 A", "会话超时时长", "2.8.0", "安卓正式版", "联机验证", "验收清单"]
    for n in reversed(range(20)):
        i = n % 8
        timestamp = times[i] if n < 8 else f"{27 - n:02}T08:00"
        append(AUDIT_LOG_FILE, dict(user=actors[i], action=actions[i], ip=f"192.0.2.{n + 1}",
            timestamp="2026-12-" + timestamp + ":00", details=projects[i] + "　/　" + details[i]))


def check_audit_board(page, base, out):
    from repositories.admin.shared_documents import append
    from data._store import AUDIT_LOG_FILE

    path = base + "/admin/audit-log"
    query = "?date_from=2026-12-01&date_to=2026-12-29"
    assert page.goto(path).ok
    post(page, "/admin/notifications/read-all", {})
    seed()
    assert page.goto(path + query).ok
    pager = page.get_by_label("操作日志分页")
    assert "共 20 条" in pager.inner_text()
    assert page.locator(".audit-details").count() == 8
    page.screenshot(path=out / "surface-2-1440.png")
    start = page.locator("[name=date_from]")
    end = page.locator("[name=date_to]")
    dates = page.locator(".audit-date span")
    assert dates.all_text_contents() == ["2026-12-01", "2026-12-29"]
    start.click(position={"x": 5, "y": 12})
    assert start.evaluate("el=>document.activeElement===el && getComputedStyle(el).opacity==='1'")
    end.focus()
    end.fill("2026-12-28")
    end.press("Tab")
    page.locator(".record-filter button").focus()
    assert dates.nth(1).inner_text() == "2026-12-28"
    end.fill("2026-12-29")
    page.locator(".record-filter button").focus()
    assert dates.nth(1).inner_text() == "2026-12-29"
    page.emulate_media(forced_colors="active")
    assert start.evaluate("el=>getComputedStyle(el).opacity==='1'")
    page.emulate_media(forced_colors="none")
    with page.expect_download() as downloaded:
        page.locator(".audit-page .export").click()
    rows = list(csv.reader(io.StringIO(downloaded.value.path().read_text(encoding="utf-8-sig"))))
    assert len(rows) == 21 and rows[1][2] == "project_member"
    assert [r[3] for r in rows[1:9]] == page.locator(".audit-details").all_inner_texts()
    check_invalid_dates(page, path)
    assert page.goto(path + "?date_from=2024-02-29&date_to=2024-02-29").ok
    assert not page.locator(".audit-details").count()
    page.fill('[name=date_from]', "2026-12-29")
    page.fill('[name=date_to]', "2026-12-29")
    with page.expect_navigation():
        page.locator(".record-filter button").press("Enter")
    assert page.locator(".audit-details").count() == 7
    assert page.goto(path + "?date_to=2026-12-28").ok
    assert "共 13 条" in pager.inner_text()
    for label in ("审批通过", "通过审批"):
        assert page.goto(path + query + "&" + urlencode({"keyword":label})).ok
        assert page.locator(".record-tag").all_inner_texts() == ["审批通过", "审批通过"]
    actor = "独立复核人员" * 8
    append(AUDIT_LOG_FILE, dict(user=actor, action="test_action", details="历史记录",
                                timestamp="2026-12-01T12:08:00", ip="192.0.2.26"))
    assert page.goto(path + query + "&" + urlencode({"user": actor})).ok
    assert page.locator(".audit-details").inner_text() == "历史记录"
    for width in (1920, 1440, 1280, 1024, 768, 390, 375):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator(".record-filter").evaluate("e=>e.scrollWidth<=e.clientWidth")
    check_revocation(page, base, path + query, path + "/export" + query)
    page.context.clear_cookies()
    assert page.request.get(path + "/export" + query, max_redirects=0).status in (302, 401, 403)
    print("Dated audit rows, CSV, duplicate, invalid, reversed, equal and open dates, long actor PASS", flush=True)


def check_invalid_dates(page, path):
    for bad in ("date_from=2025-02-29", "date_to=2026-12-29extra", "date_from=2026-03-02&date_to=2026-03-01",
                "date_to=2026-12-29&date_to=2026-12-28"):
        response = page.request.get(path + "/export?" + bad)
        assert response.status == 400 and "content-disposition" not in response.headers, (bad, response.status)
        assert page.goto(path + "?" + bad + "&keyword=项目").status == 400
        assert page.locator(".audit-page [role=alert]").is_visible()
        assert not page.locator(".audit-page .export, .audit-details").count()
        assert page.input_value("[name=keyword]") == "项目"
    with page.expect_navigation():
        page.locator(".record-filter a").click()
    assert page.url == path and page.locator(".audit-details").count() == 8



def check_revocation(page, base, path, export):
    import hashlib
    import secrets
    from repositories.admin.users_repo import upsert_user
    from topology_browser_gate import login

    viewer = page.context.browser.new_page()
    password = secrets.token_urlsafe()
    account = {"role": "user", "password": hashlib.sha256(password.encode()).hexdigest()}
    try:
        upsert_user("auditqa", dict(account, allowed_modules=["audit_log", "projects"]))
        login(viewer, base, password, "auditqa")
        assert viewer.goto(path).ok and viewer.request.get(export).ok
        upsert_user("auditqa", dict(account, allowed_modules=["projects"]))
        for url in (path, export):
            denied = viewer.request.get(url, max_redirects=0)
            assert denied.status == 403 and "content-disposition" not in denied.headers
        print("Audit page and download revoked in the existing session PASS", flush=True)
    finally:
        viewer.close()
