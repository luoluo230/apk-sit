"""Developer platform paths shared by width and keyboard checks."""
from urllib.parse import urlsplit


def surface_paths(project, document):
    # Only pages that may run with a disposable local project and no external credentials.
    return ["/admin/" + part for part in (
        "api-docs approval audit-log build-nodes channels infra-nodes jenkins members my-tasks "
        "notifications products products/new rbac reports search server-management settings site-config "
        "site-config/editor/dev users"
    ).split()] + [f"/admin/projects/{project}/" + part for part in (
        "actions activities agents audit-log change-governance channel-bindings channels diagnostics docs "
        "download-center members ops server-management settings tasks tasks/stats test-devices topologies topology-bindings"
    ).split()] + ["/docs", "/docs/new", document, document + "/edit", document + "/permissions",
                  "/workspace", "/admin/products/qa-product/edit",
                  "/admin/jenkins/edit", "/admin/jenkins/instance-log",
                  f"/admin/projects/{project}/agent-detail", f"/admin/projects/{project}/agent-device-local"]


def performance_routes(project):
    paths = surface_paths(project, "/docs/{document}")
    base = f"/admin/projects/{project}/"
    destinations = {3: paths[5], 7: paths[19], 23: paths[2], 26: base + "overview",
                    30: base + "settings", 38: base + "environments/development"}
    cases, expected = {}, {}
    for i, path in enumerate(paths):
        title = "doc" + path.removeprefix("/docs/{document}") if "{document}" in path else path
        name = f"{i:02d}-" + title.split("/")[-1]
        ready = "body :is(h1,h2,main,form,article,section,[role=main]):visible"
        if i == 0:
            ready = "#swagger-ui .opblock-tag, #swagger-ui .errors-wrapper, #swagger-ui .version-pragma__message"
        elif i in (4, 25, 46, 47):
            ready = "body"
        cases[name] = (path, ready)
        expected[name] = destinations.get(i, path)
    return cases, expected


def prepare_pages(page, base, project):
    from platform_admin_cases import post

    page.goto(base + "/docs")
    doc = post(page, "/docs", {"title": "验收文档", "content": "本机回读", "project_id": project})
    page.goto(base + "/admin/products/new")
    product = page.evaluate("""async data => {
        const response = await fetch('/admin/products', {method:'POST', body:new URLSearchParams(data)});
        return response.ok ? response.json() : null;
    }""", {"name": "隔离验收产品", "project_id": project, "id": "qa-product"})
    assert product and product.get("id") == "qa-product"
    return doc["id"]


def focus_task(page, name):
    if name.startswith(("46-", "47-")):
        assert "缺少实例编号" in page.locator("body").inner_text()
        return "missing-instance"
    # Check real focus traversal without submitting forms or invoking production links.
    def focus():
        return page.evaluate("""() => {
          const el = document.activeElement;
          const rect = el.getBoundingClientRect();
          return el !== document.body && !el.disabled && rect.width > 0 && rect.height > 0
            && getComputedStyle(el).visibility === "visible"
            ? [el.tagName, el.id, el.name, el.getAttribute("role")] : null;
        }""")
    page.keyboard.press("Tab")
    first = focus()
    assert first, "No visible keyboard focus"
    page.keyboard.press("Tab")
    second = focus()
    page.keyboard.press("Shift+Tab")
    assert focus(), "No visible reverse keyboard focus"
    assert urlsplit(page.url).hostname == "127.0.0.1"
    return [first, second]
