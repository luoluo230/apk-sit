"""Review and audit page checks, disposable platform_browser_gate DB only."""
import csv
from datetime import datetime, timedelta, timezone
import io
import secrets

from platform_admin_cases import post


def check_records(page, base, out):
    from data.approvals import list_approvals
    from data._store import APPROVALS_FILE
    from repositories.admin.shared_documents import edit

    def create(index, kind="version_publish"):
        return post(page, "/admin/approval/create", {
            "submission_id": secrets.token_hex(16), "type": kind, "target_id": f"版本-{index:02}", "project_id": "canvasqa",
            "reason": "测试环境" if index % 2 else "开发环境"})["id"]

    from repositories.admin.projects_repo import upsert_project
    upsert_project("canvasqa", {"name": "云岸来信", "created_by": "林遥", "status": "active"})
    for invalid in ("canvasqa-stale", "canvasq"):
        assert page.request.get(base + "/admin/approval?project_id=" + invalid).status == 404
        post(page, "/admin/approval/create", {"type": "version_publish", "project_id": invalid,
                                             "target_id": "失效项目"}, 404)
    assert not any(r["target_id"] == "失效项目" for r in list_approvals())
    post(page, "/admin/approval/create", {"type": "version_publish", "target_id": "缺少标识"}, 400)
    assert not any(r["target_id"] == "缺少标识" for r in list_approvals())
    print("Missing submission ID refused before creating approval PASS", flush=True)
    ids = [create(i) for i in range(55)]
    create(55, "delete_version")
    with edit((APPROVALS_FILE, list)) as (rows,):
        for index, hours in enumerate((1, 36, -2)):
            row = next(r for r in rows if r["id"] == ids[index])
            row["expires_at"] = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
    result = page.goto(base + "/admin/approval?project_id=canvasqa&type=version_publish&mine_page=999&pending_page=oops")
    assert result.ok and not page.locator("#approvalDetail").count()
    mine = page.locator("#apMineTable")
    pending = page.locator("#apPendingTable")
    assert pending.locator("tbody tr").count() == 8
    assert mine.locator("tbody tr").count() == 7 and "已过期" in mine.inner_text()
    assert "版本-55" not in pending.inner_text()
    page.get_by_label("待我审批分页").get_by_label("下一页").click()
    assert "pending_page=1" in page.url and "mine_page=6" in page.url
    mine.get_by_text("版本-00", exact=True).click()
    detail = page.locator("#approvalDetail")
    assert ids[0] in page.url and "版本-00" in detail.inner_text()
    back = detail.get_by_text("返回列表")
    target = back.evaluate("link => link.href")
    with page.expect_navigation(wait_until="domcontentloaded", timeout=20000) as returned:
        back.click()
    assert returned.value.ok and page.url == target and not detail.count()
    assert "版本-00" in mine.inner_text()
    response = page.reload(wait_until="domcontentloaded", timeout=20000)
    assert response.ok and page.url == target and not detail.count()
    assert "mine_page=6" in page.url and "pending_page=1" in page.url
    assert "版本-00" in mine.inner_text()
    page.select_option('[name="urgent"]', "1")
    with page.expect_navigation():
        page.locator(".record-filter button").click()
    page.locator(".ap-note").wait_for()
    assert page.input_value('[name="project_id"]') == "canvasqa"
    assert pending.locator("tbody tr").count() == 1 and "版本-00" in pending.inner_text(), pending.inner_text()
    assert mine.locator("tbody tr").count() == 1 and "版本-00" in mine.inner_text()
    with page.expect_navigation():
        pending.get_by_text("查看详情").click()
    detail.get_by_text("驳回", exact=True).click()
    page.locator("#approveComment").wait_for()
    page.keyboard.press("Escape")
    assert detail.get_by_text("驳回", exact=True).evaluate("el => document.activeElement === el")
    detail.get_by_text("驳回", exact=True).click()
    page.fill("#approveComment", "到期前驳回")
    with page.expect_navigation():
        page.locator("#decisionSubmit").click()
    assert "到期前驳回" in detail.inner_text() and not detail.locator("button").count()
    assert "暂无待审批" in pending.inner_text()
    with page.expect_navigation():
        page.locator(".record-filter a").click()
    page.screenshot(path=out / "pending.png")
    page.click("#newApproval")
    page.fill("#approvalTargetId", "重复操作检查")
    page.fill("#approvalReason", "保留说明")
    page.route("**/admin/approval/create", lambda route: route.abort(), times=1)
    page.click("#approvalCreate button")
    page.locator("#approvalFeedback.is-error").wait_for()
    assert page.input_value("#approvalReason") == "保留说明"

    def lose_receipt(route):
        saved = route.fetch()
        assert saved.ok and saved.json().get("id")
        route.abort()

    page.route("**/admin/approval/create", lose_receipt, times=1)
    page.locator("#approvalCreate button").click()
    page.locator("#approvalCreate button:enabled").wait_for()
    created = [r["id"] for r in list_approvals() if r["target_id"] == "重复操作检查"]
    assert len(created) == 1
    with page.expect_navigation():
        page.locator("#approvalCreate button").evaluate("el => {el.click();el.click()}")
    assert "重复操作检查" in detail.inner_text()
    found = [r["id"] for r in list_approvals() if r["target_id"] == "重复操作检查"]
    print("After lost HTTP receipt, approval count", len(found), flush=True)
    assert found == created and "approval_id=" + created[0] in page.url
    from data.notifications import get_notifications_for_user
    from data._store import AUDIT_LOG_FILE
    from repositories.admin.shared_documents import read
    notices = get_notifications_for_user("林遥", type_filter="approval_result")
    assert sum(n["related_id"] == created[0] for n in notices) == 1
    logs = [r for r in read(AUDIT_LOG_FILE) if r["action"] == "approval_create"]
    assert sum("重复操作检查" in r["details"] for r in logs) == 1
    request_key = next(r["submission_id"] for r in list_approvals() if r["id"] == created[0])
    conflict = dict(type="version_publish", target_id="不同申请", submission_id=request_key)
    post(page, "/admin/approval/create", conflict, 409)
    post(page, "/admin/approval/create", dict(conflict, submission_id="bad"), 400)
    assert not any(r["target_id"] == "不同申请" for r in list_approvals())
    print("One notification and audit after lost receipt, key collision and invalid key rejected PASS", flush=True)
    print("Independent page 2/7, filtered return, urgency, expired, reject, failed create and one retry PASS", flush=True)

    for url in ("/admin/audit-log?keyword=发起审批&page=bad&page_size=0", "/admin/approval"):
        assert page.goto(base + url).ok
        for width in (1920, 1440, 1280, 1024, 768, 390, 375):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (url, width)
            if width in (1440, 375):
                page.screenshot(path=out / f"{url.split('?')[0].split('/')[-1]}-{width}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    path = base + "/admin/audit-log"
    assert page.goto(path + "?page_size=invalid&page=bad").ok
    page.fill('[name="keyword"]', "发起审批")
    page.select_option('[name="user"]', "林遥")
    page.select_option('[name="action"]', "approval_create")
    page.fill('[name="date_from"]', "2020-01-01")
    page.fill('[name="date_to"]', "2099-12-31")
    with page.expect_navigation():
        page.locator(".record-filter button").click()
    pager = page.get_by_label("操作日志分页")
    assert "共 57 条" in pager.inner_text()
    assert not pager.get_by_label("上一页").get_attribute("href")
    pager.get_by_label("下一页").click()
    assert "page=1" in page.url and page.input_value('[name="keyword"]') == "发起审批"
    assert page.input_value('[name="date_from"]') == "2020-01-01"
    assert page.locator("tbody tr").count() == 8
    with page.expect_download() as event:
        page.locator(".record-heading .export").click()
    data = list(csv.reader(io.StringIO(event.value.path().read_text(encoding="utf-8-sig"))))
    assert len(data) == 58 and all(row[1:3] == ["林遥", "approval_create"] for row in data[1:])
    assert [row[3] for row in data[9:17]] == page.locator(".audit-details").all_inner_texts()
    page.goto(path + "?action=approval_create&page_size=8&page=100000")
    assert page.locator("tbody tr").count() == 1 and not pager.get_by_label("下一页").get_attribute("href")
    page.fill('[name="keyword"]', "找不到的操作")
    with page.expect_navigation():
        page.locator(".record-filter button").click()
    assert "暂无操作记录" in page.locator("tbody").inner_text()
    with page.expect_navigation():
        page.locator(".record-filter a").click()
    assert page.url == path and page.locator("tbody tr").count() == 8
    from audit_board_cases import check_invalid_dates
    check_invalid_dates(page, path)
    print("Audit invalid date and export rejection PASS", flush=True)
    print("Audit Chinese action, actor, date, invalid page, end, reset, all 57 CSV rows and page 2 PASS", flush=True)
