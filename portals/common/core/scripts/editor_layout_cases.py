"""Exercise the developer site's visual editor on the isolated platform."""
def check_layout(page, out):
    mode = page.locator("#layoutMode")
    mode.select_option("flow")
    modules = page.evaluate("initialModules")
    assert len(modules) > 1
    first = modules[0]["id"]
    card = page.locator(f'article[data-module-id="{first}"]')
    if not card.count():
        page.click("#toggleModuleBtn")
    assert page.locator("#moveEarlier").is_disabled()
    page.click("#moveLater")
    assert page.locator("article.editor-card").nth(1).get_attribute("data-module-id") == first
    page.fill("#module_title", "运维验收模块")
    assert "运维验收模块" in page.locator("#moduleList .is-active").inner_text()
    page.click("#toggleModuleBtn")
    assert card.count() == 0 and "已隐藏" in page.locator("#moduleList .is-active").inner_text()
    page.click("#toggleModuleBtn")
    assert card.count() == 1
    page.click("#cloneModuleBtn")
    assert page.locator(".module-item").count() == len(modules) + 1
    page.click("#deleteModuleBtn")
    page.locator(".module-item").nth(1).click()
    assert page.locator("#module_title").input_value() == "运维验收模块"
    mode.select_option("visual")
    for field, value in dict(w=6, h=3, x=1, y=1, z=20).items():
        page.fill("#layout_" + field, str(value))
    assert page.locator("#bringForwardBtn").is_disabled()

    def drag(locator, dx, dy, cancel=None):
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx, y + dy, steps=6)
        if cancel == "escape":
            page.keyboard.press("Escape")
        elif cancel == "pagehide":
            page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide', {persisted:true}))")
        elif cancel == "pointer":
            page.evaluate("dispatchEvent(new PointerEvent('pointercancel',{pointerId:dragState.pointerId}))")
        page.mouse.up()

    for cancel in ("escape", "pagehide", "pointer"):
        drag(card, 0, 86, cancel)
        assert page.input_value("#layout_y") == "1"
        assert page.input_value("#module_title") == "运维验收模块"
        assert page.evaluate("!dragState && state.dirty && !document.querySelector('.is-dragging')")
    print("Editor Escape, pagehide, pointercancel preserve earlier input PASS", flush=True)
    drag(card, 0, 86)
    assert page.input_value("#layout_y") == "2"
    drag(card.locator(".resize-handle"), 0, 86)
    assert page.input_value("#layout_h") == "4"
    page.screenshot(path=out / "editor-drag.png")
    page.fill("#layout_z", "0")
    assert page.locator("#sendBackwardBtn").is_disabled()
    picker = page.locator('#module_image_url + div input[type="file"]')
    file = dict(name="preview.png", mimeType="image/png", buffer=(out / "editor-drag.png").read_bytes())
    page.route("**/admin/media/upload", lambda route: route.abort(), times=1)
    picker.set_input_files(file)
    page.get_by_text("未收到有效响应，请重新选择文件", exact=True).wait_for()
    with page.expect_response("**/admin/media/upload") as uploaded:
        picker.set_input_files(file)
    assert uploaded.value.ok
    asset = uploaded.value.json()["file"]["url"]
    from urllib.parse import urljoin
    assert asset.startswith("/uploaded-media/")
    assert page.request.get(urljoin(page.url, asset)).body() == file["buffer"]
    assert page.input_value("#module_image_url") == asset
    mode.select_option("flow")
    url = "**/admin/site-config/editor/dev/save"
    calls = []
    page.on("request", lambda req: calls.append(req.method) if req.url.endswith("/editor/dev/save") else None)
    with page.expect_response(url) as response:
        page.locator("#saveLayoutBtn").evaluate("button => {button.click(); button.click()}")
    assert response.value.ok and calls == ["POST"], calls
    saved = response.value.request.post_data_json
    assert saved["home_modules"][1]["id"] == first
    token = page.locator('meta[name="csrf-token"]').get_attribute("content")
    for invalid in ({"layout_mode": "unknown"}, {"home_modules": []},
                    {"home_modules": [modules[0], modules[0]]}):
        reply = page.request.post(response.value.url, data={**saved, **invalid}, headers={"X-CSRFToken": token})
        assert reply.status == 400
    page.reload()
    current = page.evaluate("initialModules")
    assert [item["id"] for item in current] == [item["id"] for item in saved["home_modules"]]
    assert current[1]["image_url"] == asset
    assert current[1]["order"] == 2 and current[1]["title"] == "运维验收模块"
    assert current[1]["layout"] == dict(x=1, y=2, w=6, h=4, z=0), current[1]
    assert mode.input_value() == "flow"
    page.locator(".module-item").nth(1).click()
    assert page.input_value("#layout_z") == "0"
    def edit_during_save(route):
        response = route.fetch()
        assert page.locator("#saveLayoutBtn").is_disabled()
        page.fill("#module_title", "请求等待期间的更改")
        route.fulfill(response=response)
    page.route(url, edit_during_save, times=1)
    page.click("#saveLayoutBtn")
    page.locator("#saveLayoutBtn:enabled").wait_for()
    assert page.locator("#saveStatus").inner_text() == "有未保存更改"
    with page.expect_response(url) as retry:
        page.click("#saveLayoutBtn")
    assert retry.value.ok
    page.reload()
    assert page.evaluate("initialModules[1].title") == "请求等待期间的更改"
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.set_viewport_size(dict(width=1440, height=900))
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=out / "editor-flow.png")
    import subprocess
    inline = page.locator("script:not([src])").all_text_contents()
    for body in inline:
        subprocess.run(["node", "--check", "-"], input=body, encoding="utf-8", check=True)
    print("Editor flow, move, hide, restore, clone, delete, pointer drag, resize, Z0, invalid saves and six widths PASS", flush=True)


