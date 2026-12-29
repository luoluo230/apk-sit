"""Use a single disposable browser profile across two logins."""
import hashlib
from urllib.parse import urlsplit

from topology_browser_gate import login


def check_favorites(page, base, password, out):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin.users_repo import upsert_user
    from services.admin.user_favorites_service import get_user_favorites

    owner = "林遥"
    other = "favviewer"
    upsert_user(other, dict(role="user", allowed_modules=["projects"],
                           password=hashlib.sha256(password.encode()).hexdigest()))
    upsert_project("favqa", dict(name="收藏测试", created_by=owner, viewers=[other],
                                   status="active", server_mode="topology"))
    calls = []
    page.on("request", lambda req: calls.append((req.method, urlsplit(req.url).path))
            if "/api/user/favorites" in req.url else None)
    page.evaluate("""() => {
        localStorage.setItem('p01_project_favorites', '["unowned"]');
        localStorage.setItem('pm_page_favorite_global_projects', '1');
    }""")

    def enter():
        calls.clear()
        page.goto(base + "/admin/projects")
        page.locator('[data-card-menu="favqa"]').wait_for()
        page.evaluate("() => PmUserFavorites.load()")
        assert calls == [("GET", "/api/user/favorites")], calls

    def menu(label):
        page.click('[data-card-menu="favqa"]')
        button = page.locator("#p01CardMenu").get_by_text(label, exact=True)
        button.wait_for()
        return button

    enter()
    assert not get_user_favorites(owner)["project_favorites"]
    page.route("**/api/user/favorites/toggle-project", lambda route: route.abort(), times=1)
    menu("收藏项目").click()
    page.get_by_text("未能确认项目收藏，请刷新后重试", exact=True).wait_for()
    assert not get_user_favorites(owner)["project_favorites"]
    page.screenshot(path=out / "favorite-rejected.png")
    with page.expect_response("**/api/user/favorites/toggle-project") as saved:
        menu("收藏项目").evaluate("b=>{b.click();b.click()}")
    assert saved.value.ok and get_user_favorites(owner)["project_favorites"] == ["favqa"]
    assert calls.count(("POST", "/api/user/favorites/toggle-project")) == 2, calls
    page.click("#p01New")
    with page.expect_response("**/api/user/favorites/toggle-page") as pinned:
        page.click("#p01Favorite")
    assert pinned.value.ok and get_user_favorites(owner)["page_favorites"] == {"global::projects": True}
    enter()
    menu("取消收藏")
    page.keyboard.press("Escape")
    page.click("#p01New")
    assert page.inner_text("#p01Favorite") == "取消页面收藏"
    page.goto(base + "/logout")
    login(page, base, password, other)
    enter()
    menu("收藏项目")
    page.keyboard.press("Escape")
    page.click("#p01New")
    assert page.inner_text("#p01Favorite") == "收藏页面"
    assert get_user_favorites(other) == {"project_favorites": [], "page_favorites": {}}
    assert get_user_favorites(owner)["project_favorites"] == ["favqa"]
    page.screenshot(path=out / "favorite-second-account.png")
    print("One read, denied write, one retry for two clicks, persisted project/page and account isolation PASS", flush=True)
