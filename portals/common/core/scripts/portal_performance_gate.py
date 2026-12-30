"""Run identical Chrome tasks on separate checkouts using disposable local state."""
import argparse
import base64
import json
import logging
import math
import os
import re
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
import secrets
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from platform_performance_cases import PAGES, platform_task
from platform_interactions import INTERACTIONS, check_interaction
from platform_remaining_routes import REMAINING, exercise, isolated_instance
from platform_surfaces import focus_task, performance_routes, prepare_pages

DESTINATIONS = {}
INTERACTIVE = set()
DOCUMENT = ""

PROJECT = "/admin/projects/canvasqa/"
CASES = {
    "projects": ("/admin/projects", ".pl-card"),
    "members": (PROJECT + "settings?tab=members&env_key=development", "[data-member-role]"),
    "accounts": ("/admin/users", "#userSearch"),
    "editor": ("/admin/site-config/editor/dev", "article.editor-card"),
    "maintenance": ("/admin/projects/baasqa/baas-gm/realmqa?env_key=development", "#gmMaintSaveBtn:enabled"),
    "topology": (PROJECT + "topologies/canvas?env_key=development&topology_id=default-qa", "#nodeLayer > *"),
}


def seed():
    from repositories.admin.projects_repo import upsert_project
    from server_frameworks.topology_plane import open_topology
    from services.ops import topology_registry as registry
    from services.baas.service_crud import create_service

    for pid, mode in [("canvasqa", "topology"), ("baasqa", "casual_baas")]:
        upsert_project(pid, dict(name=pid, game_id=pid, server_mode=mode, created_by="林遥",
                                 editors=["editor"], viewers=["reader"], status="active"))
    create_service({"service_id": "realmqa", "project_id": "baasqa", "name": "realmqa", "env_key": "development"})
    open_topology("canvasqa", "development", "default-qa", "保留的拓扑", "林遥")
    graph = registry._core_minimal_topology_content("canvasqa", "development")
    registry._save_topology_scoped("canvasqa", "development", "default-qa", graph)
    return len(graph["nodes"])


def task(page, name):
    if name in PAGES:
        platform_task(page, name)
    elif name == "projects":
        page.fill("#p01Search", "没有此项目")
        page.get_by_text("没有匹配的项目", exact=True).wait_for()
        page.click("#plClearQuery")
        assert page.locator(".pl-card").count() == 2
    elif name == "members":
        field = page.locator("#settingsInviteUsername")
        field.fill("reader")
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.id") == "settingsInviteRole"
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.id") == "settingsInviteBtn"
        field.fill("")
    elif name == "accounts":
        page.fill("#userSearch", "林遥")
        page.locator('tr[data-username="林遥"]').wait_for()
        page.fill("#userSearch", "")
    elif name == "editor":
        count = page.locator("article.editor-card").count()
        page.click("#cloneModuleBtn")
        assert page.locator("article.editor-card").count() == count + 1
    elif name == "maintenance":
        page.focus("#gmMaintSaveBtn")
        page.keyboard.press("Enter")
        page.locator("#gmConfirm").wait_for()
        page.keyboard.press("Escape")
        page.locator("#gmConfirm").wait_for(state="hidden")
        assert page.evaluate("document.activeElement.id") == "gmMaintSaveBtn"
    elif name == "topology":
        card = page.locator("#nodeLayer > *").first
        assert page.locator("#nodeLayer > *").count() == 6
        card.click()
        assert page.input_value("#insNodeId") == "gateway-01", page.input_value("#insNodeId")


