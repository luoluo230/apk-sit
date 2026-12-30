"""Two independent sessions on a disposable portal for document access and navigation."""
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from platform_admin_cases import post
from report_browser_cases import check_widths


def check_contract(page, base):
    path = "/docs/client_bootstrap_contract"
    source = Path(__file__).resolve().parents[4] / "docs" / "client_bootstrap_contract.md"
    reference = source.read_bytes()
    assert reference
    guest = page.context.browser.new_context()
    try:
        denied = guest.request.get(base + path, max_redirects=0)
        assert denied.status in (302, 401, 403) and "content-disposition" not in denied.headers
    finally:
        guest.close()
    response = page.request.get(base + path)
    assert response.status == 200
    assert response.headers["content-type"].split(";")[0] == "text/markdown"
    assert response.headers["content-disposition"] == "attachment; filename=" + source.name
    assert response.body() == reference
    with page.expect_download() as pending:
        page.locator(f'a[href="{path}"]').click()
    download = pending.value
    assert download.suggested_filename == source.name
    assert download.path().read_bytes() == reference
    download.delete()
    print("Bootstrap Markdown download PASS", len(reference), "guest", denied.status, flush=True)


def check_documents(page, peer, base, out, username):
    from repositories.admin.projects_repo import upsert_project

    pid = "docqa"
    upsert_project(pid, {"created_by": "林遥", "name": "文档项目", "viewers": [username]})
    peer.set_default_timeout(5000)
    peer.set_default_navigation_timeout(30000)
    path = "/admin/projects/docqa/docs?env_key=development"
    assert page.goto(base + path).ok
    check_contract(page, base)
    # The URL changes before the destination installs its CSRF-aware fetch wrapper.
    with page.expect_navigation(wait_until="domcontentloaded", timeout=30000):
        page.locator('a[href^="/docs?project_id"]').click()
    assert "from_project=docqa" in page.url and "env_key=development" in page.url
    assert peer.request.get(base + "/docs?project_id=teamqa").status == 403
    assert page.request.get(base + "/docs?project_id=missing").status == 404
    check_legacy_filters(page, base, pid)
    check_templates(page, base, out, pid)
    page.get_by_text("运维手册", exact=True).filter(visible=True).click()
    assert "故障标题" in page.input_value("textarea")
    title = "QA-public-001"
    page.fill('[name=title]', title)
    page.fill("textarea", "# 发布步骤\n<script>window.unsafeDoc = 1</script>")
    upload = {"name": "手册.txt", "mimeType": "text/plain", "buffer": b"version1"}
    page.wait_for_selector("#docAttInput:enabled")
    page.set_input_files("#docAttInput", upload)
    check_widths(page)
    with page.expect_response("**/docs/upload") as sent:
        page.click("#docForm button[type=submit]")

    assert sent.value.ok, sent.value.status
    article = page.locator(".knowledge article")
    article.locator("h1").wait_for()
    assert not page.evaluate("window.unsafeDoc")
    url = urlsplit(page.url).path
    doc = base + url
    page.wait_for_selector("[data-star-doc]:enabled")
    link = page.get_by_text("手册.txt")
    attachment = base + link.get_attribute("href")
    with page.expect_download() as file:
        link.click()
    assert file.value.path().read_bytes() == b"version1"
    post(page, "/docs", dict(title="QA-public-global", pinned=True))
    post(page, "/docs", dict(title="伪造附件", attachments=[dict(id="no-such-file")]), 409)
    for i in range(20):
        post(page, "/docs", dict(title=f"QA-public-{i+2:03d}", project_id=pid, pinned=i == 0))
    star = page.locator("[data-star-doc]")
    page.route("**/api/user/favorites/toggle-page", lambda route: route.abort(), times=1)
    star.click()
    page.locator("#docError").wait_for()
    assert star.inner_text() == "收藏文档"
    star.click()
    star.get_by_text("取消收藏").wait_for()
    page.reload()
    assert star.get_attribute("aria-pressed") == "true"
    page.get_by_text("返回列表").click()
    page.fill("#docSearch", "QA-public")
    with page.expect_navigation():
        page.press("#docSearch", "Enter")
    values = page.locator(".knowledge .insight-metrics strong").all_text_contents()
    assert values == ["21", "21", "21", "1"], (values, page.url)
    assert "QA-public-002" in page.locator("#page tbody tr").first.inner_text()
    assert page.locator("#page tbody tr").count() == 5
    assert "附件总数" in page.locator(".doc-index").inner_text()
    page.get_by_role("navigation", name="文档分页").get_by_label("第 5 页").click()
    page.get_by_text(title).wait_for()
    assert page.locator("#page tbody tr").count() == 1
    check_widths(page)
    page.screenshot(path=out / "docs-page5.png")
    page.get_by_text(title).click()
    page.locator(".knowledge").get_by_text("编辑", exact=True).click()
    page.set_input_files("#docAttInput", dict(upload, name="取消.txt"))
    page.get_by_text("取消", exact=True).click()
    assert "取消.txt" not in page.locator(".knowledge").inner_text()
    page.get_by_text("返回列表").click()
    assert "page=5" in page.url and "q=QA-public" in page.url
    page.get_by_text(title).click()
    page.get_by_text("返回项目文档").click()
    assert page.url == base + path
    print("document template, Markdown, upload, query, page 5, cancel, project return", flush=True)

    def visible(allowed):
        for entry in (path, "/api/admin/search?q=QA-public-001", "/api/projects/docqa/activities?kind=doc",
                      "/docs?project_id=docqa"):
            result = peer.request.get(base + entry)
            body = str(result.json()["results"]["docs"]) if entry.startswith("/api/admin/search") else result.text()
            assert result.ok and (title in body) == allowed, (entry, result.status, allowed)
        for entry in (doc, attachment):
            assert peer.request.get(entry).status == (200 if allowed else 403)

    visible(False)
    page.goto(doc + "/permissions")
    check_widths(page)

    def grant(role):
        page.fill('#permForm [name=user]', username)
        page.select_option("#permForm select", role)
        with page.expect_navigation():
            page.click("#permForm button")
        page.wait_for_selector("[data-revoke]")

    grant("viewer")
    visible(True)
    peer.goto(doc)
    other_star = peer.locator("[data-star-doc]")
    assert other_star.inner_text() == "收藏文档"
    for target in ("取消收藏", "收藏文档", "取消收藏"):
        other_star.click()
        other_star.get_by_text(target).wait_for()
    assert peer.locator('.knowledge a[href$="/edit"]').count() == 0
    assert peer.request.get(doc + "/edit").status == 403
    headers = {"X-CSRFToken": peer.locator('meta[name=csrf-token]').first.get_attribute("content")}
    assert peer.request.put(doc, headers=headers, data={"title": "拒绝"}).status == 403
    grant("editor")
    peer.goto(doc + "/edit")
    assert peer.is_disabled("#docForm [name=project_id]")
    assert peer.request.put(doc, headers=headers, data={"project_id": ""}).status == 403
    assert peer.request.get(doc + "/permissions").status == 403
    peer.fill("textarea", "冲突保留")
    grant("editor")
    with peer.expect_response(doc) as conflict:
        peer.click("#docForm button[type=submit]")
    assert conflict.value.status == 409
    peer.locator("#docError").wait_for()
    assert peer.input_value("textarea") == "冲突保留"
    peer.reload()
    peer.fill("textarea", "")
    peer.set_input_files("#docAttInput", dict(upload, name="重试.txt"))
    peer.route(doc, lambda route: route.abort(), times=1)
    peer.click("#docForm button[type=submit]")
    peer.locator("#docError").wait_for()
    assert "重试.txt" not in page.request.get(doc).text()
    peer.click("#docForm button[type=submit]")
    peer.locator(".knowledge article").get_by_text("暂无正文").wait_for()
    assert peer.get_by_text("重试.txt").count() == 1
    check_widths(peer)
    peer.goto(doc + "/edit")
    page.reload()
    grant("viewer")
    with peer.expect_response(doc) as downgraded:
        peer.click("#docForm button[type=submit]")
    assert downgraded.value.status == 403 and peer.request.get(doc).status == 200
    grant("editor")
    peer.reload()
    page.reload()
    page.click("[data-revoke]")
    page.locator(".p7-confirm").get_by_text("取消").click()
    visible(True)
    page.click("[data-revoke]")
    with page.expect_navigation():
        page.click(".p7-confirm [data-tone=danger]")
    visible(False)
    with peer.expect_response(doc) as refused:
        peer.click("#docForm button[type=submit]")
    assert refused.value.status == 403
    peer.locator("#docError").wait_for()
    peer.screenshot(path=out / "docs-revoked.png")
    assert peer.request.get(doc + "/edit").status == 403
    peer.goto(base + "/docs?q=QA-public-001", wait_until="domcontentloaded")
    assert peer.locator(".insight-metrics strong").all_text_contents() == ["0"] * 4
    print("Document favorite retry, reload, account isolation and removal PASS", flush=True)
    page.goto(doc)
    page.click("[data-delete]")
    page.click(".p7-confirm [data-tone=danger]")
    page.wait_for_url(base + "/docs")
    assert page.request.get(doc).status == page.request.get(attachment).status == 404
    print("document read/edit/revoke, conflict, retry, search, project, feed, attachment, delete", flush=True)
    upsert_project(pid, {"created_by": "林遥", "name": "文档项目"})
    peer.set_default_timeout(30000)



