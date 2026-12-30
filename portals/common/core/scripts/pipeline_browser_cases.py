"""Offline Jenkins archives for the disposable workstation browser gate."""
from datetime import datetime
import json
from pathlib import Path


def check_pipeline_layout(page, out, state):
    """Compare measured CSS pixels against the three approved 1440 × 900 pipeline layouts."""
    expected = {
        ".vw-scope": [264, 160, 1144, 96], ".vw-pipe": [264, 280, 1144, 328],
        ".vw-history": [264, 632, 1144, 232], ".vw-history thead": [288, 704, 1096, 40],
    }
    if state == "loading":
        expected[".vw-placeholder"] = [376, 306, 152, 28]
        for i in range(4):
            expected[f".vw-skeleton div:nth-child({i + 1})"] = [288 + i * 278, 360, 262, 100]
        assert page.locator("#btnCreateVersionGroup").is_disabled()
    else:
        expected[".vw-select"] = [368, 300, 144, 40]
        for i in range(4):
            expected[f'[data-step="{i}"]'] = [288 + i * 282, 368, 250, 88]
        index, tone = ("1", "danger") if state == "retry" else ("2", "primary")
        assert page.locator(f'.vw-stage[data-color="{tone}"] [data-step="{index}"][aria-current=step]').count() == 1
        assert page.locator(".vw-actions [data-tone=primary]").count() == 1
    measured = page.evaluate("""selectors => Object.fromEntries(selectors.map(selector => {
        const r = document.querySelector(selector).getBoundingClientRect();
        return [selector, [r.x, r.y, r.width, r.height].map(Math.round)];
    }))""", list(expected))
    if out:
        (out / f"02-pipeline-{state}.json").write_text(json.dumps(measured, indent=2), encoding="utf8")
    assert measured == expected, {k: (v, expected[k]) for k, v in measured.items() if v != expected[k]}


def check_missing_baseline(page):
    from models.db import get_cursor
    from services.release.scope_resolver import resolve_scope
    from services.release.storage import _upsert_bundle, upsert_scope

    with page.expect_response("**/ensure-release-order", timeout=31000) as refused:
        page.locator('#vwDialog [type="submit"]').click()
    assert refused.value.status == 400 and "回滚基线" in refused.value.json()["error"]
    page.locator("#vwDialog [role=alert]", has_text="回滚基线").wait_for()
    assert page.locator('#vwDialog [name="reason"]').input_value() == "验证发版信息保存"
    scope = resolve_scope("nightbay", "production", "1001", platform="android", auto_create=False)
    assert scope and not scope.get("active_bundle_id")
    with get_cursor() as cur:
        assert not cur.execute("SELECT 1 FROM release_orders WHERE project_id=?", ("nightbay",)).fetchone()
        _upsert_bundle(cur, {
            "bundle_id": "gate-previous", "project_id": "nightbay", "scope_id": scope["scope_id"],
            "env_key": "production", "channel_id": "1001", "platform": "android",
            "version_name": "1.2.0", "version_code": "24999", "publish_status": "published",
            "published_by": "林遥", "published_at": "2026-12-27T12:00:00",
        })
    upsert_scope({**scope, "active_bundle_id": "gate-previous"})


def archive_build(row, number, result, clock, seconds):
    from config import Config, DATA_DIR
    from data.builds import JENKINS_INSTANCES_FILE, save_jenkins_instances
    from services import build_history_service as history

    home = Path(Config.JENKINS_INSTANCES_DIR) / "archived"
    assert home.is_relative_to(DATA_DIR)
    assert Path(history.BUILD_VERSION_RECORDS_FILE).parent == Path(DATA_DIR)
    assert Path(JENKINS_INSTANCES_FILE).parent == Path(DATA_DIR)
    folder = home / "jobs" / (Config.JENKINS_JOB_NAME or "Android") / "builds" / str(number)
    folder.mkdir(parents=True)
    stamp = datetime.fromisoformat(f"2026-12-28T{clock}:00")
    xml = (f"<build><result>{result}</result><duration>{seconds * 1000}</duration>"
           f"<timestamp>{int(stamp.timestamp() * 1000)}</timestamp></build>")
    (folder / "build.xml").write_text(xml, encoding="utf8")
    (folder / "log").write_text(f"isolated job #{number} finished: {result}", encoding="utf8")
    save_jenkins_instances([{"id": "isolated", "name": "华东节点 03", "jenkins_home": str(home), "status": "stopped"}])
    from data.builds import record_build_version

    record_build_version(
        "isolated", number, row["id"], "nightbay", job_name=Config.JENKINS_JOB_NAME or "Android",
        snapshot={**row, "channel_id": "1001", "triggered_by": "林遥"},
    )