def check_home(page, base, out):
    """Use the combined deployment to read the actual homepage after saving."""
    page.set_default_navigation_timeout(20000)
    page.route("https://**/*", lambda route: route.abort())
    url = base + "/admin/site-config/editor/dev"
    assert page.goto(url).ok
    assert page.locator("#module_type").input_value() == "hero"
    assert page.locator("#hero_title").evaluate("e => e.scrollHeight <= e.clientHeight + 1")
    page.fill("#primary_link", "/docs")
    page.fill("#secondary_link", "/dashboard")
    page.fill("#primary_button", "查看文档")
    page.fill("#secondary_button", "分析看板")
    page.fill("#module_title", "首页配置验收")
    for mode in ("flow", "visual"):
        page.select_option("#layoutMode", mode)
        with page.expect_response(url + "/save") as saved:
            page.click("#saveLayoutBtn")
        assert saved.value.ok
        data = saved.value.request.post_data_json
        assert data["primary_link"] == "/docs" and data["secondary_link"] == "/dashboard"
        page.goto(base + "/")
        assert ("portal-visual-hero" in page.content()) == (mode == "visual"), page.url
        assert "首页配置验收" in page.inner_text("body")
        for name, path in (("查看文档", "/docs"), ("分析看板", "/dashboard")):
            link = page.get_by_role("link", name=name, exact=True)
            assert link.get_attribute("href") == path
            selector, title = (".doc-index", "文档中心") if path == "/docs" else (".analytics-page", "数据分析")
            with page.expect_response(lambda response: response.url == base + path
                                      and response.request.is_navigation_request(), timeout=20000) as target:
                link.click(timeout=20000)
            page.wait_for_url(base + path, wait_until="load")
            heading = page.locator(selector + " h1")
            heading.wait_for()
            assert target.value.ok and page.url == base + path and heading.inner_text() == title
            print("Homepage destination", mode, path, target.value.status, title, flush=True)
            page.goto(base + "/")
        page.screenshot(path=out / ("home-" + mode + ".png"))
        page.goto(url)
        assert page.input_value("#primary_link") == "/docs"
        assert page.input_value("#secondary_link") == "/dashboard"
    page.fill("#module_cta_text", "进入工作台")
    page.fill("#module_cta_link", "/admin")
    with page.expect_response(url + "/save") as saved:
        page.click("#saveLayoutBtn")
    assert saved.value.ok
    page.goto(base + "/")
    assert page.locator(".portal-visual-hero a").first.get_attribute("href") == "/admin"
    page.goto(url)
    page.fill("#secondary_link", "//example.invalid")
    with page.expect_response(url + "/save") as invalid:
        page.click("#saveLayoutBtn")
    assert invalid.value.status == 400
    page.locator("#saveStatus").get_by_text("站内路径", exact=False).wait_for()
    assert page.input_value("#secondary_link") == "//example.invalid"
    page.reload()
    assert page.input_value("#secondary_link") == "/dashboard"
    check_product_entry(page, base, url, out)
    print("Editor flow and visual homepage links, module override, invalid input and reload PASS", flush=True)


