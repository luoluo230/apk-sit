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
    history._save_records([*history._load_records(), {
        "instance_id": "isolated", "version_id": row["id"], "project_id": "nightbay",
        "build_number": number, "created_at": stamp.isoformat(),
    }])


def check_history(page):
    rows = page.locator("#vwBuilds tr").all_inner_texts()
    assert len(rows) == 2, rows
    for row, values in zip(rows, (("#8421", "25001", "02:17", "失败"), ("#8419", "25000", "07:53", "成功"))):
        assert "华东节点 03" in row and all(value in row for value in values), rows
    page.locator('[data-log="0"]').click()
    page.locator("#vwDialog pre", has_text="isolated job #8421 finished: FAILURE").wait_for()
    page.keyboard.press("Escape")


def check_deep_links(page, base, row, path):
    from urllib.parse import urlencode

    endpoint = base + "/admin/projects/nightbay/versions?env_key=production&channel_id=1001&platform=android"

    def visit(**params):
        assert page.goto(endpoint + "&" + urlencode(params), wait_until="domcontentloaded", timeout=31000).ok
        page.locator('#versionGroups[aria-busy="false"]').wait_for(timeout=31000)

    vid = row["id"]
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
