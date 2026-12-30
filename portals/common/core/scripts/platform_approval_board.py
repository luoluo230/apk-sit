"""Exercise cross-session review with real decisions on an isolated database."""
import hashlib
import secrets

from platform_admin_cases import post
from report_browser_cases import check_widths
from topology_browser_gate import login


def check_approval_board(browser, page, base, out):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin.users_repo import upsert_user

    def submit(actor, index, subject, kind="version_publish"):
        return post(actor, "/admin/approval/create", {
            "submission_id": secrets.token_hex(16), "type": kind, "target_id": subject, "project_id": f"review{index}",
            "reason": "测试环境" if index == 2 else "生产环境"})["id"]

    pending = page.locator("#apPendingTable")
    mine = page.locator("#apMineTable")
    own = ["灰度放量至 20%", "开发环境回滚", "版本发布 2.7.0"]
    others = ["安卓正式版 2.8.0", "版本回退 1.6.3", "测试渠道更新"]
    for i, name in enumerate(["云岸来信", "星野漫游", "风之原"]):
        upsert_project(f"review{i}", dict(name=name, created_by="林遥", status="active"))
    for i in (2, 1, 0):
        actor = ["顾南", "周晓雨", "徐帆"][i]
        password = secrets.token_urlsafe()
        upsert_user(actor, {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
        peer = browser.new_page()
        try:
            login(peer, base, password, actor)
            item = submit(page, i, own[i])
            action = "reject" if i == 1 else "approve"
            post(peer, f"/admin/approval/{item}/{action}", {"comment": "复核 " + actor})
            post(page, f"/admin/approval/{item}/approve", {}, 409)
            submit(peer, i, others[i], "version_rollback" if i == 1 else "version_publish")
        finally:
            peer.close()
    assert page.goto(base + "/admin/approval").ok
    assert pending.locator("tbody tr").count() == mine.locator("tbody tr").count() == 3
    assert pending.locator("td:nth-child(5)").all_inner_texts() == others
    assert pending.locator("td:nth-child(2)").all_inner_texts() == ["版本发布", "版本回退", "版本发布"]
    assert mine.locator("td:nth-child(3)").all_inner_texts() == own
    assert mine.locator(".record-tag").all_inner_texts() == ["已通过", "已拒绝", "已通过"]
    check_widths(page)
    page.set_viewport_size({"width": 1440, "height": 900})
    page.evaluate("document.fonts.ready")
    cards = page.locator(".record-card").evaluate_all(
        "els => els.map(el => [el.offsetLeft,el.offsetTop,el.offsetWidth,el.offsetHeight])")
    assert cards == [[264, 260, 1144, 294], [264, 576, 1144, 294]], cards
    page.screenshot(path=out / "surface-1-1440.png")
    page.select_option('[name="project_id"]', "review1")
    with page.expect_navigation():
        page.locator(".record-filter button").click()
    assert pending.locator("tbody tr").count() == mine.locator("tbody tr").count() == 1
    with page.expect_navigation():
        mine.get_by_text(own[1]).click()
    detail = page.locator("#approvalDetail")
    assert "复核 周晓雨" in detail.inner_text() and not detail.locator("button").count()
    with page.expect_navigation():
        detail.get_by_text("返回列表").click()
    assert page.input_value('[name="project_id"]') == "review1"
    with page.expect_navigation():
        page.locator(".record-filter a").click()
    assert page.url == base + "/admin/approval"
    assert pending.locator("tbody tr").count() == mine.locator("tbody tr").count() == 3
    print("Three projects, four sessions, decisions, stale conflicts, project filter, history and reset PASS")
    check_delayed_project(page, base)
    check_rollback_approval(page, base, out)


def check_delayed_project(page, base):
    from data.approvals import list_approvals

    def hold_response(route):
        response = route.fetch()
        locked = page.is_disabled("#approvalProjectId")
        assert locked and page.is_disabled("#approvalTargetId") and page.is_disabled("#approvalType")
        print("Approval project locked during POST", locked, flush=True)
        route.fulfill(response=response)

    page.click("#newApproval")
    page.select_option("#approvalProjectId", "review0")
    page.fill("#approvalTargetId", "延迟回执")
    page.route("**/admin/approval/create", hold_response, times=1)
    with page.expect_navigation() as target:
        page.locator("#approvalCreate button").click()
    matching = [row for row in list_approvals() if row["target_id"] == "延迟回执"]
    assert len(matching) == 1 and matching[0]["project_id"] == "review0"
    assert target.value.ok and "project_id=review0" in page.url, (target.value.status, page.url)
    assert "延迟回执" in page.locator("#approvalDetail").inner_text()
    print("Delayed response kept project, single request and matching detail PASS", flush=True)


def check_rollback_approval(page, base, out):
    from data.approvals import list_approvals

    root = "/admin/approval"
    create = root + "/create"
    kind = "version_rollback"
    initial = list_approvals()
    for body in ([], ["invalid"], {"type": kind, "target_id": "1.6.3"},
                 {"type": kind, "project_id": "review1", "target_id": " "},
                 {"type": kind, "project_id": "review1", "target_id": ["bad"]},
                 {"type": kind, "project_id": ["review1"], "target_id": "1.6.3"}):
        post(page, create, body, 400)
    assert list_approvals() == initial
    assert page.goto(base + root + "?type=" + kind).ok
    target = page.locator("#apPendingTable")
    assert target.locator("tbody tr").count() == 1
    with page.expect_navigation():
        target.get_by_text("查看详情").click()
    detail = page.locator("#approvalDetail")
    assert "版本回退 1.6.3" in detail.inner_text() and "不会自动回退" in detail.inner_text()
    detail.get_by_text("通过", exact=True).click()
    page.fill("#approveComment", "只核对审批单")
    with page.expect_navigation():
        page.click("#decisionSubmit")
    assert "已通过" in detail.inner_text() and "只核对审批单" in detail.inner_text()
    assert not detail.locator("button").count()
    assert "暂无待审批" in target.inner_text()
    page.click("#newApproval")
    page.select_option("#approvalType", kind)
    page.fill("#approvalTargetId", "1.6.4")
    page.click("#approvalCreate button")
    assert "需要选择所属项目" in page.inner_text("#approvalFeedback")
    assert page.locator("#approvalProjectId").evaluate("el=>el===document.activeElement")
    page.select_option("#approvalProjectId", "review1")
    page.fill("#approvalReason", "提交待复核")
    page.route("**/admin/approval/create", lambda r: r.abort(), times=1)
    page.click("#approvalCreate button")
    page.locator("#approvalFeedback").get_by_text("操作结果未知", exact=False).wait_for()
    assert page.is_enabled("#approvalProjectId") and page.is_enabled("#approvalType")
    assert page.input_value("#approvalReason") == "提交待复核"
    assert page.is_visible("#rollbackNotice")
    check_widths(page)
    with page.expect_navigation():
        page.click("#approvalCreate button")
    assert "1.6.4" in detail.inner_text() and "待审批" in detail.inner_text()
    assert "project_id=review1" in page.url and "type=version_rollback" in page.url
    rows = [row for row in list_approvals() if row["type"] == kind]
    assert len(rows) == 2 and all(row["project_id"] == "review1" for row in rows)
    assert sorted(row["status"] for row in rows) == ["approved", "pending"]
    own = next(row for row in rows if row["status"] == "pending")
    assert detail.locator("button").count() == 0
    for action in ("approve", "reject"):
        post(page, f"{root}/{own['id']}/{action}", {}, 403)
    assert next(row for row in list_approvals() if row["id"] == own["id"])["status"] == "pending"
    print("Own rollback review refused, no decision recorded PASS", flush=True)
    page.screenshot(path=out / "rollback-review.png")
    print("Rollback approval type, filter, decision, invalid inputs, offline retry and project scope PASS", flush=True)
