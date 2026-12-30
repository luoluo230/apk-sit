"""Real search index, permission changes and direct navigation in a disposable site."""
from hashlib import sha256
from urllib.parse import urlsplit, parse_qs

from playwright.sync_api import expect
from platform_admin_cases import post
from topology_browser_gate import login

PID = "lookupqa"
PROJECT = "/admin/projects/" + PID
KEY = "lookupqa"
ACTOR = "lookupqa-user"


def seed(page, base, password):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin.users_repo import upsert_user
    from repositories.registry.version_row_repo import get_version_row_repository
    from repositories import release_orders
    from services.release.storage import upsert_scope

    upsert_user(ACTOR, {"role": "user", "allowed_modules": ["projects", "docs"],
                        "password": sha256(password.encode()).hexdigest()})
    upsert_project(PID, dict(name="检索验收", game_id=PID, status="active", server_mode="topology",
                             created_by="林遥", editors=[ACTOR], platforms=["android"]))
    scope = dict(project_id=PID, scope_id="lookup-test", env_key="testing", channel_id="1001", platform="android")
    upsert_scope({**scope, "active_bundle_id": ""})
    version = {**scope, "id": PID + "::test", "version_name": "lookupqa-test", "version_code": "567"}
    get_version_row_repository().save(version["id"], PID, version)
    release_orders.insert(order_id="lookupqa-order", project_id=PID, env_key="testing", channel_id="1001",
                          platform="android", version=version, scope=scope, binding={}, status="draft",
                          reason="test", record_payload={"release_reason_type": "scopecheck"},
                          actor="林遥", now="2026-12-29T15:00:01")
    page.goto(base + PROJECT + "/tasks")
    page.locator("#btnOpenCreateTask:enabled").wait_for()
    post(page, PROJECT + "/tasks/create", {"title": KEY + " 任务-" + "x" * 52, "assign_to_user": "林遥"})
    doc = post(page, "/docs", {"title": KEY + " 文档", "content": "隔离文档正文", "project_id": PID})
    return doc["id"]


def check_scope(browser, base, password, hits):
    from repositories.admin.users_repo import get_user, upsert_user
    from repositories.admin.projects_repo import get_project, upsert_project

    peer = browser.new_page()
    login(peer, base, password, ACTOR)

    def verify(expected):
        result = hits(peer)
        assert {key for key, items in result.items() if items} == expected, result
        response = peer.goto(base + "/admin/search?q=" + KEY)
        assert response.ok
        links = peer.locator("table a").evaluate_all("links => links.map(a => a.getAttribute('href'))")
        assert sorted(links) == sorted(item["link"] for group in result.values() for item in group)
        assert peer.request.get(base + "/admin/users").status == 403

    verify({"projects", "tasks", "versions", "release_orders"})
    account = get_user(ACTOR)
    upsert_user(ACTOR, {**account, "allowed_modules": ["docs"]})
    verify(set())
    assert peer.request.get(base + PROJECT + "/overview").status == 403
    upsert_user(ACTOR, account)
    upsert_project(PID, {**get_project(PID), "editors": []})
    verify(set())
    assert peer.request.get(base + PROJECT + "/tasks").status == 403
    peer.close()
    print("Search API, suggestion counts and full page respect module, project and directory grants PASS", flush=True)


def check_search(browser, page, base, password, out):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)[:120]))
    page.set_viewport_size({"width": 1440, "height": 900})
    page.set_default_timeout(12000)
    doc_id = seed(page, base, password)

    def hits(actor):
        data = actor.request.get(base + "/api/admin/search?q=" + KEY).json()
        groups = data["results"]
        assert data["total"] == len(data["hits"]) == sum(len(items) for items in groups.values())
        return groups

    groups = hits(page)
    assert len(groups) == 6 and all(len(items) == 1 for items in groups.values()), groups
    assert page.request.get(base + "/api/admin/search?q=scopecheck").json()["total"] == 1
    check_scope(browser, base, password, hits)
    field = page.locator("[data-shell-search]")
    suggestions = page.locator(".ops-shell-search-hit")
    page.route("**/api/admin/search?q=*", lambda route: route.abort(), times=1)
    field.fill("retry")
    dropdown = page.locator("[data-shell-search-dropdown]")
    expect(dropdown).to_be_visible()
    assert not suggestions.count() and "没有匹配结果" not in dropdown.inner_text()
    field.fill(KEY)
    expect(suggestions).to_have_count(6)
    page.screenshot(path=out / "suggestions.png")
    field.fill("unmatched-filter")
    expect(suggestions).to_have_count(0)
    expect(dropdown).to_contain_text("没有匹配结果")
    field.fill(KEY)
    expect(suggestions).to_have_count(6)
    field.press("Enter")
    page.wait_for_url(base + "/admin/search?q=" + KEY)
    expect(page.locator("table a")).to_have_count(6)
    expect(page.locator(".admin-search form button")).to_have_css("background-color", "rgb(32, 89, 211)")
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert page.locator(".search-groups td").evaluate_all(
            "cells => cells.length && cells.every(cell => cell.scrollWidth <= cell.clientWidth + 1)"), width
        if width in (375, 1440):
            page.screenshot(path=out / f"search-{width}.png", full_page=True)
    page.set_viewport_size({"width": 1440, "height": 900})
    for key in ("projects", "users", "tasks", "docs", "release_orders", "versions"):
        link = groups[key][0]["link"]
        if key != "projects":
            page.goto(base + "/admin/search?q=" + KEY)
        with page.expect_navigation(wait_until="domcontentloaded") as result:
            page.locator(f'table a[href="{link}"]').click()
        assert result.value.ok, (key, page.url, result.value.status)
        if key == "projects":
            assert urlsplit(page.url).path == PROJECT + "/overview"
        elif key == "users":
            expect(page.locator("#userSearch")).to_have_value(ACTOR)
            expect(page.locator("#usersTable tr[data-username]")).to_have_count(1)
            expect(page.locator("#usersTable tr[data-username]")).to_have_attribute("data-username", ACTOR)
            page.fill("#userSearch", "")
            expect(page.locator("#usersTable tr[data-username]").nth(1)).to_be_visible()
        elif key == "tasks":
            expect(page.locator(".team-task:focus")).to_contain_text(KEY)
        elif key == "docs":
            assert urlsplit(page.url).path == "/docs/" + doc_id
            expect(page.locator("body")).to_contain_text("隔离文档正文")
        elif key == "release_orders":
            assert urlsplit(page.url).path == PROJECT + "/release-orders/lookupqa-order"
            expect(page.locator("body")).to_contain_text("lookupqa-test")
        else:
            expect(page.locator("#versionEnv")).to_have_value("testing")
            expect(page.locator("#versionChannel")).to_have_value("1001")
            expect(page.locator("#versionPlatform")).to_have_value("android")
            expect(page.locator("#versionGroups")).to_contain_text("lookupqa-test")
            assert parse_qs(urlsplit(page.url).query)["version_id"] == [PID + "::test"]
        print("Search click", key, "PASS", flush=True)
    assert not errors, errors
