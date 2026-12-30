"""Additional route checks kept separate from old/new performance comparisons."""
from pathlib import Path
import secrets
import socket
from urllib.parse import urlsplit

from playwright.sync_api import expect

from platform_performance_cases import platform_task
from platform_interactions import edit_draft, navigate

REMAINING = {
    "03-build-history": "history-build-focus",
    "04-channels": "channels-json",
    "07-runtime": "runtime-service-filter",
    "23-audit-log": "redirect-audit-filter",
    "25-channel-bindings": "bindings-json",
    "46-edit": "isolated-jenkins-draft",
    "47-instance-log": "isolated-jenkins-log",
}


def isolated_instance(root, stack):
    from data._store import JENKINS_INSTANCES_FILE
    from data.builds import save_jenkins_instances, load_jenkins_instances
    from services import jenkins_manager as jm

    instances = Path(jm.INSTANCES_DIR).resolve()
    assert instances == (root / "jenkins_instances").resolve()
    assert Path(JENKINS_INSTANCES_FILE).resolve().parent == root.resolve()
    assert not load_jenkins_instances()
    reserved = stack.enter_context(socket.socket())
    reserved.bind(("127.0.0.1", 0))
    port = reserved.getsockname()[1]
    home = instances / str(port)
    assert not home.exists()
    secret = "https://example.invalid/" + secrets.token_hex(10)
    record = dict(id="perf-local", port=port, task_name="本机隔离验收", status="stopped",
                  jenkins_home=str(home), feishu_webhook=secret)
    (home / "logs").mkdir(parents=True)
    log = home / "logs/jenkins.log"
    content = "INFO isolated log check\n" + secret
    log.write_text(content, encoding="utf8")
    save_jenkins_instances([record])
    assert Path(jm.resolve_jenkins_home(record)) == home

    def unchanged():
        assert load_jenkins_instances() == [record]
        assert log.read_text(encoding="utf8") == content
    stack.callback(unchanged)


def exercise(page, response, name):
    loc = page.locator
    if name == "23-audit-log":
        previous = response.request.redirected_from
        assert previous and previous.response().status in (301, 302, 303, 307, 308)
        assert urlsplit(previous.url).path.endswith("/" + name[3:])
    if name == "03-build-history":
        assert not response.request.redirected_from
        params = navigate(page, loc("#buildJourneyEntryLink"), "/admin/projects/canvasqa/versions")
        assert params["action"] == ["focus_build"] and params["env_key"] == ["development"]
    elif name == "07-runtime":
        assert not response.request.redirected_from
        with page.expect_response(lambda r: "/runtime-overview?" in r.url and "service_q=qa" in r.url) as result:
            loc("#p16ServiceSearch").fill("qa")
        assert result.value.ok and "service_q=qa" in page.url
    elif name == "23-audit-log":
        platform_task(page, "audit")
    elif name == "46-edit":
        field = loc("#editTaskName")
        expect(field).to_have_value("本机隔离验收")
        assert "example.invalid/" not in page.content()
        edit_draft(page, field)
    elif name == "47-instance-log":
        log = loc(".jm-log-body")
        expect(log).to_contain_text("isolated log check")
        expect(log).to_contain_text("通知地址已隐藏")
        assert "example.invalid/" not in page.content()
        params = navigate(page, page.get_by_role("link", name="编辑实例", exact=True), "/admin/jenkins/edit")
        assert params.get("instance_id") == ["perf-local"]
        expect(loc("#editTaskName")).to_have_value("本机隔离验收")
    else:
        raise AssertionError(name)
