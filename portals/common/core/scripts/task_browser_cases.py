"""Chrome task and notification checks for the disposable platform site."""
from platform_admin_cases import mutate, post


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

    before = current()
    mutate(page, "PUT", item, {"title": "无版本"}, 409)
    post(page, item + "/handoff", {"passed_to_user": username}, 409)
    post(page, item + "/update-status", {"status": "done"}, 409)
    mutate(page, "DELETE", item, None, 409)
    post(page, path + "/batch-delete", {"task_ids": [tid]}, 409)
    post(page, path + "/batch-delete", {"task_ids": [tid], "expected_revisions": {}}, 409)
    post(page, path + "/batch-delete", {"task_ids": [{}]}, 400)
    assert current() == before
    print("Task overwrite, handoff, status, single and batch delete require versions PASS", flush=True)
    page.goto(base + path)
    page.locator("#taskNext:enabled").wait_for()
    assert page.locator("#taskList>li").count() == 20 and page.is_disabled("#taskPrevious")
    page.locator("#taskList .task-check").first.check()
    assert page.is_visible("#btnBatchDelete")
    page.click("#taskNext")
    assert page.is_hidden("#btnBatchDelete")
    assert not page.locator("#taskList .task-check:checked").count()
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
    pager = peer.get_by_label("消息分页")
    with peer.expect_navigation():
        pager.get_by_label("下一页").click()
    assert "page=2" in peer.url and peer.locator("tbody tr").count() == 8
    with peer.expect_navigation():
        pager.get_by_label("下一页").click()
    assert "page=3" in peer.url and not pager.get_by_label("下一页").get_attribute("href")
    with peer.expect_navigation():
        pager.get_by_label("上一页").click()
    with peer.expect_navigation():
        pager.get_by_label("上一页").click()
    link = peer.locator(f'a[href="{deep}"]')
    mark = peer.locator("tr").filter(has=link).get_by_text("标为已读", exact=True)
    peer.route("**/notifications/*/read", lambda route: route.abort(), times=1)
    mark.click()
    peer.get_by_text("标记失败，请重试").wait_for()
    with peer.expect_navigation():
        mark.click()
    assert next(n for n in get_notifications_for_user(username) if n.get("related_id") == tid)["read_at"]
    with peer.expect_navigation():
        pager.get_by_label("第 3 页").click()
    link.click()
    peer.locator(selector).wait_for()
    assert peer.evaluate("document.activeElement.dataset.taskId") == tid
    peer.screenshot(path=out / "task-focus.png")
    peer.locator(selector).get_by_text("标记状态", exact=True).click()
    peer.select_option("#statusModalSelect", "pending_review")
    with peer.expect_response("**/" + tid + "/update-status") as updated:
        peer.locator("#statusModal").get_by_text("确认", exact=True).click()
    assert updated.value.ok and current()["status"] == "pending_review"
    literal = "已核对客户端版本 <b>原文</b> & '引号'"
    post(peer, item + "/comment", {"content": literal})
    peer.reload()
    peer.locator(selector).get_by_text("评论 (1)", exact=True).click()
    assert literal in peer.locator("#commentList").inner_text()
    assert not peer.locator("#commentList b").count()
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
    assert peer.goto(base + deep).status == 200
    peer.locator(selector).wait_for()
    assert not peer.is_visible("#btnOpenCreateTask")
    assert not peer.locator(selector).get_by_text("流转", exact=True).count()
    peer.locator(selector).get_by_text("评论 (1)", exact=True).click()
    assert not peer.is_visible("#btnAddComment")
    post(peer, item + "/handoff", {"passed_to_user": "林遥"}, 403)
    post(peer, item + "/update-status", {"status": "done"}, 403)
    member.update(previous="viewer", role="remove")
    post(page, "/admin/projects/update", {"id": pid, "member_change": member})
    assert peer.request.get(base + deep).status == 403
    post(peer, item + "/update-status", {"status": "done"}, 403)
    post(peer, "/admin/my-tasks/set-plan", {"project_id": pid, "task_id": tid, "plan_type": "backlog"}, 403)
    assert current()["status"] == "pending_review" and len(current()["flow_log"]) == 2
    print("Notifications, paging, focus, comment, planning and membership removal PASS", flush=True)