def check_product_entry(page, base, url, out):
    def select_product():
        page.locator("#moduleList .module-item").nth(1).click()
        assert page.input_value("#module_type") == "products"
        assert page.is_visible("#module_local_title") and not page.is_visible("#module_cta_link")

    def save():
        with page.expect_response(url + "/save") as saved:
            page.click("#saveLayoutBtn")
        assert saved.value.ok, saved.value.status
        return saved.value.request.post_data_json

    title, summary = "本地展示 <测试>", "查看本机产品 & 详情"
    select_product()
    page.fill("#module_local_title", title)
    page.fill("#module_local_summary", summary)
    page.select_option("#layoutMode", "flow")
    assert page.locator(".product-entry-title").inner_text() == title
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=out / "products.png", animations="disabled")
    data = dict(name="product.png", mimeType="image/png", buffer=(out / "products.png").read_bytes())
    with page.expect_response("**/admin/media/upload") as uploaded:
        page.set_input_files("#module_image_picker", data)
    assert uploaded.value.ok
    asset = uploaded.value.json()["file"]["url"]
    page.locator(".product-entry-image").wait_for()
    page.locator("#moduleList .module-item").first.click()
    assert not page.is_visible("#module_local_title") and page.input_value("#module_image_url") != asset
    select_product()
    for mode in ("flow", "visual"):
        page.select_option("#layoutMode", mode)
        payload = save()
        page.goto(base + "/")
        entry = page.locator("#games")
        assert title in entry.inner_text() and summary in entry.inner_text()
        assert entry.locator("img").first.get_attribute("src") == asset
        assert page.request.get(base + asset).body() == data["buffer"]
        page.goto(url)
        select_product()
        assert page.input_value("#module_local_title") == title
        assert page.input_value("#module_local_summary") == summary
        assert page.input_value("#module_image_url") == asset
    payload["home_modules"][1]["local_title"] = ["invalid"]
    headers = {"X-CSRFToken": page.locator('meta[name="csrf-token"]').first.get_attribute("content")}
    assert page.request.post(url + "/save", headers=headers, data=payload).status == 400
    page.reload()
    select_product()
    assert page.input_value("#module_local_title") == title
    page.fill("#module_local_title", "")
    page.fill("#module_local_summary", "")
    page.get_by_role("button", name="清除图片", exact=True).click()
    assert not page.input_value("#module_image_url")
    for mode in ("flow", "visual"):
        page.select_option("#layoutMode", mode)
        save()
        page.goto(base + "/")
        entry = page.locator("#games")
        assert title not in entry.inner_text() and summary not in entry.inner_text()
        assert entry.locator("h2,h3").first.inner_text().strip()
        assert asset not in entry.inner_html()
        page.goto(url)
        select_product()
    from repositories.admin.projects_repo import upsert_project

    for suffix in ("A", "B"):
        pid = "editor" + suffix.lower()
        upsert_project(pid, dict(name=pid, game_id=pid, server_mode="topology",
                                created_by="林遥", status="active"))
        created = page.request.post(base + "/admin/products", headers=headers,
                                    form=dict(id=pid, draft_id=pid, project_id=pid, name="验收产品" + suffix, intro="简介" + suffix))
        assert created.ok, created.status
    for visible, expected in ((["editora", "editorb"], "B"), (["editora"], "A")):
        page.goto(url)
        select_product()
        page.click(".editor-advanced summary")
        page.select_option("#featured_product_ids", "editorb")
        page.select_option("#visible_product_ids", visible)
        assert page.inner_text(".product-entry-title") == "验收产品" + expected
        assert page.inner_text(".product-entry-title + p") == "简介" + expected
        save()
        page.goto(base + "/")
        assert page.inner_text("#games h3") == "验收产品" + expected
        assert page.inner_text("#games h3 + p") == "简介" + expected
        if expected == "A":
            assert "验收产品B" not in page.inner_text("#games")
    print("Dev product override, image upload, isolation, both layouts, invalid input, clear and visibility PASS", flush=True)