def time_selection(page):
    # Start inside the click event, excluding locator stability waits and initial network activity.
    page.wait_for_timeout(550)
    readings = []
    for i in range(24):
        card = page.locator("#nodeLayer > *").nth((i + 1) % 6)
        card.evaluate("""el => {
            window.nextSelection = new Promise(resolve => {
                document.addEventListener('click', () => {
                    const start = performance.now();
                    requestAnimationFrame(() => {
                        const selected = document.querySelectorAll("#nodeLayer .sel");
                        const width = selected[0]?.getBoundingClientRect().width;
                        resolve({ms:performance.now()-start, reused:el.isConnected, width,
                                 count:selected.length, node:document.querySelector('#insNodeId').value});
                    });
                }, {capture:true, once:true});
            });
        }""")
        card.click()
        row = page.evaluate("window.nextSelection")
        assert row["count"] == 1 and row.get("width") and row["node"], row
        readings.append(row)
    assert len({r["node"] for r in readings}) == 6
    return readings


class AgentEvents:
    """Only a change notification followed by its own refresh may explain a repeated GET."""

    def __init__(self, page):
        self.stream = self.change = None
        self.pending = {}
        self.refreshes = []
        self.session = page.context.new_cdp_session(page)
        self.session.send("Network.enable")
        self.session.on("Network.requestWillBeSent", self.request)
        self.session.on("Network.responseReceived", self.response)
        self.session.on("Network.eventSourceMessageReceived", self.message)

    def response(self, event):
        refresh = self.pending.pop(event["requestId"], None)
        if refresh and event["response"]["url"] == refresh[0]:
            self.refreshes.append(refresh)

    def message(self, event):
        if event["requestId"] == self.stream and event["eventName"] == "change":
            self.change = event["timestamp"]

    def request(self, event):
        req = event["request"]
        path = urlsplit(req["url"]).path
        if path == "/api/ops-platform/agents/stream" and event.get("type") == "EventSource":
            self.stream, self.change = event["requestId"], None
        if self.change is None or path != "/api/ops-platform/agents" or req["method"] != "GET":
            return
        frames = event["initiator"].get("stack", {}).get("callFrames", [])
        delay = event["timestamp"] - self.change
        self.change = None
        if 0 <= delay < 0.25 and any(
                f["functionName"] == "refreshAgents" and
                urlsplit(f["url"]).path == "/static/ops_platform_agent_control.js" for f in frames):
            self.pending[event["requestId"]] = (req["url"], round(delay * 1000, 2))


