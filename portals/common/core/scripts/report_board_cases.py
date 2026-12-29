"""Check six report templates with real project filtering, CSV and export records."""
from platform_admin_cases import post
from report_browser_cases import check_widths


def check_report_board(page, base, out):
    from repositories.admin import reports_repo
    from repositories.admin.projects_repo import upsert_project

    for pid, title in zip("abc", ("云岸来信", "星野漫游", "风之原")):
        upsert_project("report" + pid, {"name": title, "created_by": "林遥"})
    labels = ("每周下载汇总", "构建成功率", "渠道下载分布", "版本交付明细", "每月下载汇总", "项目访问概览")
    times = ("16:08", "15:48", "15:02", "14:36", "14:19", "12:17")
    for n, (label, clock, pid) in enumerate(zip(labels, times, "abcaba")):
        reports_repo.append_template(dict(id=f"sample{n}", name=label, project_id="report" + pid,
            description="", created_by="林遥", config={}, created_at=f"2026-12-29T{clock}:00"))
    path = base + "/admin/reports"
    assert page.goto(path).ok
    post(page, "/admin/notifications/read-all", {})
    from analytics_scope_cases import check_analytics_board
    check_analytics_board(page, base, out)
    page.set_viewport_size(dict(width=1440, height=900))
    assert page.goto(path).ok
    assert page.locator("#templates_page strong").all_text_contents() == list(labels)
    assert page.locator(".report-page > form select").bounding_box()["width"] == 119
    assert page.locator("#tplName").bounding_box()["height"] == 40
    assert page.locator("#templates_page nav").count() == 0
    page.screenshot(path=out / "surface-13-1440.png")
    assert page.locator("#exports_page").is_hidden()
    with page.expect_navigation():
        page.get_by_role("link", name="数据分析看板", exact=True).click()
    assert page.locator('a[href^="/dashboard/export"]').is_visible()
    assert page.goto(path).ok
    check_widths(page)
    page.select_option('select[name="project_id"]', "reporta")
    with page.expect_navigation():
        page.get_by_role("button", name="筛选", exact=True).click()
    assert page.input_value("#tplProjectId") == "reporta"
    assert page.locator("#templates_page strong").all_text_contents() == list(labels[::3]) + [labels[-1]]
    page.fill("#tplName", "未保存的模板")
    page.fill("#tplDesc", "保留草稿")
    url = page.url
    run = page.locator(".report-run").first
    with page.expect_download() as pending:
        run.press("Enter")
    file = pending.value
    assert file.suggested_filename.startswith("report_sample0_") and file.suggested_filename.endswith(".csv")
    assert file.path().read_bytes().startswith(b"\xef\xbb\xbf")
    assert len(reports_repo.list_exports()) == 1
    page.locator("#exports_page").get_by_text(labels[0], exact=True).wait_for(timeout=2500)
    assert page.url == url and page.input_value("#tplName") == "未保存的模板"
    assert page.input_value("#tplDesc") == "保留草稿"
    print("Report keyboard download, filename, project filter, draft and history PASS", flush=True)

    history = "**/admin/reports?*section=exports*"
    result = page.locator("#reportResult")
    retry = page.locator("#retryHistory")
    requests = []
    page.on("request", lambda req: requests.append(req.url) if "/admin/reports/run/" in req.url else None)
    page.route(history, lambda route: route.abort(), times=1)
    with page.expect_download():
        run.evaluate("link => {link.click(); link.click()}")
    result.get_by_text("导出记录刷新失败", exact=False).wait_for()
    assert retry.is_visible() and len(requests) == 1
    assert page.locator("#exports_page tbody tr").count() == 1
    retry.click()
    page.locator("#exports_page tbody tr").nth(1).wait_for()
    assert len(requests) == 1 and len(reports_repo.list_exports()) == 2
    assert "section=" not in page.locator("#exports_page nav a").first.get_attribute("href")
    target = "**/admin/reports/run/*"
    for code, message in ((403, "没有导出权限"), (409, "请重新选择"), (200, "未收到有效")):
        page.route(target, lambda route: route.fulfill(
            status=code, content_type="text/html", body="<p>停用</p>"), times=1)
        run.click()
        result.get_by_text(message, exact=False).wait_for()
        assert page.url == url and page.input_value("#tplName") == "未保存的模板"
    page.route(target, lambda route: route.abort(), times=1)
    run.click()
    result.get_by_text("下载结果未知", exact=False).wait_for()
    check_widths(page)
    assert len(reports_repo.list_exports()) == 2
    page.context.clear_cookies()
    run.press("Enter")
    result.get_by_text("登录已失效", exact=False).wait_for()
    assert page.url == url and len(reports_repo.list_exports()) == 2
    print("No duplicate export, history retry, access errors, network loss and session expiry PASS", flush=True)