def check_legacy_filters(page, base, pid):
    origin = page.url
    values = {"module": "归档模块", "category": "旧类型 <A> & B"}
    created = post(page, "/docs", dict(title="归档验收", project_id=pid, **values))
    doc = base + "/docs/" + created["id"]
    assert page.goto(origin + "&" + urlencode(values)).ok
    for key, value in values.items():
        field = page.locator(f'.record-filter select[name="{key}"]')
        assert field.input_value() == value
        assert field.locator("option:checked").inner_text() == value + "（历史值）"
    page.locator(".record-filter button").click()
    page.locator("#page tbody").get_by_text("归档验收", exact=True).wait_for()
    assert page.locator("#page tbody tr").count() == 1
    page.locator("#page tbody").get_by_text("编辑", exact=True).click()
    for key, value in values.items():
        assert page.input_value(f'#docForm [name="{key}"]') == value
    page.fill("textarea", "只更改正文")
    with page.expect_response(doc) as saved:
        page.click("#docForm button[type=submit]")
    assert saved.value.ok
    page.locator(".knowledge article").wait_for()
    assert "归档模块 / 旧类型 <A> & B" in page.locator(".knowledge").inner_text()
    page.get_by_text("返回列表", exact=True).click()
    page.locator(".record-filter").get_by_text("重置", exact=True).click()
    assert page.input_value("#docProjectFilter") == pid
    assert not page.input_value("#docModFilter") and not page.input_value("#docCatFilter")
    assert "from_project=" + pid in page.url
    page.goto(origin)
    print("Historic filters, literal labels, body-only update and scoped reset PASS", flush=True)


