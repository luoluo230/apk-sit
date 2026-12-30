"""Keyboard actions with observable outcomes against the disposable performance site."""
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

INTERACTIONS = {
    "00-api-docs": "filter-openapi",
    "05-infra-nodes": "runtime-tab",
    "06-jenkins": "commercial-filter",
    "08-my-tasks": "status-filter",
    "10-products": "product-edit",
    "11-new": "product-draft",
    "12-rbac": "load-admin",
    "14-search": "project-search",
    "15-server-management": "cancel-server",
    "17-site-config": "open-editor",
    "21-activities": "environment-filter",
    "22-agents": "cancel-agent",
    "26-channels": "channel-to-overview",
    "28-docs": "read-project-doc",
    "29-download-center": "download-filter",
    "32-server-management": "cancel-server",
    "33-settings": "member-role",
    "35-stats": "task-list",
    "36-test-devices": "cancel-device",
    "37-topologies": "cancel-topology",
    "38-topology-bindings": "close-expired-binding",
    "40-new": "doc-draft",
    "41-doc": "open-doc-edit",
    "42-edit": "doc-draft",
    "43-permissions": "open-doc",
    "44-workspace": "bookmarks-tab",
    "45-edit": "product-draft",
    "48-agent-detail": "reselect-agent",
    "49-agent-device-local": "clear-device",
}

PROJECT = "/admin/projects/canvasqa/"
DIALOGS = {
    "cancel-server": ("#smCreateBtn", "#smDialogCancel"),
    "cancel-agent": ("#btnCreateAgent", "#btnCancelAgentEdit"),
    "cancel-device": ("[data-td-add]", "[data-td-cancel]:text('取消')"),
    "cancel-topology": ("#taCreate", "#taCreateCancel"),
}


def navigate(page, target, path):
    with page.expect_navigation(wait_until="domcontentloaded") as result:
        target.press("Enter")
    url = urlsplit(page.url)
    assert result.value.ok and url.hostname == "127.0.0.1" and url.path == path, (path, page.url)
    return parse_qs(url.query)


def edit_draft(page, field):
    old = field.input_value()
    value = "隔离验收草稿"
    field.fill(value)
    field.press("Tab")
    assert field.input_value() == value and page.evaluate("document.activeElement !== document.body")
    field.fill(old)
    assert field.input_value() == old