def sample(page, base, name, out, mode, repeat):
    errors, calls = [], []
    navigation = 0
    events = AgentEvents(page) if name in {"22-agents", "48-agent-detail"} else None
    visits = {}

    def on_request(request):
        if request.resource_type in ("fetch", "xhr"):
            visits[request] = navigation


    def on_response(resp):
        nonlocal navigation
        if resp.request.is_navigation_request() and resp.frame == page.main_frame:
            navigation += 1
        path = urlsplit(resp.url).path
        if resp.status >= 400:
            errors.append([path, resp.status])
        if resp.request.resource_type in ("fetch", "xhr"):
            calls.append([visits.pop(resp.request, navigation), resp.request.method, resp.url.removeprefix(base), resp.status])
    def on_error(exc):
        errors.append(str(exc)[:150])

    page.on("request", on_request)
    page.on("response", on_response)
    page.on("pageerror", on_error)
    record = {"name": name, "mode": mode, "repeat": repeat, "errors": errors}
    try:
        path, ready = CASES[name]
        expected = DESTINATIONS.get(name, path).format(document=DOCUMENT)
        path = path.format(document=DOCUMENT)
        response = page.goto(base + path, wait_until="domcontentloaded", timeout=40000)
        record["destination"] = urlsplit(page.url).path
        assert response.ok and record["destination"] == urlsplit(expected).path, (response.status, page.url)
        page.locator(ready).first.wait_for(timeout=25000)
        if name == "00-api-docs":
            assert page.locator("#api-operations summary, #swagger-ui .opblock-tag").count(), "OpenAPI definitions unavailable"
        if name == "accounts":
            page.locator('tr[data-username="林遥"]').wait_for()
        record["ready"] = round(page.evaluate("performance.now()"))
        record["dom"] = round(page.evaluate("performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd"))
        if name == "36-test-devices":
            page.locator("[data-td-count]").filter(has_text=re.compile(r"共\s*\d+\s*台")).wait_for(timeout=15000)
            page.locator("[data-td-rows] tr").first.wait_for()
            record["device_ready"] = round(page.evaluate("performance.now()"))
        if name == "19-users":
            page.locator('#usersTable tr[data-username="林遥"]').wait_for(timeout=25000)
            record["account_ready"] = round(page.evaluate("performance.now()"))
        if mode == "zoom":
            record["viewport"] = page.evaluate("[innerWidth,innerHeight]")
            record["zoom"] = page.evaluate("devicePixelRatio")
            assert record["zoom"] == 2
        record["overflow"] = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        started = perf_counter()
        if mode == "directory":
            field = page.locator("#userSearch")
            record["rows"] = page.locator("#usersTable tr[data-username]").count()
            for suffix in ("0000", "0999", "0420"):
                username = "长中文账号验收测试" + suffix
                field.fill(username)
                assert page.locator("#usersTable tr[data-username]").count() == 1
                assert page.locator("#usersTable tr").get_attribute("data-username") == username
                field.fill("")
                assert page.locator("#usersTable tr[data-username]").count() == record["rows"]
        elif mode == "selection":
            cdp = page.context.new_cdp_session(page)
            cdp.send("Performance.enable")
            def metrics():
                return {item["name"]: item["value"] for item in cdp.send("Performance.getMetrics")["metrics"]}
            before = metrics()
            record["selections"] = time_selection(page)
            after = metrics()
            cdp.detach()
            record["cpu_ms"] = {k: round(1000 * (after[k] - before[k]), 1)
                                for k in ("ScriptDuration", "LayoutDuration", "RecalcStyleDuration") }
            record["median_ms"] = median(s["ms"] for s in record["selections"])
            record["reused"] = sum(s["reused"] for s in record["selections"])
            print("Selection median ms and reused nodes", record["median_ms"], record["reused"], flush=True)
            assert record["reused"] == 24, "selection replaced live node cards"
        elif name in ("04-channels", "25-channel-bindings"):
            key = "channels" if name == "04-channels" else "channel_bindings"
            assert "application/json" in response.headers["content-type"]
            data = response.json()
            assert isinstance(data[key], list)
            record["json_items"] = len(data[key])
            if name in INTERACTIVE:
                record["action"] = REMAINING[name]
        elif name in INTERACTIVE and name in REMAINING:
            exercise(page, response, name)
            record.update(action=REMAINING[name], after=urlsplit(page.url).path)
        elif name in INTERACTIVE:
            record["action"] = check_interaction(page, name, DOCUMENT)
            record["after"] = urlsplit(page.url).path
        elif name in DESTINATIONS:
            record["focus"] = focus_task(page, name)
        else:
            task(page, name)
        record["interaction"] = round((perf_counter() - started) * 1000)
        record["overflow"] = max(record["overflow"], page.evaluate("document.documentElement.scrollWidth - innerWidth"))
        page.wait_for_timeout(500)
        record.update(page.evaluate("""() => {
            const res = performance.getEntriesByType('resource');
            return {resources:res.length, bytes:res.reduce((s,i)=>s+i.transferSize,0),
                    scripts:res.filter(i=>i.initiatorType==='script').length,
                    requests:res.filter(i=>["fetch","xmlhttprequest"].includes(i.initiatorType))
                        .map(i=>({path:new URL(i.name).pathname,ms:Math.round(i.duration)}))};
        }"""))
        if repeat == 0:
            target = out / f"{mode}-{name}.png"
            if mode == "zoom":
                dev = page.context.new_cdp_session(page)
                image = dev.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
                target.write_bytes(base64.b64decode(image["data"]))
                record["scroll"] = page.evaluate("[scrollX,scrollY]")
                dev.detach()
            else:
                page.screenshot(path=target)
    except Exception as exc:
        record["failure"] = (str(exc) or type(exc).__name__).splitlines()[0][:166]
        try:
            page.screenshot(path=out / f"{mode}-{name}-failure.png", timeout=10000)
        except Exception as capture_error:
            record["capture_failure"] = type(capture_error).__name__
    finally:
        if events:
            events.session.detach()
        page.remove_listener("request", on_request)
        page.remove_listener("response", on_response)
        page.remove_listener("pageerror", on_error)
    counts = Counter((visit, method, url) for visit, method, url, _ in calls)
    if events:
        record["change_refresh_ms"] = []
        for url, ms in events.refreshes:
            key = navigation, "GET", url.removeprefix(base)
            if counts[key] > 1:
                counts[key] -= 1
                record["change_refresh_ms"].append(ms)
    record.update(api=len(calls), paths=[urlsplit(url).path for _, _, url, _ in calls],
                  duplicates=[(urlsplit(url).path, n) for (_, _, url), n in counts.items() if n > 1])
    print(name, mode, repeat, record.get("ready"), record.get("interaction"), record.get("api"),
          record.get("failure", ""), errors[:2], flush=True)
    return record


