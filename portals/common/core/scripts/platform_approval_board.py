"""Exercise cross-session review with real decisions on an isolated database."""
import hashlib
import secrets

from platform_admin_cases import post
from report_browser_cases import check_widths
from topology_browser_gate import login


def check_approval_board(browser, page, base, out):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin.users_repo import upsert_user

    def submit(actor, index, subject):
        return post(actor, "/admin/approval/create", {
            "type": "version_publish", "target_id": subject, "project_id": f"review{index}",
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
            submit(peer, i, others[i])
        finally:
            peer.close()
    assert page.goto(base + "/admin/approval").ok
    assert pending.locator("tbody tr").count() == mine.locator("tbody tr").count() == 3
    assert pending.locator("td:nth-child(5)").all_inner_texts() == others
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
