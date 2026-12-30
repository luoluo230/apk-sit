"""Populated message center on the disposable platform site."""
from datetime import datetime, timedelta
import hashlib

from platform_admin_cases import post
from report_browser_cases import check_widths
from topology_browser_gate import login

USER = "顾南"
SUBJECTS = ["待审批 · 安卓正式版 2.8.0", "联机验证任务已交接", "构建完成 · 安卓测试包", "新增项目成员",
            "下载链接已生成", "灰度放量申请已通过", "收到任务评论", "版本发布完成"]


def populate(page):
    from data.notifications import NOTIFICATIONS_FILE, add_notification, get_notifications_for_user
    from repositories.admin import shared_documents

    assert not get_notifications_for_user(USER)
    times = [(16, 8), (15, 48), (15, 2), (14, 36), (14, 19), (12, 17), (10, 18)]
    yesterday = datetime.now().replace(second=0, microsecond=0) - timedelta(days=1)
    dates = [yesterday.replace(hour=h, minute=m) for h, m in times]
    previous = yesterday.replace(hour=19, minute=56) - timedelta(days=1)
    dates.extend(previous - timedelta(minutes=i) for i in range(10))
    kinds = ["approval_result", "task_assign", "build_done", "project"]
    links = ["/admin/approval", "/admin/my-tasks", "/admin/infra-nodes", "/admin/projects"]
    stamps = {}
    for i, stamp in enumerate(dates):
        title = SUBJECTS[i] if i < len(SUBJECTS) else f"历史记录 {i}"
        key = add_notification(USER, kinds[i % 4], title, link=links[i % 4])
        stamps[key] = stamp.isoformat()
        if i >= 3:
            post(page, f"/admin/notifications/{key}/read", {})
    # Use the design's time of day, within the real retention window on every run.
    with shared_documents.edit((NOTIFICATIONS_FILE, list)) as (items,):
        for item in items:
            if item["id"] in stamps:
                item["created_at"] = stamps[item["id"]]
    return next(iter(stamps))


def check_retry(page, base, key):
    from data.notifications import get_notifications_for_user

    button = page.locator(f'[data-notice="{key}"]')
    path = base + f"/admin/notifications/{key}/read"
    requests = []

    def collect(request):
        if request.method == "POST" and request.url == path:
            requests.append(request.url)

    page.on("request", collect)
    page.route(path, lambda route: route.abort(), times=1)
    button.click()
    page.get_by_text("标记失败，请重试").wait_for()
    assert button.evaluate("e => document.activeElement === e")
    assert not get_notifications_for_user(USER)[0]["read_at"]
    with page.expect_navigation():
        button.evaluate("e => { e.click(); e.click(); }")
    page.remove_listener("request", collect)
    assert requests == [path, path]
    assert next(item["read_at"] for item in get_notifications_for_user(USER) if item["id"] == key)
    assert page.reload().ok and page.locator(".notice-page tr.is-unread").count() == 2
    assert page.locator(".ops-shell-icon-button span").inner_text() == "2"


def check_filters(page, url):
    from data.notifications import add_notification

    page.emulate_media(forced_colors="active")
    assert page.locator("#noticeType").evaluate("el => getComputedStyle(el).appearance !== 'none'")
    with page.expect_navigation():
        page.select_option("#noticeType", "task_comment")
    page.get_by_text("暂无通知", exact=True).wait_for()
    page.emulate_media(forced_colors="none")
    kind = "后台回执测试" * 5
    add_notification(USER, kind, "A" * 340, link="/admin/approval")
    assert page.goto(url).ok
    with page.expect_navigation():
        page.select_option("#noticeType", kind)
    assert page.locator(".notice-page tbody tr").count() == 1
    for width in (1440, 1280, 981, 768, 375, 320):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.locator(".notice-page").evaluate("""section => {
            const select = section.querySelector('#noticeType');
            const scroller = section.querySelector('.record-scroll');
            return document.documentElement.scrollWidth <= innerWidth &&
                select.getBoundingClientRect().right <= section.getBoundingClientRect().right &&
                (innerWidth < 760 || scroller.scrollWidth <= scroller.clientWidth) &&
                [...section.querySelectorAll('td')].every(el => el.scrollWidth <= el.clientWidth + 1);
        }"""), width


def check_notifications(page, base, password, out):
    from repositories.admin.users_repo import upsert_user

    upsert_user(USER, {"role": "admin", "password": hashlib.sha256(password.encode()).hexdigest()})
    login(page, base, password, USER)
    first = populate(page)
    url = base + "/admin/notifications"
    assert page.goto(url).ok
    rows = page.locator(".notice-page tbody tr")
    assert rows.locator("td:nth-child(3)").all_inner_texts() == SUBJECTS
    assert page.locator(".notice-page tr.is-unread").count() == 3
    pager = page.get_by_label("消息分页")
    assert "共 17 条" in pager.inner_text()
    check_widths(page)
    page.set_viewport_size(dict(width=1440, height=900))
    page.screenshot(path=out / "surface-9-1440.png")
    with page.expect_navigation():
        pager.get_by_label("第 3 页").click()
    assert rows.count() == 1 and "历史记录 16" in rows.inner_text()
    with page.expect_navigation():
        pager.get_by_label("第 1 页").click()
    check_retry(page, base, first)
    check_filters(page, url)
    print("17 messages, paging, retry, persisted unread count, filters and long content PASS", flush=True)
