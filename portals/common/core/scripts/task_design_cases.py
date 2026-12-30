"""Create the four design examples in an isolated project through the task API."""
from datetime import date
import hashlib
import secrets

from playwright.sync_api import expect
from platform_admin_cases import post


def check_task_design(page, base, out):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin.users_repo import upsert_user

    pid = "task-qa"
    people = ["林遥", "顾南", "周晓雨", "徐帆"]
    for name in people[1:]:
        upsert_user(name, {"role": "user", "password": hashlib.sha256(secrets.token_bytes(32)).hexdigest()})

    def configure(enabled):
        env = dict(env_key="task_demo", label="验收专用", enabled=enabled)
        upsert_project(pid, dict(name="云岸来信", created_by=people[0], editors=people[1:], viewers=[],
                                 release_environments=[env], game_id=pid, status="active", server_mode="topology"))

    configure(True)
    page.set_viewport_size(dict(width=1440, height=900))
    route = f"/admin/projects/{pid}/tasks"
    url = base + route + "?env_key=development"
    assert page.goto(url).ok
    tasks = ["核对安卓渠道配置", "联机验证与断线重连", "整理版本验收记录", "检查项目文档权限"]
    ids = []
    for index, title in enumerate(tasks):
        payload = dict(title=title, env_key="development", assign_to_user=people[index],
                       end_time=date(date.today().year, 12, 30).isoformat())
        item = post(page, route + "/create", payload)["task_id"]
        ids.append(item)
        if index in (0, 2):
            status = "done" if index == 2 else "in_progress"
            rows = page.request.get(base + route + "/list").json()["tasks"]
            revision = next(t["revision"] for t in rows if t["id"] == item)
            changed = page.evaluate("""async ([path,status,expected_revision]) => {
                const response = await fetch(path, {method:'PUT', headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({status,expected_revision})});
                return response.ok;
            }""", [route + "/" + item, status, revision])
            assert changed
        for n in range(index + 1):
            post(page, route + "/" + item + "/comment", {"content": f"{title} · 第 {n+1} 条记录"})
    page.reload()
    cards = page.locator("#taskList > li.team-task")
    expect(cards).to_have_count(4)
    for i, title in enumerate(tasks):
        card = page.locator(f'[data-task-id="{ids[i]}"].team-task')
        for value in (title, people[i], "开发环境", "12 月 30 日", f"评论 ({i+1})"):
            expect(card).to_contain_text(value)
        assert bool(card.get_by_text("流转", exact=True).count()) == (i == 0)
    page.evaluate("document.fonts.ready")
    page.screenshot(path=out / "surface-34-1440.png")
    print("Four task cards, real dates, assignees, handoff grants and ten comments PASS", flush=True)

    first = cards.first
    page.fill("#taskFilter", tasks[0])
    checkbox = first.locator(".task-check")
    checkbox.click()
    print("First click selected after search", checkbox.is_checked(), flush=True)
    assert checkbox.is_checked()
    expect(page.locator("#btnBatchDelete")).to_be_visible()
    expect(page.locator("#btnBatchDelete")).to_contain_text("1")
    assert not page.locator(".task-filter-more").evaluate("node => node.open")
    assert page.is_hidden("#taskNext") and page.is_hidden("#taskPrevious")
    assert "共 1 条" in page.inner_text("#taskPageLabel")
    page.fill("#taskFilter", "")
    assert not checkbox.is_checked() and page.is_hidden("#btnBatchDelete")
    assert page.is_hidden("#taskPage")
    checkbox.check()
    cards.nth(1).locator(".task-check").check()
    expect(page.locator("#btnBatchDelete")).to_contain_text("2")
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert page.locator("#btnBatchDelete").evaluate("""el => {
            const box = el.getBoundingClientRect();
            return box.left >= 0 && box.right <= innerWidth && el.scrollWidth <= el.clientWidth;
        }"""), width
        if width in (1440, 375):
            name = "task-selection.png" if width == 1440 else "task-selection-375.png"
            page.screenshot(path=out / name)
    page.set_viewport_size(dict(width=1440, height=900))
    page.click("#btnBatchDelete")
    confirmation = page.locator("dialog.p7-confirm")
    expect(confirmation).to_contain_text(tasks[0])
    expect(confirmation).to_contain_text(tasks[1])
    confirmation.get_by_text("取消", exact=True).click()
    assert len(page.request.get(base + route + "/list").json()["tasks"]) == 4
    page.click("#btnViewThumb")
    assert page.is_hidden("#btnBatchDelete") and not page.locator(".task-check:checked").count()
    page.click("#btnViewList")
    print("One-page count, batch selection, confirmation cancel and view reset PASS", flush=True)
    first.get_by_text("编辑", exact=True).click()
    page.select_option("#editTaskEnv", "task_demo")
    save = page.locator("#editTaskModal .pm-modal-foot .pm-btn--primary")
    save.click()
    expect(first.locator(".task-environment")).to_have_text("验收专用")
    configure(False)
    page.reload()
    expect(first).to_contain_text("已停用，请重选")
    first.get_by_text("编辑", exact=True).click()
    expect(page.locator("#editTaskEnv")).to_have_value("task_demo")
    with page.expect_response(base + route + "/" + ids[0]) as invalid:
        save.click()
    assert invalid.value.status == 400 and "环境" in invalid.value.json()["error"]
    expect(save).to_be_visible()
    page.select_option("#editTaskEnv", "development")
    save.click()
    expect(first.locator(".task-environment")).to_have_text("开发环境")
    page.reload()
    expect(first.locator(".task-environment")).to_have_text("开发环境")
    print("Disabled environment preserved until explicit reselection and save PASS", flush=True)