def check_templates(page, base, out, pid):
    origin = page.url
    buttons = page.locator(".doc-templates a")
    assert buttons.all_inner_texts() == ["产品需求", "发布流程", "运维手册", "接口文档"]
    for name, marker, category in (("产品需求", "验收条件", "product"), ("接口文档", "请求方法与路径", "api")):
        page.get_by_role("link", name=name, exact=True).click()
        assert marker in page.input_value("textarea") and page.input_value("[name=category]") == category
        assert page.input_value("#docForm [name=project_id]") == pid and "env_key=development" in page.url
        page.fill("[name=title]", "隔离验证" + name)
        with page.expect_response(base + "/docs") as created:
            page.click("#docForm button[type=submit]")
        assert created.value.ok
        page.locator(".knowledge article").get_by_text(marker, exact=True).wait_for()
        page.reload()
        page.locator(".knowledge article").get_by_text(marker, exact=True).wait_for()
        page.goto(origin)
        page.select_option("#docCatFilter", category)
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator(".record-filter button").click()
        assert "category=" + category in page.url
        titles = page.locator("#page tbody tr td:first-child a").all_inner_texts()
        assert titles == ["隔离验证" + name], (page.url, titles, page.locator("#page tbody").inner_text()[:185])
        page.goto(origin)
    page.get_by_role("link", name="新建文档", exact=True).click()
    check_widths(page)
    page.fill("textarea", "未提交内容")
    for label, marker in (("产品说明", "核心功能"), ("常见问题", "问题一句话描述")):
        with page.expect_popup() as opened:
            page.get_by_role("link", name=label, exact=True).click()
        template = opened.value
        assert marker in template.input_value("textarea") and template.input_value("#docForm [name=project_id]") == pid
        template.close()
        assert page.input_value("textarea") == "未提交内容"
    page.goto(origin)
    page.screenshot(path=out / "doc-templates.png")
    print("Product requirement and interface save/reload, legacy template draft isolation PASS", flush=True)
