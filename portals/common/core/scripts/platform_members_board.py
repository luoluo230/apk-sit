"""Compare a populated project through the normal repository, route and browser."""
import hashlib
import secrets

from playwright.sync_api import expect
from report_browser_cases import check_widths


def check_members_board(page, base, out):
    from repositories.admin.projects_repo import upsert_project
    from repositories.admin.users_repo import upsert_user

    project = "members-qa"
    editors = ["顾南", "周晓雨", "徐帆", "夏晨"]
    viewers = ["许安", "陆衡"]
    for name in editors + viewers:
        upsert_user(name, {"role": "user", "password": hashlib.sha256(secrets.token_bytes(32)).hexdigest()})
    upsert_project(project, dict(name="云岸来信", created_by="林遥", editors=editors, viewers=viewers,
                                 game_id=project, status="active", server_mode="topology"))
    page.set_viewport_size(dict(width=1440, height=900))
    url = base + "/admin/projects/" + project + "/settings?tab=members&env_key=development"
    with page.expect_response(base + "/admin/projects/get/" + project + "?view=members") as response:
        assert page.goto(url).ok
    assert response.value.ok
    members = page.locator("#settingsMemberList tbody tr")
    expect(members).to_have_count(7)
    expect(members.first).to_contain_text("负责人")
    assert members.first.locator("select,button").count() == 0
    for name in editors + viewers:
        expect(page.locator(f'[data-member-role][data-username="{name}"]')).to_have_value(
            "editor" if name in editors else "viewer")
    page.evaluate("document.fonts.ready")
    assert page.evaluate("""performance.getEntriesByType('resource').some(
        r=>r.name.includes('project_settings.css?v=20261230-members'))""")
    page.screenshot(path=out / "surface-30-1440.png", timeout=15000)
    print("Members", page.evaluate("""() => Array.from(document.querySelectorAll(
        '.settings-app h1, .settings-card, .settings-tabs, .settings-query input, .settings-invite select, .settings-invite button, .settings-list th, .settings-list tbody tr:first-child, .settings-list select:first-of-type'
    )).slice(0, 12).map(e => {
      const r = e.getBoundingClientRect();
      return [e.tagName, r.x, r.y, r.width, r.height]
    })"""), flush=True)
    assert page.evaluate("""() => {
      const card = document.querySelector('.settings-card').getBoundingClientRect();
      const search = document.querySelector('#settingsInviteUsername').getBoundingClientRect();
      return card.x === 264 && card.y === 160 && card.width === 1144 && card.height === 610 &&
        search.x === 289 && search.y === 243 && search.height === 40 && search.width === 854;
    }""")
    check_widths(page)
    search = page.locator("#settingsInviteUsername")
    search.fill("许安")
    expect(members).to_have_count(1)
    expect(members).to_contain_text("许安")
    search.fill("不存在的账号")
    expect(page.locator("#settingsMemberList")).to_contain_text("没有匹配的成员")
    search.clear()
    expect(members).to_have_count(7)
    print("Protected owner, editable roles, six widths, search and empty result PASS", flush=True)