def check_version_guards(page, row):
    from platform_admin_cases import post
    from repositories.admin import versions_repo

    path = "/admin/projects/nightbay/versions/"
    before = versions_repo.list_versions("nightbay")
    for bulk in (False, True):
        post(page, path + "create", {
            "env_key": "production", "channel_id": "1001", "platform": "android",
            "version_name": row["version_name"], "version_code": "25002",
            "apply_all_channels": bulk, "pipeline": {},
        }, 400)
    for values in ({"pipeline": {}}, {"jenkins_job_id": None}, {"resource_server_url": ""},
                   {"edit_scope": "version_group", "env_key": "development", "pipeline": {}},
                   {"edit_scope": "version_group", "platform": "ios", "pipeline": {}},
                   {"edit_scope": "unknown", "pipeline": {}}):
        post(page, path + "update", {"id": row["id"], "edit_scope": "version_code", **values}, 400)
    assert versions_repo.list_versions("nightbay") == before
    print("VersionCode: create, bulk, empty fields and stale group rejected, rows unchanged")


def check_group_save(page, base, row):
    from urllib.parse import urlencode
    from playwright.sync_api import expect
    from platform_admin_cases import post
    from repositories.admin import versions_repo

    root = "/admin/projects/nightbay"
    scope = {"version_name": row["version_name"], "env_key": "production", "platform": "android"}
    for bad in ({"env_key": "removed"}, {"platform": ""}, {"env_key": ""}):
        for path in ("/version-groups/update", "/versions/delete-group"):
            post(page, root + path, {**scope, **bad, "pipeline_template": {}}, 400)
    before = versions_repo.list_versions("nightbay")
    sibling = {**row, "id": "nightbay::devgate", "env_key": "development", "stage": "dev",
               "scope_id": "", "rollout_percentage": 11}
    versions_repo.save_versions("nightbay", [*before, sibling])
    url = base + root + "/version-groups/build-config?" + urlencode({**scope, "from": "version-group"})
    assert page.goto(url).ok
    button = page.locator("#btnSaveBuildConfig")
    expect(button).to_be_enabled(timeout=12000)
    page.locator('[data-section-tab="client_policy"]').click()
    rollout = page.locator('[name="rollout_percentage"]')
    rollout.fill("37")
    with page.expect_response("**/version-groups/update", timeout=12000) as saved:
        button.click()
    assert saved.value.ok, saved.value.text()
    expect(button).to_be_enabled(timeout=12000)
    page.reload()
    expect(button).to_be_enabled(timeout=12000)
    expect(rollout).to_have_value("37")
    rows = versions_repo.list_versions("nightbay")
    untouched = [v for v in before if v["version_name"] != row["version_name"]]
    assert [v for v in rows if v["version_name"] != row["version_name"]] == untouched
    actual = sorted((v["env_key"], v["rollout_percentage"]) for v in rows if v["version_name"] == row["version_name"])
    assert actual == [("development", 11), ("production", 37), ("production", 37)], actual
    groups = page.request.get(base + root + "/version-groups").json()["version_groups"]
    assert sorted((g["env_key"], g["version_code_count"]) for g in groups if g["version_name"] == row["version_name"]) == [
        ("development", 1), ("production", 2)]
    print("Group save persisted after reload, two snapshots updated, same-name development version unchanged")
    check_build_events(page, base, row)


def check_build_events(page, base, row):
    from urllib.parse import urlencode
    from services import build_history_service as history

    events = base + "/api/projects/nightbay/build-events"
    query = {"version_id": row["id"], "channel_id": "1001", "platform": "android",
             "env_key": "production", "version_name": row["version_name"]}
    url = events + "?" + urlencode(query)
    before = history._load_records()
    selected = [rec for rec in before if rec.get("instance_id") == "isolated" and rec.get("project_id") == "nightbay"]
    assert sorted(rec["build_number"] for rec in selected) == [8419, 8421, 8422], (len(before), len(selected))
    assert not any("pipeline" in rec or "jenkins_params" in rec for rec in selected)
    res = page.request.get(url)
    assert res.ok, res.status
    build = res.json()["data"]["build"]
    assert build["version_code"] == "25001" and build["result"] == "SUCCESS"
    assert build["triggered_by"] == "林遥" and build["build_number"] == 8422
    assert page.request.get(url, headers={"If-None-Match": res.headers["etag"]}).status == 304
    stream = page.request.get(events + "/stream?" + urlencode(query), timeout=8000)
    assert stream.ok and "event: done" in stream.text() and "25001" in stream.text()
    for key, value in (("env_key", "development"), ("platform", "ios"), ("channel_id", "1002"),
                       ("version_id", "nightbay::devgate"), ("version_name", "retired")):
        response = page.request.get(events + "?" + urlencode({**query, key: value}))
        assert response.ok and response.json()["data"]["build"] is None, key
    assert history._load_records() == before
    detail = base + "/admin/projects/nightbay/environments/production/channels/1001/build?detail=1&" + urlencode(query)
    with page.expect_response("**/build-events?**", timeout=16000) as polled:
        assert page.goto(detail).ok
    assert polled.value.ok and "env_key=production" in polled.value.url, polled.value.url
    assert polled.value.json()["data"]["build"]["build_number"] == 8422
    page.get_by_text("#8422", exact=False).first.wait_for()
    page.select_option("#cjVersionCodeSelect", "nightbay::e0240000")
    page.locator("#cjBuildActivity").get_by_text("#8419", exact=False).first.wait_for()
    assert "detail=1" in page.url and page.reload().ok
    page.locator("#cjBuildActivity").get_by_text("#8419", exact=False).first.wait_for()
    for invalid in ("nightbay::missing", "duskbay::e0240000"):
        with page.expect_response("**/build-journey?**") as response:
            assert page.goto(detail.split("&", 1)[0] + "&" + urlencode({**query, "version_id": invalid})).ok
        assert response.value.status == 400
        page.locator("#cjBuildMain").get_by_text("重新选择版本", exact=False).wait_for()
        assert not page.locator("#cjVersionCodeSelect").count()
        assert page.locator("#cjBuildActivity").is_hidden()
    print("Archived build: scoped detail, selection, reload, stale links, ETag 304 and SSE verified")


