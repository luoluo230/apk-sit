"""Product editor via the standalone administrator portal, using disposable media."""
import subprocess

from playwright.sync_api import expect


def check_products(browser, page, base, out, root):
    from routes import admin_products
    admin_products.PRODUCT_MEDIA_DIR = str(root / "product_media")
    home = base + "/admin/products"
    check_lost_creation(page, home)
    page.goto(home + "/new")
    errors, changes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: changes.append(r.method)
            if r.url.startswith(home) and r.method in ("POST", "PUT", "DELETE") and "upload-" not in r.url else None)
    image = page.screenshot()
    clip = subprocess.check_output([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=12",
        "-t", "1", "-c:v", "libvpx", "-an", "-f", "webm", "pipe:1"])
    valid = {"name": "封面.png", "mimeType": "image/png", "buffer": image}
    form = page.locator("#productForm")
    name = form.locator("[name=name]")
    submit = form.locator("[type=submit]")
    feedback = page.locator("#formResult")
    cover = page.locator("#coverPreview img")
    name.fill("中文产品")
    page.set_input_files("#coverInput", dict(valid, buffer=b"bad image"))
    expect(feedback).to_contain_text("有效")
    expect(name).to_have_value("中文产品")
    pending = []
    page.route("**/upload-cover", lambda route: pending.append(route), times=1)
    page.set_input_files("#coverInput", valid)
    expect(submit).to_be_disabled()
    form.evaluate("f=>f.requestSubmit()")
    assert not changes
    for _ in range(100):
        if pending:
            break
        page.wait_for_timeout(50)
    assert pending, "No cover request"
    pending.pop().continue_()
    expect(submit).to_be_enabled()
    page.wait_for_function("document.querySelector('#coverPreview img')?.naturalWidth>0")
    url = cover.get_attribute("src")
    assert url.endswith(".png") and page.request.get(base + url).body() == image
    guest = browser.new_page()
    denied = guest.request.get(base + url, max_redirects=0)
    assert denied.status in (401, 403), denied.status
    guest.close()
    pid = url.split("/")[-2]
    page.set_input_files("#galleryInput", [valid, valid])
    expect(page.locator("#galleryPreviews img")).to_have_count(2)
    print("Local WebM bytes", len(clip), flush=True)
    page.on("response", lambda r: print("media", r.status, r.headers.get("content-type"), r.headers.get("content-length"), flush=True)
            if r.request.resource_type == "media" else None)
    page.set_input_files("#videoInput", {"name": "回读.webm", "mimeType": "video/webm", "buffer": clip})
    page.wait_for_function("()=>{const v=document.querySelector('#videoPreview video');return v && (v.error || v.videoWidth)}")
    assert page.locator("#videoPreview video").evaluate("v=>v.videoWidth===160"), page.locator(
        "#videoPreview video").evaluate("v=>[v.error?.message,v.videoWidth,v.networkState]")
    receipt = lose_response(page, home)
    assert receipt["id"] == pid
    with page.expect_navigation():
        form.evaluate("f=>{f.requestSubmit();f.requestSubmit()}")
    assert changes == ["POST", "POST"], changes
    expect(page.locator("tr").filter(has_text="中文产品")).to_have_count(1)
    stale = browser.new_page(storage_state=page.context.storage_state())
    stale.goto(home)
    edit = home + "/" + pid + "/edit"
    page.get_by_text("编辑", exact=True).click()
    assert page.url == edit
    assert cover.get_attribute("src") == url
    page.wait_for_function("""() => {
      const images = [...document.querySelectorAll('#coverPreview img,#galleryPreviews img')];
      return images.length===3 && images.every(i=>i.naturalWidth>0);
    }""")
    print("PNG bytes, gallery and cover preview, media retry after lost response, double click one additional POST and edit readback PASS", flush=True)
    video = page.locator("#videoPreview video")
    video_url = base + video.get_attribute("src")
    assert page.request.get(video_url).body() == clip
    spec = page.request.get(base + "/api/openapi.json").json()
    media = spec["paths"]["/api/admin/products/media/{product_id}/{filename}"]["get"]
    assert any(p["in"] == "header" and p["name"] == "Range" for p in media["parameters"])
    partial = page.request.get(video_url, headers={"Range": "bytes=0-63"})
    assert partial.status == 206 and partial.body() == clip[:64]
    assert partial.headers["content-range"] == f"bytes 0-63/{len(clip)}"
    for response in (partial, page.request.get(base + url)):
        mime = response.headers["content-type"].split(";")[0]
        body = media["responses"][str(response.status)]["content"]
        assert body[mime]["schema"]["$ref"] == "#/components/schemas/BinaryResponse"
    print("OpenAPI preview matched real PNG, video bytes 0-63 and HTTP 206 PASS", flush=True)
    video.evaluate("el=>{el.muted=true;return el.play()}")
    page.wait_for_function("document.querySelector('#videoPreview video').currentTime > 0.1")
    print("Saved video preview bytes and playback PASS", flush=True)
    for w in (375, 390, 768, 1280, 1440, 1920):
        page.set_viewport_size(dict(width=w, height=900))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), w
        if w in (375, 1440):
            page.screenshot(path=out / f"product-{w}.png", full_page=True)
    page.set_input_files("#coverInput", dict(valid, buffer=page.screenshot()))
    expect(cover).not_to_have_attribute("src", url)
    page.get_by_text("取消", exact=True).click()
    page.wait_for_url(home)
    page.goto(edit)
    assert cover.get_attribute("src") == url and page.request.get(base + url).body() == image
    page.click("#clearVideoBtn")
    expect(video).to_have_count(0)
    name.fill("中文产品修改")
    page.route("**/admin/products/" + pid, lambda route: route.abort(), times=1)
    submit.click()
    expect(page.locator("#formResult[role=alert]")).to_be_visible()
    expect(name).to_have_value("中文产品修改")
    lose_response(page, home + "/" + pid)
    version = saved_version(page, edit)
    with page.expect_navigation():
        submit.click()
    expect(page.get_by_text("中文产品修改", exact=True)).to_be_visible()
    assert saved_version(page, edit) == version
    print("Edit receipt lost, exact retry returned same version PASS", flush=True)
    stale.click(".prod-del", timeout=5000)
    with stale.expect_response(home + "/" + pid, timeout=5500) as response:
        stale.click("dialog button[data-tone=danger]", timeout=5000)
    assert response.value.status == 409
    expect(stale.locator(".p7-notice")).to_contain_text("已更新")
    stale.close()
    page.goto(edit)
    expect(video).to_have_count(0)
    headers = {"X-CSRFToken": page.locator("meta[name=csrf-token]").get_attribute("content")}
    assert page.request.put(home + "/" + pid, form={"name": "缺少版本"}, headers=headers).status == 409
    assert page.request.delete(home + "/" + pid, headers=headers).status == 409
    assert saved_version(page, edit) == version
    print("Unversioned product edit and delete refused PASS", flush=True)
    payload = {"name": "新窗口提交", "version": form.get_attribute("data-version")}
    reply = page.request.put(home + "/" + pid, form=payload,
                             headers={"X-CSRFToken": page.locator("meta[name=csrf-token]").get_attribute("content")})
    assert reply.ok, reply.status
    with page.expect_response(home + "/" + pid) as conflict:
        submit.click()
    assert conflict.value.status == 409
    expect(feedback).to_contain_text("产品已更新")
    page.goto(home)
    expect(page.get_by_text("新窗口提交", exact=True)).to_be_visible()
    page.click(".prod-del")
    page.keyboard.press("Escape")
    assert changes.count("DELETE") == 0
    page.click(".prod-del")
    with page.expect_navigation():
        page.click("dialog button[data-tone=danger]")
    expect(page.locator(".prod-del")).to_have_count(0)
    assert page.request.get(edit).status == 404
    assert not errors, errors
    print("six widths, cancel preserves cover, failed edit retry, stale update and delete, remove PASS", flush=True)

