"""Use a new, authenticated, loopback-only Jenkins home for the 04D.2 gate."""
import argparse
import logging
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
from threading import Thread
import time

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from topology_browser_gate import login
from workstation_browser_gate import isolated_site


INIT = """
import jenkins.model.Jenkins
import hudson.security.HudsonPrivateSecurityRealm
import hudson.security.FullControlOnceLoggedInAuthorizationStrategy
import hudson.model.FreeStyleProject
def j = Jenkins.get()
j.setNumExecutors(0)
def realm = new HudsonPrivateSecurityRealm(false)
if (!realm.getUser('portalqa')) realm.createAccount('portalqa', System.getenv('QA_PASSWORD'))
j.setSecurityRealm(realm)
def policy = new FullControlOnceLoggedInAuthorizationStrategy()
policy.setAllowAnonymousRead(false)
j.setAuthorizationStrategy(policy)
j.setSlaveAgentPort(-1)
j.setNoUsageStatistics(true)
if (!j.getItem('PortalHealth')) {
    def job = j.createProject(FreeStyleProject, 'PortalHealth')
    job.disable()
    job.save()
}
j.save()
"""


def start(home, port, war, password):
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PATH", "JAVA_HOME", "LANG", "LC_ALL", "COMSPEC"}}
    env.update(JENKINS_HOME=str(home), QA_PASSWORD=password, TMP=str(home.parent), TEMP=str(home.parent))
    cmd = [shutil.which("java"), "-Xmx384m", "-Djava.awt.headless=true", f"-Duser.home={home.parent}",
           "-Djenkins.install.runSetupWizard=false", "-Dhudson.model.UpdateCenter.never=true",
           "-Dhttp.proxyHost=127.0.0.1", "-Dhttp.proxyPort=1", "-Dhttps.proxyHost=127.0.0.1",
           "-Dhttps.proxyPort=1", "-jar", str(war), "--httpListenAddress=127.0.0.1",
           f"--httpPort={port}", f"--webroot={home.parent / 'war'}"]
    with (home.parent / "boot.log").open("ab") as stream:
        return subprocess.Popen(cmd, env=env, cwd=home.parent, stdout=stream, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=15)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=10)


def exercise(page, base, home, port, war, password, out):
    url = base + "/api/jenkins/status"
    assert page.request.get(url, params={"instance_id": "missing"}).status == 404

    def verify(label, online, child=None):
        if child is not None:
            deadline = time.monotonic() + 100
            while time.monotonic() < deadline:
                assert child.poll() is None, "Jenkins exited before becoming ready"
                probe = page.request.get(url, params={"instance_id": "probe"}).json()
                if probe.get("ok"):
                    break
                time.sleep(1)
            else:
                log = (home.parent / "boot.log").read_text(encoding="utf8", errors="replace")
                print([line[:180] for line in log.splitlines() if "Exception:" in line][-4:])
                raise AssertionError(probe.get("message"))
        with page.expect_response("**/api/jenkins-manage/list") as inventory:
            page.goto(base + "/admin/jenkins", wait_until="domcontentloaded")
        item, = inventory.value.json()["instances"]
        assert item["status"] == ("running" if online else "stopped"), item["status"]
        row = page.locator("#jenkinsInstanceList tr").filter(has_text=str(port))
        row.get_by_text("运行中" if online else "已停止", exact=True).wait_for()
        result, = page.request.get(base + "/api/jenkins-manage/list-available").json()["instances"]
        assert result["reachable"] is online and result["id"] == "probe", result.get("health_message")
        probe = page.request.get(url, params={"instance_id": "probe"}).json()
        assert probe["ok"] is online and probe["jenkinsUrl"] == f"http://127.0.0.1:{port}"
        assert password not in page.content() and password not in str(result)
        page.screenshot(path=out / (label + ".png"))
        print(label, item["status"], "reachable", result["reachable"], probe["message"], flush=True)

    verify("initial", False)
    for label in ("connected", "recovered"):
        child = start(home, port, war, password)
        try:
            verify(label, True, child)
        finally:
            stop(child)
        verify(label + "-stopped", False)


def main(out, war):
    assert war.is_file() and shutil.which("java")
    out.mkdir(exist_ok=True, parents=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
        root = Path(temp).resolve()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        password, secret = secrets.token_urlsafe(26), secrets.token_urlsafe(26)
        app, db = isolated_site(root, password)
        from config import Config
        from data.builds import save_jenkins_instances, JENKINS_INSTANCES_FILE
        from services import jenkins, jenkins_manager as jm
        assert Path(jm.INSTANCES_DIR).resolve() == root / "jenkins_instances"
        assert Path(JENKINS_INSTANCES_FILE).resolve().parent == root
        home = root / "jenkins_instances" / str(port)
        (home / "init.groovy.d").mkdir(parents=True)
        (home / "init.groovy.d" / "qa.groovy").write_text(INIT, encoding="utf8")
        Config.JENKINS_DEFAULT_USER, Config.JENKINS_DEFAULT_PASSWORD = "portalqa", secret
        Config.JENKINS_JOB_NAME = jenkins.JOB_NAME = "PortalHealth"
        save_jenkins_instances([dict(id="probe", port=port, task_name="临时连通性验证", jenkins_home=str(home))])
        @app.teardown_appcontext
        def close_request_database(_error):
            db.reset_db_connection()

        server = make_server("127.0.0.1", 0, app, threaded=True)
        base = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = pw.chromium.launch(channel="chrome")
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            login(page, base, password)
            exercise(page, base, home, port, war, secret, out)
        finally:
            browser.close()
            server.shutdown()
            thread.join()
            server.server_close()
            db.reset_db_connection(close_all=True)
    print("Temporary home removed, isolated connection recovery PASS", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--war", type=Path, required=True)
    opts = parser.parse_args()
    main(opts.out.resolve(), opts.war.resolve())