def check_task_controls(page, peer, base, out, pid, username):
    from datetime import date, timedelta
    from data.notifications import add_notification, get_notifications_for_user

    route = "/admin/projects/" + pid + "/tasks"
    today = date.today()
    def submit(endpoint, data, method, error=None):
        status, body = page.evaluate("""async ([path, data, method]) => {
          const res = await fetch(path, {method, headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)});
          return [res.status, await res.json()];
        }""", [endpoint, data, method])
        if error:
            assert status == 400 and error in body["error"], (status, body)
        else:
            assert status == 200 and body["success"], (status, body)

    for patch in ({"env_key": "nonexistent"}, {"env_key": ["development"]},
                  {"start_time": "2026-02-29"}, {"end_time": "2026-2-7"},
                  {"start_time": "2027-03-01", "end_time": "2027-02-28"}):
        submit(route + "/create", {"title": "无效输入", **patch}, "POST",
               "任务环境" if "env_key" in patch else "日期")
    for days in (-1, 0, 3, 4):
        post(page, route + "/create", {"title": f"任务 {days}", "assign_to_user": "林遥",
                                       "env_key": "development" if days == 3 else "",
                                       "end_time": (today + timedelta(days=days)).isoformat()})
    page.route("**" + route + "/list", lambda r: r.abort(), times=1)
    page.goto(base + route)
    page.locator("#taskRetry").wait_for()
    page.fill("#taskFilter", "任务 3")
    page.click("#btnViewThumb")
    assert page.is_visible("#taskRetry") and not page.inner_text("#taskList"), page.inner_text("#taskList")
    assert page.get_attribute("#btnViewThumb", "aria-pressed") == "true"
    requests = []
    page.on("request", lambda req: requests.append(req.url) if req.url.endswith(route + "/list") else None)
    page.locator("#taskRetry").evaluate("""el => {
        el.click();
        el.click();
        if (!el.disabled || !document.querySelector("#taskList").inert) throw Error("pending");
    }""")
    page.locator("#taskList.task-cards .team-task").first.wait_for()
    assert len(requests) == 1 and not page.locator("#taskList").evaluate("el=>el.inert")
    assert "全项目共 4 个任务" in page.inner_text("#taskStats")
    assert "共 1 条" in page.inner_text("#taskPageLabel")
    assert page.locator("#taskList .team-task").count() == 1
    assert page.input_value("#taskFilter") == "任务 3" and not page.is_visible("#taskRetry")
    page.fill("#taskFilter", "")
    page.click("#btnViewList")
    assert page.locator("#taskList .team-task").count() == 4
    print("Task failure retained across filter and view, retry reapplied filter PASS", flush=True)
    page.locator(".task-filter-more summary").click()
    for state, count in (("overdue", 1), ("soon", 2), ("normal", 1)):
        page.select_option("#taskFilterOverdue", state)
        assert page.locator("#taskList .team-task").count() == count
    page.select_option("#taskFilterOverdue", "")
    page.locator(".task-filter-more summary").click()
    page.click("#btnViewThumb")
    page.reload()
    page.locator("#taskList.task-cards .team-task").first.wait_for()
    page.click("#btnViewList")
    for width in (1920, 1440, 1280, 1024, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width in (1440, 375):
            page.screenshot(path=out / f"task-list-{width}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(base + route + "/stats")
    page.locator("#statsContent").wait_for()
    assert page.inner_text("#statOverdue") == "1" and page.inner_text("#statSoonOverdue") == "2"
    page.goto(base + route)
    page.click("#btnOpenCreateTask")
    title = "检查原文 <b>样本</b>"
    page.fill("#newTaskTitle", title)
    assert page.input_value("#newTaskEnv") == ""
    page.select_option("#newTaskEnv", "development")
    page.fill("#newTaskStart", today.isoformat())
    page.fill("#newTaskEnd", (today + timedelta(days=5)).isoformat())
    page.select_option("#newTaskAssignUser", "林遥")
    proof = "附件内容核验".encode()
    with page.expect_response("**/tasks/upload") as uploaded:
        page.set_input_files("#newTaskFileInput", {"name": "检查_01.txt", "mimeType": "text/plain", "buffer": proof})
    assert uploaded.value.ok
    file_url = uploaded.value.json()["url"]
    page.locator("#newTaskAttachmentList").get_by_text("检查_01.txt", exact=False).wait_for()
    assert page.request.get(base + file_url).body() == proof
    assert peer.request.get(base + file_url).status == 403
    membership = {"username": username, "previous": "", "role": "viewer"}
    post(page, "/admin/projects/update", {"id": pid, "member_change": membership})
    assert peer.request.get(base + file_url).body() == proof
    code = peer.evaluate("""async url => {
        const form = new FormData();
        form.append("file", new Blob(["viewer"]), "viewer.txt");
        return (await fetch(url, {method:"POST", body:form})).status
    }""", route + "/upload")
    assert code == 403, code
    membership.update(previous="viewer", role="remove")
    post(page, "/admin/projects/update", {"id": pid, "member_change": membership})
    assert peer.request.get(base + file_url).status == 403
    print("Task attachment edit upload, viewer read only, removed read denied PASS", flush=True)
    page.route("**/tasks/create", lambda r: r.fulfill(status=502, body="Unavailable"), times=1)
    page.click("#btnCreateTask")
    page.locator(".p7-notice[role=alert]").wait_for()
    assert page.is_visible("#createTaskModal") and page.input_value("#newTaskTitle") == title
    assert page.input_value("#newTaskEnv") == "development"
    with page.expect_response("**/tasks/create") as response:
        page.locator("#btnCreateTask").evaluate("el => {el.click();el.click()}")
    assert response.value.ok
    task_id = response.value.json()["task_id"]
    card = page.locator(f'#taskList > li[data-task-id="{task_id}"]')
    card.wait_for()
    assert page.locator("#taskList strong").filter(has_text=title).count() == 1
    assert card.locator(".task-file").get_attribute("href") == file_url
    card.get_by_text("编辑", exact=True).click()
    assert page.input_value("#editTaskEnv") == "development"
    assert "开发环境" in card.inner_text()
    item = base + route + "/" + task_id
    def current():
        rows = page.request.get(base + route + "/list").json()["tasks"]
        return next(t for t in rows if t["id"] == task_id)

    before = current()
    assert before["env_key"] == "development"
    for patch in (dict(env_key="unknown"), dict(end_time=(today-timedelta(days=1)).isoformat())):
        submit(item, dict(title="错误修改", expected_revision=before["revision"], **patch), "PUT", "任务环境" if "env_key" in patch else "日期")
        assert current() == before
    submit(item, {"title": title, "expected_revision": before["revision"]}, "PUT")
    assert current()["env_key"] == "development"
    second = page.context.browser.new_page(storage_state=page.context.storage_state())
    second.goto(page.url)
    second.locator(f'#taskList > li[data-task-id="{task_id}"]').get_by_text("编辑", exact=True).click()
    second.fill("#editTaskTitle", "旧窗口的未保存标题")
    page.select_option("#editTaskEnv", "testing")
    page.fill("#editTaskTitle", "重命名后的测试")
    page.locator("#editTaskModal .pm-modal-foot").get_by_text("保存", exact=True).click()
    card.get_by_text("重命名后的测试", exact=True).wait_for()
    with second.expect_response(item) as stale:
        second.locator("#editTaskModal .pm-modal-foot").get_by_text("保存", exact=True).click()
    print("Two editors, stale save", stale.value.status, current()["title"], flush=True)
    assert stale.value.status == 409 and current()["title"] == "重命名后的测试"
    assert second.is_visible("#editTaskModal") and second.input_value("#editTaskTitle") == "旧窗口的未保存标题"
    second.get_by_text("任务已变更", exact=False).first.wait_for()
    second.close()
    page.reload()
    card.get_by_text("测试环境", exact=True).wait_for()
    assert current()["env_key"] == "testing"
    page.fill("#taskFilter", "测试环境")
    assert page.locator("#taskList .team-task").count() == 1
    page.fill("#taskFilter", "")
    page.screenshot(path=out / "task-environment.png", full_page=True)
    card.get_by_text("编辑", exact=True).click()
    page.select_option("#editTaskEnv", "")
    page.locator("#editTaskModal .pm-modal-foot").get_by_text("保存", exact=True).click()
    card.locator(".task-environment").wait_for(state="detached")
    assert current()["env_key"] == ""
    print("Task dates, environment, atomic rejection, reload, search and clear PASS", flush=True)
    card.get_by_text("评论 (0)", exact=True).click()
    page.fill("#newCommentContent", "看板 <b>文字</b>")
    page.click("#btnAddComment")
    page.locator("#commentList").get_by_text("看板 <b>文字</b>", exact=False).wait_for()
    page.reload()
    card.get_by_text("评论 (1)", exact=True).wait_for()
    card.get_by_text("删除", exact=True).click()
    page.locator("dialog.p7-confirm").get_by_text("取消").click()
    assert card.count() == 1
    card.get_by_text("删除", exact=True).click()
    post(page, route + "/" + task_id + "/comment", {"content": "确认期间新评论"})
    with page.expect_response(item) as stale_delete:
        page.locator("dialog.p7-confirm button[data-tone=danger]").click()
    assert stale_delete.value.status == 409 and len(current()["comments"]) == 2
    page.reload()
    card.get_by_text("评论 (2)", exact=True).wait_for()
    card.get_by_text("删除", exact=True).click()
    page.locator("dialog.p7-confirm button[data-tone=danger]").click()
    card.wait_for(state="detached")
    page.locator(".task-filter-more summary").click()
    for i in range(2):
        page.locator("#taskList .task-check").nth(i).check()
    selected_id = page.locator("#taskList .task-check:checked").first.evaluate("e => e.closest('[data-task-id]').dataset.taskId")
    page.click("#btnBatchDelete")
    post(page, route + "/" + selected_id + "/comment", {"content": "批量确认时更新"})
    with page.expect_response("**/tasks/batch-delete") as stale_batch:
        page.locator("dialog.p7-confirm button[data-tone=danger]").click()
    assert stale_batch.value.status == 409 and len(page.request.get(base + route + "/list").json()["tasks"]) == 4
    print("Stale single and batch deletion refused after new comments, all tasks retained PASS", flush=True)
    page.reload()
    page.locator(".task-filter-more summary").click()
    for i in range(2):
        page.locator("#taskList .task-check").nth(i).check()
    page.click("#btnBatchDelete")
    with page.expect_response("**/tasks/batch-delete") as batch:
        page.locator("dialog.p7-confirm button[data-tone=danger]").click()
    assert batch.value.ok and len(page.request.get(base + route + "/list").json()["tasks"]) == 2
    print("Task due dates, stats, views, bad response, single create, edit, comment, cancel, delete and batch PASS", flush=True)
    check_task_stats(page, peer, base, out, route, pid)
    foreign = add_notification(username, "project", "其他账号的项目消息")
    add_notification("林遥", "announcement", "非站内地址", link="https://example.invalid/")
    page.goto(base + "/admin/notifications")
    assert not page.locator('a[href="https://example.invalid/"]').count()
    post(page, "/admin/notifications/" + foreign + "/read", {}, 404)
    page.select_option("#noticeType", "project")
    page.wait_for_url("**/notifications?type=project")
    with page.expect_navigation():
        page.click("#markAllNotices")
    assert not page.locator("button[data-notice]").count()
    assert page.locator("#markAllNotices").is_disabled()
    assert all(msg["read_at"] for msg in get_notifications_for_user("林遥"))
    assert not next(n for n in get_notifications_for_user(username) if n["id"] == foreign)["read_at"]
    print("Read all across types, own account only, external target inert and foreign mark rejected PASS", flush=True)


def check_task_stats(page, peer, base, out, route, pid):
    items = page.request.get(base + route + "/list").json()["tasks"]
    assert len(items) == 2
    for task, state in zip(items, ("abandoned", "done")):
        post(page, route + "/" + task["id"] + "/update-status", {"status": state, "expected_revision": task["revision"]})
    url = base + route + "?env_key=testing"
    stats = base + route + "/stats"
    assert peer.request.get(stats).status == 403
    for path in (base + route, stats):
        for query in ("?env_key=invalid", "?env_key=testing&env_key=development", "?project_id=other"):
            assert page.request.get(path + query).status == 400, (path, query)
    page.goto(url)
    page.locator("#taskList .team-task").first.wait_for()
    page.route(base + route + "/list", lambda r: r.abort(), times=1)
    page.get_by_text("任务统计", exact=True).click()
    page.locator("#statsRetry").wait_for()
    assert not page.is_visible("#statsContent")
    assert page.url == stats + "?env_key=testing"
    assert page.locator("#statTotal").is_hidden()
    page.press("#statsRetry", "Enter")
    page.locator("#statsContent").wait_for()
    assert page.get_by_text("全项目任务数", exact=True).is_visible()
    shell = page.locator(".ops-shell-app")
    assert shell.get_attribute("data-project-id") == pid
    assert shell.get_attribute("data-env-key") == "testing"
    assert shell.get_attribute("data-page") == "project-tasks"
    for key, value in (("Total", 2), ("Done", 1), ("Overdue", 0), ("SoonOverdue", 0)):
        assert page.inner_text("#stat" + key) == str(value)
    assert page.locator("#assigneeTable td").all_inner_texts() == ["林遥", "2", "0", "0", "1", "1"]
    for name in ("已作废", "已完成"):
        assert page.locator("#statusBars .studio-bar-row").filter(has_text=name).locator("strong").inner_text() == "1"
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width in (375, 1440):
            page.screenshot(path=out / f"task-stats-{width}.png")
    page.click("#taskListLink")
    assert page.url == url
    page.set_viewport_size({"width": 1440, "height": 900})
    print("Task statistics done vs abandoned, retry, six widths, access and environment roundtrip PASS", flush=True)