def measure(browser, base, password, out, samples, profile):
    login = browser.new_page()
    login.goto(base + "/login")
    login.fill("[name=username]", "林遥")
    login.fill("[name=password]", password)
    with login.expect_navigation(wait_until="domcontentloaded"):
        login.press("[name=password]", "Enter")
    global DOCUMENT
    if DESTINATIONS and not DOCUMENT:
        DOCUMENT = prepare_pages(login, base, "canvasqa")
    if "directory" in profile:
        csv = "username,password,role\n" + "".join(
            f"长中文账号验收测试{i:04d},{secrets.token_urlsafe()},user\n" for i in range(1000))
        login.goto(base + "/admin/users")
        with login.expect_response("**/admin/users/import", timeout=60000) as event:
            login.set_input_files("#importFile", {"name": "directory.csv", "mimeType": "text/csv",
                                                  "buffer": csv.encode()})
        result = event.value
        assert result.ok and result.json()["created"] == 1000, result.status
    state = login.context.storage_state()
    login.close()
    rows = []
    for mode in profile:
        for repeat in range(samples if mode in ("normal", "selection", "directory") else 1):
            names = {"selection": ["topology"], "directory": ["accounts"]}.get(mode, CASES)
            for name in names:
                context = browser if mode == "zoom" else browser.new_context(
                    storage_state=state, viewport={"width": 1440, "height": 900})
                page = context.new_page()
                page.set_default_timeout(5500)
                if name in INTERACTIVE:
                    page.set_default_navigation_timeout(40000)
                    page.set_default_timeout(18000 if mode == "slow" else 10000)
                if mode == "slow":
                    dev = context.new_cdp_session(page)
                    dev.send("Network.enable")
                    dev.send("Network.emulateNetworkConditions", dict(offline=False, latency=160,
                             downloadThroughput=200000, uploadThroughput=75000))
                rows.append(sample(page, base, name, out, mode, repeat))
                (out / "measurements.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
                if mode == "zoom":
                    page.close()
                else:
                    context.close()
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--core", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--profile", nargs="+", choices=["normal", "slow", "zoom", "selection", "directory"], default=["normal", "slow", "zoom"])
    parser.add_argument("--platform", action="store_true", help="Measure the additional 12 platform and operations pages")
    parser.add_argument("--interactions", action="store_true", help="Exercise the remaining 29 browser destinations")
    parser.add_argument("--surfaces", action="store_true", help="Compare all 50 routes including redirects and keyboard focus")
    parser.add_argument("--only", nargs="+", help="Restrict to named surfaces for a focused retest")
    parser.add_argument("--remaining", action="store_true", help="Check project workflows, JSON responses and isolated Jenkins views")
    args = parser.parse_args()
    if args.remaining and (args.surfaces or args.interactions or args.platform or args.only):
        parser.error("--remaining runs all seven routes separately")
    if args.interactions and args.surfaces:
        parser.error("choose either --interactions or --surfaces")
    if args.surfaces or args.interactions or args.remaining:
        if args.platform or {"directory", "selection"}.intersection(args.profile):
            parser.error("route profiles accept only normal, slow or zoom")
        pages, destinations = performance_routes("canvasqa")
        if args.remaining:
            pages = {k: pages[k] for k in REMAINING}
            for key, selector in (("46-edit", "#editTaskName"), ("47-instance-log", ".jm-log-body")):
                pages[key] = (pages[key][0] + "?instance_id=perf-local", selector)
            INTERACTIVE.update(pages)
        if args.interactions:
            missing = INTERACTIONS.keys() - pages.keys()
            if missing:
                parser.error(f"unknown interaction routes: {sorted(missing)}")
            pages = {k: pages[k] for k in INTERACTIONS}
            INTERACTIVE.update(pages)
        if args.only and not set(args.only).issubset(pages):
            parser.error("unknown route name")
        CASES.clear()
        CASES.update({k: v for k, v in pages.items() if not args.only or k in args.only})
        DESTINATIONS.update(destinations)
    elif args.only:
        parser.error("--only requires --surfaces or --interactions")
    if args.platform:
        CASES.clear()
        CASES.update(PAGES)
        if {"directory", "selection"}.intersection(args.profile):
            parser.error("directory and selection require the original page set")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    core = args.core.resolve()
    os.chdir(core)
    sys.path[:1] = [str(core / "scripts"), str(core)]
    from workstation_browser_gate import isolated_site
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with TemporaryDirectory(ignore_cleanup_errors=True) as work, ExitStack() as stack, sync_playwright() as pw:
        root = Path(work)
        password = secrets.token_urlsafe()
        app, db = isolated_site(root, password)
        import config
        assert Path(config.__file__).resolve().is_relative_to(core)
        config.Config.DOCS_ATTACHMENTS_DIR = str(root / "attachments")
        config.Config.WORKSPACE_BASE_DIR = str(root / "workspaces")
        nodes = seed()
        if args.remaining:
            isolated_instance(root, stack)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            info = dict(version=browser.version, tracked_changes=subprocess.check_output(
                ["git", "diff", "--name-only", "HEAD", "--", "."], text=True).splitlines(),
                untracked=subprocess.check_output(
                ["git", "ls-files", "--others", "--exclude-standard", "--", "."], text=True).splitlines(),
                commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True).strip(), projects=2, nodes=nodes)
            print(info, flush=True)
            (out / "environment.json").write_text(json.dumps(info, indent=2), encoding="utf8")
            base = f"http://127.0.0.1:{server.server_port}"
            regular = [p for p in args.profile if p != "zoom"]
            rows = measure(browser, base, password, out, args.samples, regular) if regular else []
            browser.close()
            if "zoom" in args.profile:
                # Set actual Chrome page zoom in a throwaway profile, never the operator's.
                profile = root / "chrome"
                (profile / "Default").mkdir(parents=True)
                zoom = {"partition": {"default_zoom_level": {"x": math.log(2, 1.2)}}}
                (profile / "Default/Preferences").write_text(json.dumps(zoom), encoding="utf8")
                context = pw.chromium.launch_persistent_context(profile, channel="chrome", no_viewport=True,
                                                               args=["--window-size=1440,900"])
                rows += measure(context, base, password, out, 1, ["zoom"])
                context.close()
                (out / "measurements.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            db.reset_db_connection(close_all=True)
    summary = {}
    for name in CASES:
        group = [r for r in rows if r["name"] == name and r["mode"] == "normal" and "failure" not in r]
        if group:
            summary[name] = {k: median(r[k] for r in group)
                             for k in ("dom", "ready", "interaction", "resources", "api", "bytes")}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    return int(any(r.get("failure") or r.get("overflow") or r["errors"] or r["duplicates"] for r in rows))


if __name__ == "__main__":
    sys.exit(main())