def check_history(page):
    rows = page.locator("#vwBuilds tr").all_inner_texts()
    assert len(rows) == 2, rows
    for row, values in zip(rows, (("#8421", "25001", "02:17", "失败"), ("#8419", "25000", "07:53", "成功"))):
        assert "华东节点 03" in row and all(value in row for value in values), rows
    page.locator('[data-log="0"]').click()
    page.locator("#vwDialog pre", has_text="isolated job #8421 finished: FAILURE").wait_for()
    page.keyboard.press("Escape")


def check_deep_links(page, base, row, path):
    from urllib.parse import parse_qs, urlencode, urlsplit

    endpoint = base + "/admin/projects/nightbay/versions?env_key=production&channel_id=1001&platform=android"

    def visit(**params):
        assert page.goto(endpoint + "&" + urlencode(params), wait_until="domcontentloaded", timeout=31000).ok
        page.locator('#versionGroups[aria-busy="false"]').wait_for(timeout=31000)

    vid = row["id"]

    project = base + "/admin/projects/nightbay/"
    for source, selector in (
        ("build-history?scoped=1&" + urlencode({"version_id": vid}), "#buildJourneyEntryLink"),
        (f"versions/{vid}/build-config?from=version-group", ".workflow-heading a.ui-secondary"),
    ):
        response = page.goto(project + source)
        assert response.ok and not response.request.redirected_from
        link = page.locator(selector).get_attribute("href")
        assert urlsplit(link).path == "/admin/projects/nightbay/versions"
        params = parse_qs(urlsplit(link).query)
        assert params == dict(version_id=[vid], action=["focus_build"], env_key=["production"],
                              channel_id=["1001"], platform=["android"]), params
        response = page.goto(base + link)
        assert response.ok and not response.request.redirected_from
        page.locator(".vw-track").wait_for(timeout=31000)
        assert page.evaluate("window.VersionWorkspace.state.current.row.id") == vid
        assert page.locator('button[data-step="1"]').evaluate("button => document.activeElement === button")
    visit(action="focus_build", version_id="nightbay::missing")
    assert "重新选择版本" in page.locator("#versionGroups [role=alert]").inner_text()
    assert not page.locator(".vw-track").count()
    print("Build history and config focus the selected version directly, stale version rejected", flush=True)
    visit(vc_drawer=vid.split("::")[-1])
    assert "VersionCode 25001" in page.locator("#vwDialog[open]").inner_text()
    assert page.locator("#vwDialog .vw-tools a").count() == 4
    visit(action="edit_release", version_id=vid)
    assert page.locator('#vwDialog[open] [name="reason"]').input_value() == "验证发版信息保存"
    visit(download_vc=vid)
    link = page.locator("#vwDialog[open] a", has_text="本地下载")
    link.wait_for(timeout=31000)
    url = link.get_attribute("href")
    assert url.startswith(base + "/pub/download/")
    response = page.request.get(url, headers={"Range": "bytes=0-11"}, max_redirects=0)
    assert response.status == 206 and response.body() == b"browser-gate", response.status
    assert response.headers["content-range"].endswith(f"/{path.stat().st_size}")
    visit(vc_drawer="duskbay::" + vid.split("::")[-1])
    assert "不属于当前项目" in page.locator("#versionGroups [role=alert]").inner_text()
    assert not page.locator("#vwDialog[open]").count()
    page.locator('[data-do="clear"]').click()
    page.locator(".vw-track").wait_for(timeout=31000)
    assert "vc_drawer=" not in page.url
    page.locator("#vwProject").select_option("duskbay")
    page.wait_for_url("**/duskbay/versions?env_key=testing**", timeout=31000)
    page.locator('#versionGroups[aria-busy="false"]').wait_for(timeout=31000)
    assert page.locator("#versionEnv").input_value() == "testing"
    assert "#8422" not in page.locator("#vwBuilds").inner_text()
