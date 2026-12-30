"""Developer platform paths shared by width and keyboard checks."""
from urllib.parse import urlsplit


def surface_paths(project, document):
    # Only pages that may run with a disposable local project and no external credentials.
    base = f"/admin/projects/{project}/"
    return ["/admin/" + part for part in (
        "api-docs approval audit-log"
    ).split()] + [
        base + "build-history?scoped=1&env_key=development",
        "/admin/channels", "/admin/infra-nodes", "/admin/jenkins",
        base + "environments/development/runtime",
    ] + ["/admin/" + part for part in (
        "my-tasks "
        "notifications products products/new rbac reports search server-management settings site-config "
        "site-config/editor/dev users"
    ).split()] + [base + part for part in (
        "actions activities agents audit-log change-governance channel-bindings overview?tab=channels&env_key=development diagnostics docs "
        "download-center settings?tab=members&env_key=development ops server-management settings tasks tasks/stats "
        "test-devices topologies environments/development?open_topology_drawer=1&env_key=development"
    ).split()] + ["/docs", "/docs/new", document, document + "/edit", document + "/permissions",
                  "/workspace", "/admin/products/qa-product/edit",
                  "/admin/jenkins/edit", "/admin/jenkins/instance-log",
                  f"/admin/projects/{project}/agent-detail", f"/admin/projects/{project}/agent-device-local"]


def performance_routes(project):
    paths = surface_paths(project, "/docs/{document}")
    names = {26: "channels", 30: "members", 38: "binding-drawer"}
    cases, expected = {}, {}
    for i, path in enumerate(paths):
        title = "doc" + path.removeprefix("/docs/{document}") if "{document}" in path else path
        name = f"{i:02d}-" + names.get(i, urlsplit(title).path.split("/")[-1])
        ready = "body :is(h1,h2,main,form,article,section,[role=main]):visible"
        if i == 0:
            ready = "#api-operations summary, #swagger-ui .opblock-tag"
        elif i in (4, 25, 46, 47):
            ready = "body"
        cases[name] = (path, ready)
        expected[name] = paths[2] if i == 23 else urlsplit(path).path
    return cases, expected


def prepare_pages(page, base, project):
    from platform_admin_cases import post

    page.goto(base + "/docs")
    doc = post(page, "/docs", {"title": "验收文档", "content": "本机回读", "project_id": project})
    page.goto(base + "/admin/products/new")
    product = page.evaluate("""async data => {
        const response = await fetch('/admin/products', {method:'POST', body:new URLSearchParams(data)});
        return response.ok ? response.json() : null;
    }""", {"name": "隔离验收产品", "project_id": project, "id": "qa-product", "draft_id": "qa-product"})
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


def check_portal_components(page):
    """Exercise the CSS actually served, including page-specific styles loaded after the shell."""
    return page.evaluate("""() => {
        const visible = selector => [...document.querySelectorAll(selector)].filter(el => el.getClientRects().length);
        const width = document.querySelector('.ops-shell-nav')?.offsetWidth;
        const height = document.querySelector('.ops-shell-topbar')?.offsetHeight;
        const current = visible('.ops-shell-nav-tree a[aria-current=page]').length;
        const styles = [...document.styleSheets].filter(s => s.href).map(s => new URL(s.href).pathname);
        const violations = [];
        if (width !== 232 || height !== 64) violations.push('shell');
        if (current !== 1) violations.push('current page');
        if (!styles.includes('/static/project_ui/components.css')) violations.push('components.css');
        if (new Set(styles).size !== styles.length) violations.push('duplicate CSS');
        if (visible('.ops-shell-nav img, .ops-shell-topbar img').some(img => img.complete && !img.naturalWidth))
            violations.push('missing navigation icon');
        const headings = visible('.ops-shell-content h1');
        if (headings.length !== 1) violations.push('heading count');
        for (const heading of headings) {
            const s = getComputedStyle(heading);
            if (s.fontSize !== '24px' || s.lineHeight !== '32px' || s.fontWeight !== '700'
                || s.color !== 'rgb(23, 36, 61)') violations.push('heading typography');
        }
        for (const button of visible(':is(.pm-page-head, .ops-page-head, .portal-toolbar) .pm-btn')) {
            if (button.offsetHeight < 40 || getComputedStyle(button).borderRadius !== '8px')
                violations.push('toolbar button');
        }
        return {width, height, current, violations};
    }""")