def check_interaction(page, name, document):
    action = INTERACTIONS[name]
    loc = page.locator
    if action in DIALOGS:
        trigger, cancel = DIALOGS[action]
        loc(trigger).press("Enter")
        button = loc(cancel).first
        button.wait_for()
        button.press("Enter")
        button.wait_for(state="hidden")
        assert loc(trigger).is_enabled()
    elif action == "filter-openapi" and loc("#api-reader").count():
        page.fill("#api-reader input", "/api/openapi.json")
        expect(loc("#api-operations summary")).to_have_count(1)
        loc("#api-operations summary").click()
        expect(loc("#api-operations code")).to_have_text("/api/openapi.json")
        expect(loc("#api-operations pre")).to_contain_text('"responses"')
    elif action == "filter-openapi":
        page.fill("#swagger-ui .operation-filter-input", "/api/openapi.json")
        expect(loc("#swagger-ui .opblock-tag")).to_have_count(1)
        loc("#swagger-ui .opblock-tag").first.click()
        expect(loc("#swagger-ui .opblock-summary-path").first).to_contain_text("/api/openapi.json")
    elif action in {"runtime-tab", "commercial-filter"}:
        selector = "#bnTabs [data-plane=runtime]" if action == "runtime-tab" else "#listFilterTabs [data-filter=commercial]"
        loc(selector).press("Enter")
        loc(selector + ".is-active").wait_for()
        if action == "runtime-tab":
            expect(loc("#bnNodeRows")).to_contain_text("暂无运行节点")
    elif action == "status-filter":
        field = loc("form.pm-filter-bar select[name=status]")
        value = field.locator("option").nth(1).get_attribute("value")
        field.select_option(value)
        params = navigate(page, page.get_by_role("button", name="筛选", exact=True), "/admin/my-tasks")
        assert params.get("status") == [value] and field.input_value() == value
    elif action == "product-edit":
        navigate(page, page.get_by_role("link", name="编辑", exact=True), "/admin/products/qa-product/edit")
        expect(loc("[name=name]")).to_have_value("隔离验收产品")
    elif action in {"product-draft", "doc-draft"}:
        field = loc("[name=name]" if action == "product-draft" else "[name=title]")
        edit_draft(page, field)
    elif action == "load-admin":
        page.fill("#targetUser", "林遥")
        page.press("#targetUser", "Enter")
        expect(loc("#output")).to_contain_text("权限只读")
        assert page.is_disabled("#saveUser")
    elif action == "project-search":
        query = loc('form[action="/admin/search"] [name=q]')
        query.fill("canvasqa")
        assert navigate(page, query, "/admin/search") == {"q": ["canvasqa"]}
        loc('a[href="' + PROJECT + 'overview"]').first.wait_for()
    elif action == "open-editor":
        navigate(page, loc('a[href="/admin/site-config/editor/dev"]').first, "/admin/site-config/editor/dev")
        loc("article.editor-card").first.wait_for()
    elif action == "environment-filter":
        loc("#activitiesFilterEnv option[value=testing]").wait_for(state="attached")
        with page.expect_response(lambda r: "/activities?" in r.url and "env_key=testing" in r.url) as response:
            page.select_option("#activitiesFilterEnv", "testing")
        assert response.value.ok and page.input_value("#activitiesFilterEnv") == "testing"
    elif action == "channel-to-overview":
        loc("#project-channels").get_by_text("官方渠道", exact=False).first.wait_for()
        navigate(page, loc(".p02-config-head .p02-back-link"), PROJECT + "overview")
        expect(loc("#overviewProjectPill")).to_have_text("canvasqa")
        expect(loc("#overviewUpdatedAt")).not_to_have_text("--")
    elif action == "download-filter":
        page.fill("[data-dc-search]", "无匹配版本")
        page.select_option("[data-dc-env]", "testing")
        expect(loc(".dc-empty")).to_contain_text("当前筛选下没有版本入口")
    elif action == "member-role":
        role = loc("#settingsInviteRole")
        initial = role.input_value()
        role.select_option(index=int(initial == role.locator("option").first.get_attribute("value")))
        assert role.input_value() != initial
        role.select_option(initial)
    elif action == "task-list":
        params = navigate(page, loc("#taskListLink"), PROJECT + "tasks")
        assert params.get("env_key") == ["development"]
        loc("#btnOpenCreateTask:enabled").wait_for()
    elif action == "close-expired-binding":
        expect(loc("#topologyDrawerSummary")).to_contain_text("已失效")
        assert page.is_disabled("#topologyDrawerSave")
        loc("button[data-drawer-close]").press("Enter")
        loc("#topologyBindingDrawer").wait_for(state="hidden")
    elif action in {"read-project-doc", "open-doc-edit", "open-doc"}:
        text = {"read-project-doc": "验收文档", "open-doc-edit": "编辑", "open-doc": "返回详情"}[action]
        path = "/docs/" + document + ("/edit" if action == "open-doc-edit" else "")
        navigate(page, page.get_by_role("link", name=text, exact=True), path)
        if action == "open-doc-edit":
            expect(loc("[name=title]")).to_have_value("验收文档")
        else:
            expect(loc("body")).to_contain_text("本机回读")
    elif action == "bookmarks-tab":
        params = navigate(page, loc('.ws-tab[href*="bookmarks"]'), "/workspace")
        assert params.get("tab") == ["bookmarks"]
        expect(loc(".ws-tab-active")).to_contain_text("网站书签")
    elif action == "reselect-agent":
        navigate(page, page.get_by_text("返回 Agent 管理重新选择"), PROJECT + "agents")
        loc("#filterQuery").wait_for()
    elif action == "clear-device":
        page.fill("#deviceIdInput", "local-qa")
        page.get_by_text("请刷新设备组以核对设备编号。", exact=False).first.wait_for()
        page.fill("#deviceIdInput", "")
        page.press("#btnRefreshDevice", "Enter")
        page.get_by_text("请输入设备编号后刷新设备组。", exact=False).first.wait_for()
    else:
        raise AssertionError(name)
    return action