def saved_version(page, edit):
    import re
    return re.search(r'data-version="([^"]+)"', page.request.get(edit).text())[1]


def lose_response(page, url):
    receipts = []

    def after_save(route):
        response = route.fetch()
        receipts.append((response.status, response.json()))
        route.abort()

    page.route(url, after_save, times=1)
    page.click("#productForm [type=submit]")
    expect(page.locator("#formResult[role=alert]")).to_be_visible()
    assert len(receipts) == 1 and receipts[0][0] == 200, receipts
    return receipts[0][1]


def check_lost_creation(page, home):
    page.goto(home + "/new")
    headers = {"X-CSRFToken": page.locator("meta[name=csrf-token]").get_attribute("content")}
    for body in ({}, {"id": "test"}, {"id": "test", "draft_id": "other"}):
        result = page.request.post(home, form=dict(body, name="错误草稿"), headers=headers)
        assert result.status == 400 and "草稿编号" in result.json()["error"]
    print("Missing or mismatched product draft rejected PASS", flush=True)
    name = page.locator('#productForm [name="name"]')
    name.fill("重试产品")
    first = lose_response(page, home)
    expect(name).to_have_value("重试产品")
    name.fill("重试产品改稿")
    with page.expect_response(home) as conflict:
        page.click("#productForm [type=submit]")
    assert conflict.value.status == 409
    expect(page.locator("#formResult")).to_contain_text("已提交")
    expect(name).to_have_value("重试产品改稿")
    name.fill("重试产品")
    with page.expect_response(lambda r: r.url == home and r.request.method == "POST") as replay:
        page.click("#productForm [type=submit]")
    assert replay.value.ok
    page.wait_for_url(home)
    rows = page.locator("tr").filter(has_text="重试产品")
    print("Acknowledgement lost, products", rows.count(), flush=True)
    assert rows.count() == 1 and rows.locator(".prod-del").get_attribute("data-id") == first["id"]
    response = page.goto(home + "/new")
    assert "no-store" in response.headers.get("cache-control", "")
    name.fill("重试产品")
    draft = page.input_value('#productForm [name="draft_id"]')
    assert draft != first["id"]
    replies = page.evaluate("""async () => Promise.all(Array.from({length: 6}, async () => {
        const result = await fetch('/admin/products', {method: 'POST', body: new FormData(document.querySelector('#productForm'))});
        return [result.status, (await result.json()).id];
    }))""")
    assert replies == [[200, draft]] * 6, replies
    page.goto(home)
    expect(rows).to_have_count(2)
    print("Independent same-name form, six concurrent submissions returned one new ID PASS", flush=True)
    for _ in range(2):
        rows.first.locator(".prod-del").click()
        with page.expect_navigation():
            page.click("dialog button[data-tone=danger]")
    expect(rows).to_have_count(0)
