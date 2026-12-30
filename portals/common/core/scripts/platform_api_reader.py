"""Verify the local catalogue against actual API responses without a Swagger CDN."""
import json

from playwright.sync_api import expect
from report_browser_cases import check_widths


def check_reader(browser, page, base, out):
    url = base + "/admin/api-docs"
    api = base + "/api/openapi.json"
    guest = browser.new_page()
    assert guest.request.get(url, max_redirects=0).status in (302, 401, 403)
    guest.close()
    js_errors, requests, cdn = [], [], []
    page.on("pageerror", lambda err: js_errors.append(str(err)))
    page.on("request", lambda r: requests.append(r.url))
    page.route("https://unpkg.com/**", lambda r: (cdn.append(r.request.url), r.abort()))
    with page.expect_response(api) as response:
        assert page.goto(url).ok
    compressed = response.value
    spec = compressed.json()
    assert compressed.headers.get("content-encoding") == "gzip"
    assert "accept-encoding" in compressed.headers["vary"].lower()
    for encoding in ("identity", "gzip;q=0, *;q=1"):
        plain = page.request.get(api, headers={"Accept-Encoding": encoding})
        assert "content-encoding" not in plain.headers and plain.json() == spec
    print("Identity and gzip bytes", len(plain.body()), compressed.headers["content-length"], flush=True)
    count = sum(method in ("get", "put", "post", "patch", "delete", "head", "options", "trace")
                for item in spec["paths"].values() for method in item)
    def schema(path, method="post"):
        return spec["paths"][path][method]["requestBody"]["content"]["application/json"]["schema"]

    assert "submission_id" in schema("/admin/approval/create")["required"]
    products = spec["paths"]["/admin/products"]["post"]["requestBody"]["content"]
    assert "draft_id" in products["multipart/form-data"]["schema"]["required"]
    item = spec["paths"]["/admin/products/{product_id}"]
    assert "version" in item["put"]["requestBody"]["content"]["multipart/form-data"]["schema"]["required"]
    assert any(p["name"] == "X-Product-Version" and p["required"] for p in item["delete"]["parameters"])
    print("Live approval and product retry contracts PASS", flush=True)
    tasks = "/admin/projects/{project_id}/tasks"
    assert "expected_revision" in schema(tasks + "/{task_id}", "put")["required"]
    assert "expected_revisions" in schema(tasks + "/batch-delete")["required"]
    devices = "/api/admin/projects/{project_id}/test-devices"
    for path, name in ((tasks + "/{task_id}", "X-Task-Revision"), (devices + "/{record_id}", "expected_updated_at")):
        assert any(p["name"] == name and p["required"] for p in spec["paths"][path]["delete"]["parameters"])
    assert "expected_updated_at" in schema(devices)["properties"]
    assert "expected_revision" in schema("/api/ops-platform/topology/node/update")["required"]
    assert len(schema("/api/ops-platform/topology/save")["anyOf"]) == 2
    print("Live task, device and topology revision contracts PASS", flush=True)
    rows = page.locator("#api-operations summary")
    status = page.locator("#api-reader [role=status]")
    expect(status).to_contain_text(f"共 {count} 个接口")
    expect(rows).to_have_count(40)
    page.click("#api-more")
    expect(rows).to_have_count(80)
    expect(rows.nth(40)).to_be_focused()
    search = page.locator("#api-reader input")
    search.fill("no-such-path-qa")
    expect(status).to_contain_text("没有匹配")
    expect(rows).to_have_count(0)
    search.fill("GET /api/openapi.json")
    expect(rows).to_have_count(1)
    rows.first.press("Enter")
    detail = page.locator("#api-operations pre")
    expect(detail).to_be_visible()
    payload = json.loads(detail.inner_text())
    assert payload["operation"] == spec["paths"]["/api/openapi.json"]["get"]
    assert payload["components"]["schemas"]["ApiError"] == spec["components"]["schemas"]["ApiError"]
    check_widths(page)
    for width in (1440, 375):
        page.set_viewport_size(dict(width=width, height=900))
        page.screenshot(path=out / f"reader-{width}.png")
    assert requests.count(api) == 1 and not cdn, (requests.count(api), cdn)
    print(len(spec["paths"]), "paths", count, "methods, no CDN, one JSON, search, paging, keyboard and schemas PASS")
    page.click("#api-reader a")
    expect(page.locator("#api-debug > p")).to_contain_text("加载失败")
    assert cdn
    page.click("#api-debug > a")
    expect(rows).to_have_count(40)
    page.route(api, lambda r: r.fulfill(status=503), times=1)
    page.reload()
    expect(status).to_contain_text("加载失败")
    expect(search).to_be_disabled()
    page.route(api, lambda r: r.fulfill(json={"info": {"version": "0"}, "paths": {}}), times=1)
    page.click("#api-retry")
    expect(status).to_contain_text("没有接口")
    page.click("#api-retry")
    expect(rows).to_have_count(40)
    search.fill("post")
    expect(rows.first).to_be_visible()
    assert not js_errors, js_errors
    print("Guest denied, six widths, Swagger offline return, 503, empty definition and recovery PASS")
