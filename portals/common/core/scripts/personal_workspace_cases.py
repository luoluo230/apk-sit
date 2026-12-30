"""Isolated browser checks for notes, files and bookmarks. No credential collection."""
from hashlib import sha256
from urllib.parse import quote

from playwright.sync_api import expect
from topology_browser_gate import login


def check_workspace(browser, page, base, password, out):
    from repositories.admin.users_repo import upsert_user
    upsert_user("另一位成员", {"role": "user", "allowed_modules": ["projects"],
                         "password": sha256(password.encode()).hexdigest()})
    errors = []
    page.on("response", lambda r: print(r.request.method, r.url.split("?")[0], r.status, flush=True)
            if "/workspace" in r.url and r.request.resource_type == "fetch" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    home = base + "/workspace"
    page.goto(home)
    status = page.locator("#wsFeedback")
    form = page.locator("#wsNoteForm")
    title = form.locator("[name=title]")
    submit = form.locator("button")
    title.fill("开发笔记")
    form.locator("textarea").fill("先保存草稿")
    page.route("**/workspace/notes", lambda route: route.abort(), times=1)
    submit.click()
    expect(page.locator("#wsFeedback[role=alert]")).to_be_visible()
    expect(title).to_have_value("开发笔记")
    with page.expect_navigation(timeout=9000):
        form.evaluate("f=>{f.requestSubmit();f.requestSubmit()}")
    expect(status).to_have_text("已保存")
    expect(page.locator(".ws-del-note")).to_have_count(1)
    page.get_by_text("编辑", exact=True).click()
    other = browser.new_page(storage_state=page.context.storage_state())
    other.set_default_timeout(6000)
    other.goto(page.url)
    title.fill("修订后的笔记")
    with page.expect_navigation(timeout=9000):
        submit.click()
    expect(page.get_by_text("修订后的笔记", exact=True)).to_be_visible()
    other.fill("#wsNoteForm [name=title]", "旧标签页草稿")
    with other.expect_response("**/workspace/notes/*") as response:
        other.click("#wsNoteForm button")
    assert response.value.status == 409
    expect(other.locator("#wsFeedback")).to_contain_text("已更新")
    expect(other.locator("#wsNoteForm [name=title]")).to_have_value("旧标签页草稿")
    other.click(".ws-del-note")
    with other.expect_response("**/workspace/notes/*") as response:
        other.click("dialog button[data-tone=danger]")
    assert response.value.status == 409
    other.close()
    page.reload()
    expect(page.get_by_text("修订后的笔记", exact=True)).to_be_visible()
    print("notes: failed write, draft, retry, double submit, stale edit/delete 409", flush=True)
    page.click(".ws-del-note")
    page.keyboard.press("Escape")
    expect(page.locator(".ws-del-note")).to_be_focused()
    page.click(".ws-tab[href*='bookmarks']")
    page.fill("#wsBookmarkForm [name=title]", "隔离项目书签")
    page.fill("#wsBookmarkForm [name=url]", base + "/admin/projects")
    with page.expect_navigation(timeout=9000):
        page.click("#wsBookmarkForm button")
    assert page.get_by_text("隔离项目书签").get_attribute("href") == base + "/admin/projects"

    peer = browser.new_page()
    login(peer, base, password, "另一位成员")
    for tab, text in [("bookmarks", "隔离项目书签"), ("notes", "修订后的笔记")]:
        assert peer.goto(home + "?tab=" + tab).ok
        assert text not in peer.content()
    page.click(".ws-tab[href*='files']")
    files = [{"name": name, "mimeType": "text/plain", "buffer": data}
             for name, data in [("验收 #1.txt", b"abc"), ("验收 #1.txt", b"wrong"), ("复核.txt", b"second")]]
    page.set_input_files("#wsFileInput", files)
    page.click("#wsUploadForm button")
    expect(status).to_contain_text("已上传 2 个文件")
    expect(status).to_contain_text("同名文件已存在")
    expect(page.locator(".ws-del-file")).to_have_count(2)
    page.reload()
    for item in (files[0], files[2]):
        url = home + "/file/" + quote(item["name"])
        assert peer.request.get(url).status == 404
        row = page.locator("tbody tr").filter(has_text=item["name"])
        with page.expect_download() as result:
            row.get_by_text("下载").click()
        download = result.value
        assert download.suggested_filename == item["name"]
        assert download.path().read_bytes() == item["buffer"]
    peer.close()
    page.set_input_files("#wsFileInput", {"name": "单文件.txt", "mimeType": "text/plain", "buffer": b"test"})
    with page.expect_navigation(timeout=9000):
        page.click("#wsUploadForm button")
    expect(status).to_have_text("上传成功")
    expect(page.locator(".ws-del-file")).to_have_count(3)
    print("two owners, bookmarks, mixed upload, duplicate 409, file isolation and download bytes", flush=True)
    for w in (1440, 1280, 1920, 768, 390, 375):
        page.set_viewport_size(dict(width=w, height=900))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), w
        assert page.locator(".ws-del-file").first.evaluate("el=>el.getBoundingClientRect().right<=innerWidth")
        if w in (375, 1440):
            page.screenshot(path=out / f"workspace-{w}.png")
    for tab, selector in [("files", ".ws-del-file"), ("bookmarks", ".ws-del-bookmark"),
                          ("notes", ".ws-del-note")]:
        page.goto(home + "?tab=" + tab)
        buttons = page.locator(selector)
        count = buttons.count()
        assert count and page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        buttons.first.click()
        page.get_by_text("取消", exact=True).click()
        expect(buttons).to_have_count(count)
        buttons.first.click()
        with page.expect_navigation(timeout=9000):
            page.click("dialog button[data-tone=danger]")
        expect(buttons).to_have_count(count - 1)
        expect(status).to_have_text("已删除")
    page.goto(home + "?tab=notes&edit=expired")
    expect(page.get_by_text("重新选择", exact=True)).to_be_visible()
    assert not form.count()
    page.get_by_text("重新选择", exact=True).click()
    expect(form).to_be_visible()
    assert not errors, errors
    print("six widths, cancel, confirm and readback PASS", flush=True)
