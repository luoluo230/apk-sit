"""Verify only newly generated Jenkins metadata under the disposable browser root."""

from pathlib import Path
import secrets
import shutil
import socket


def check_jenkins(page, base, root, out):
    from data._store import JENKINS_INSTANCES_FILE
    from data.builds import save_jenkins_instances, load_jenkins_instances
    from services import jenkins_manager as jm

    instances = Path(jm.INSTANCES_DIR).resolve()
    assert instances == (root / "jenkins_instances").resolve()
    assert Path(JENKINS_INSTANCES_FILE).resolve().parent == root.resolve()
    assert not load_jenkins_instances()
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
        home = instances / str(port)
        assert not home.exists()
        secret = "https://example.invalid/" + secrets.token_hex(12)
        replacement = "https://example.invalid/" + secrets.token_hex(12)
        record = {"id": "isolated", "port": port, "task_name": "local", "status": "stopped",
                  "jenkins_home": str(home), "feishu_webhook": secret}
        save_jenkins_instances([record])
        assert Path(jm.resolve_jenkins_home(record)) == home
        log = base + "/admin/jenkins/instance-log?instance_id=isolated"
        page.goto(log)
        assert "实例目录不存在" in page.locator("body").inner_text()
        source = root / "fixture" / "jenkins"
        (source / "logs").mkdir(parents=True)
        (source / "logs/jenkins.log").write_text("INFO isolated fixture\n" + secret, encoding="utf-8")
        (source / ".owner").write_text("test-only", encoding="utf-8")
        archive = shutil.make_archive(str(root / "fixture-copy"), "zip", source)
        shutil.unpack_archive(archive, home)
        page.reload()
        assert "isolated fixture" in page.locator(".jm-log-body").inner_text()
        assert secret not in page.content()
        assert {f.relative_to(home).as_posix(): f.read_bytes() for f in home.rglob("*") if f.is_file()} == {
            f.relative_to(source).as_posix(): f.read_bytes() for f in source.rglob("*") if f.is_file()}
        page.screenshot(path=out / "jenkins-log.png")
        for api in ("instance?instance_id=isolated", "list", "list-available"):
            response = page.request.get(base + "/api/jenkins-manage/" + api)
            assert response.ok and "isolated" in response.text() and secret not in response.text()
        page.goto(base + "/admin/jenkins/edit?instance_id=isolated")
        assert secret not in page.content()
        field = page.locator("#editFeishuWebhook")
        assert not field.input_value()
        for expected in (secret, replacement, ""):
            if expected == replacement:
                field.fill(replacement)
            elif not expected:
                page.check("#editFeishuWebhookClear")
            with page.expect_response("**/api/jenkins-manage/update") as saved:
                page.click("#btnSaveEdit")
            assert saved.value.ok and saved.value.json()["success"]
            page.get_by_text("已保存", exact=True).wait_for()
            assert jm.get_instance_by_id("isolated")["feishu_webhook"] == expected
            page.reload()
            assert not field.input_value() and replacement not in page.content() and secret not in page.content()
            assert page.locator("#editFeishuWebhookClear").is_visible() == bool(expected)
        page.screenshot(path=out / "jenkins-edit.png")
        print("isolated Jenkins restore, log read-only, summary, retain/replace/clear", flush=True)
