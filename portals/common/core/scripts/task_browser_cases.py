"""Chrome task and notification checks for the disposable platform site."""
from platform_admin_cases import post


def check_tasks(page, peer, base, out, pid, username):
    from data.notifications import get_notifications_for_user
    from services.admin.global_search_service import search_admin_content

    path = f"/admin/projects/{pid}/tasks"
    member = {"username": username, "previous": "", "role": "editor"}
    post(page, "/admin/projects/update", {"id": pid, "member_change": member})
    post(page, path + "/missing/handoff", {"passed_to_user": username}, 404)
    post(page, path + "/missing/update-status", {"status": "done"}, 404)
    post(page, path + "/create", {"title": "错误负责人", "assign_to_user": "absent"}, 400)
    for n in range(21):
        post(page, path + "/create", {"title": f"分页任务 {n}", "assign_to_user": username})
    title = "客户端联调复核"
    tid = post(page, path + "/create", {"title": title, "assign_to_user": "林遥"})["task_id"]
    item = path + "/" + tid
    deep = path + "?task_id=" + tid
    selector = f'#taskList > li[data-task-id="{tid}"]'

    def current():
        tasks = page.request.get(base + path + "/list").json()["tasks"]
        return next(t for t in tasks if t["id"] == tid)

    page.goto(base + path)
    page.locator("#taskNext:enabled").wait_for()
    assert page.locator("#taskList>li").count() == 20 and page.is_disabled("#taskPrevious")
    page.click("#taskNext")
    page.reload()
    card = page.locator(selector)
    card.wait_for()
    assert page.is_disabled("#taskNext") and not page.is_visible("#taskRetry")
    page.fill("#taskFilter", "不存在的关键字")
    page.locator("#taskList .studio-empty").wait_for()
    page.fill("#taskFilter", title)
    page.reload()
    card.wait_for()
    assert page.input_value("#taskFilter") == title
    handoff = card.get_by_role("button", name="流转", exact=True)
    handoff.click()
    page.select_option("#handoffModalSelect", username)
    page.locator("#handoffModal").get_by_text("取消", exact=True).click()
    assert current()["current_assignee"] == "林遥"
    handoff.click()
    confirm = page.locator("#handoffModal").get_by_text("确认", exact=True)
    confirm.click()
    page.locator("#handoffError").get_by_text("请选择流转对象").wait_for()
    page.select_option("#handoffModalSelect", username)
    page.route("**/" + tid + "/handoff", lambda route: route.abort(), times=1)
    confirm.click()
    page.locator("#handoffError").get_by_text("无法确认", exact=False).wait_for()
    assert current()["current_assignee"] == "林遥"
    assert page.input_value("#handoffModalSelect") == username
    with page.expect_response("**/" + tid + "/handoff") as saved:
        confirm.click()
    assert saved.value.ok
    assert current()["current_assignee"] == username
    post(page, item + "/handoff", {"passed_to_user": username}, 403)
    post(page, item + "/update-status", {"status": "done"}, 403)
    notices = [n for n in get_notifications_for_user(username) if n.get("related_id") == tid]
    assert len(notices) == 1 and notices[0]["link"] == deep
    assert search_admin_content(title, username)["tasks"][0]["link"] == deep
    print("Task transfer, validation, cancellation, retry, previous assignee denied PASS", flush=True)

    peer.set_default_timeout(9000)
    peer.goto(base + "/admin/notifications?type=task_assign")
    peer.get_by_text("下一页", exact=True).click()
    assert "page=2" in peer.url and peer.get_by_text("下一页", exact=True).is_disabled()
    peer.get_by_text("上一页", exact=True).click()
    link = peer.locator(f'a[href="{deep}"]')
    mark = peer.locator("tr").filter(has=link).get_by_text("标为已读", exact=True)
    peer.route("**/notifications/*/read", lambda route: route.abort(), times=1)
    mark.click()
    peer.get_by_text("标记失败，请重试").wait_for()
    with peer.expect_navigation():
        mark.click()
    assert next(n for n in get_notifications_for_user(username) if n.get("related_id") == tid)["read_at"]
    peer.get_by_text("下一页", exact=True).click()
    link.click()
    peer.locator(selector).wait_for()
    assert peer.evaluate("document.activeElement.dataset.taskId") == tid
    peer.screenshot(path=out / "task-focus.png")
    peer.locator(selector).get_by_text("标记状态", exact=True).click()
    peer.select_option("#statusModalSelect", "pending_review")
    with peer.expect_response("**/" + tid + "/update-status") as updated:
        peer.locator("#statusModal").get_by_text("确认", exact=True).click()
    assert updated.value.ok and current()["status"] == "pending_review"
    post(peer, item + "/comment", {"content": "已核对客户端版本"})
    assert any(n.get("link") == deep for n in get_notifications_for_user("林遥", "task_comment"))
    peer.goto(base + "/admin/my-tasks")
    plan = peer.locator(f'select[data-tid="{tid}"]')
    with peer.expect_navigation(), peer.expect_response("**/my-tasks/set-plan") as changed:
        plan.select_option("today_todo")
    assert changed.value.ok
    assert plan.input_value() == "today_todo"
    peer.locator(f'a[href="{deep}"]').click()
    peer.locator(selector).wait_for()
    peer.goto(base + path + "?task_id=missing")
    peer.locator("#taskNotice").get_by_text("未找到对应任务", exact=False).wait_for()
    member.update(previous="editor", role="viewer")
    post(page, "/admin/projects/update", {"id": pid, "member_change": member})
    assert peer.request.get(base + deep).status == 200
    post(peer, item + "/handoff", {"passed_to_user": "林遥"}, 403)
    post(peer, item + "/update-status", {"status": "done"}, 403)
    member.update(previous="viewer", role="remove")
    post(page, "/admin/projects/update", {"id": pid, "member_change": member})
    assert peer.request.get(base + deep).status == 403
    post(peer, item + "/update-status", {"status": "done"}, 403)
    post(peer, "/admin/my-tasks/set-plan", {"project_id": pid, "task_id": tid, "plan_type": "backlog"}, 403)
    assert current()["status"] == "pending_review" and len(current()["flow_log"]) == 2
    print("Notifications, paging, focus, comment, planning and membership removal PASS", flush=True)
