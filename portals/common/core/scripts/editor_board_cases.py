"""Compare the persisted developer configuration with the archived eight-module design."""


def check_editor_board(page, base, out):
    path = "/admin/site-config/editor/dev"
    types = ("hero", "products", "news", "welfare", "forum", "company", "media", "timeline")
    titles = ("首页主视觉", "产品入口", "新闻动态", "帮助中心", "论坛动态", "公司简介", "媒体展示", "公司时间线")
    modules = [dict(id=f"local-{kind}", type=kind, order=i, title=title, enabled=True)
               for i, (kind, title) in enumerate(zip(types, titles))]
    modules[1].update(description="浏览全部产品", local_title="产品入口", local_summary="查看产品详情")
    values = dict(site_name="岚屿游戏", site_subtitle="开发者工作台与产品服务",
                  hero_title="探索岚屿的游戏世界", hero_description="查看产品动态，获取开发支持",
                  primary_button="浏览产品", primary_link="#games", secondary_button="帮助中心", secondary_link="/docs")
    assert page.goto(base + path).ok
    token = page.locator('meta[name="csrf-token"]').get_attribute("content")
    reply = page.request.post(base + path + "/save", headers={"X-CSRFToken": token},
                              data=dict(values, layout_mode="flow", home_modules=modules))
    assert reply.ok and reply.json()["ok"], reply.status
    assert page.reload().ok
    for key, value in values.items():
        assert page.input_value("#" + key) == value, key
    items = page.locator("#moduleList .module-item")
    assert [s.strip() for s in items.all_inner_texts()] == list(titles), items.all_inner_texts()
    items.nth(1).press("Enter")
    assert page.input_value("#module_local_summary") == "查看产品详情"
    items.nth(1).blur()
    assert items.evaluate_all("""items=>items.every(e=>e.offsetHeight === 48 &&
        e.scrollWidth <= e.clientWidth && getComputedStyle(e).fontSize === '16px')""")
    page.mouse.move(2, 2)
    page.evaluate("document.fonts.ready")
    assert page.evaluate("""performance.getEntriesByType('resource').some(
        r=>r.name.includes("dev_editor.css?v=20261230-6"))""")
    assert items.nth(1).evaluate("""e=>getComputedStyle(e).fontWeight === "700" &&
          getComputedStyle(e).fontSize === "16px" && e.getAttribute("aria-pressed") === "true" """)
    page.screenshot(path=out / "surface-18-1440.png", animations="disabled", timeout=15000)
    print("Editor geometry", page.evaluate("""() => Array.from(document.querySelectorAll(
      '#moduleList .module-item:first-child, .editor-config-heading, #site_name, #hero_title, #secondary_link, #module_type, #module_local_title'
    )).map(e=>{const r=e.getBoundingClientRect();return [e.id,r.x,r.y,r.width,r.height]})"""), flush=True)
    page.fill("#hero_title", "首行\n第二行")
    assert page.locator("#hero_title").evaluate("e=>e.scrollHeight <= e.clientHeight+1 && e.clientHeight > 40")
    page.fill("#hero_title", values["hero_title"])
    page.fill("#module_local_summary", "本机产品说明")
    with page.expect_response(base + path + "/save") as saved:
        page.click("#saveLayoutBtn")
    assert saved.value.ok
    page.reload()
    items.nth(1).click()
    assert page.input_value("#module_local_summary") == "本机产品说明"
    print("Eight modules persisted, products keyboard selection, multiline and reloaded save PASS", flush=True)
