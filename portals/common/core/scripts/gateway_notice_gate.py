"""Chrome -> local GM -> Ops -> actual logged-in gateway client. Disposable accounts only."""
from contextlib import closing
import json
from multiprocessing import get_context
import os
import secrets
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Thread

import websocket
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from gm_browser_gate import OTHER, TARGET, site


def send(ws, op, name, payload, token=None):
    data = json.dumps(dict(MessageID=op, SequenceId=ws.seq, Token=token,
                           DataType=name + ", HotUpdate", Data=json.dumps(payload))).encode()
    ws.seq += 1
    ws.send_binary(struct.pack(">I", len(data)) + data)


def receive(ws, expected):
    packet = ws.recv()
    assert isinstance(packet, bytes) and struct.unpack(">I", packet[:4])[0] == len(packet) - 4
    msg = json.loads(packet[4:])
    assert msg["MessageID"] == expected, (msg["MessageID"], msg.get("ErrorCode"))
    data = msg["Data"]
    return json.loads(data) if isinstance(data, str) else data


def heartbeat(ws, token):
    send(ws, 10007, "Heartbeat_c2s", {"IncludeProfile": False}, token)
    result = receive(ws, 10008)
    assert result["Success"], result.get("Message")


def exercise(page, base, password, keys, addr, gateway_id, out, cluster):
    from services.baas.gm_service import list_gm_audit
    from services.baas.maintenance_service import get_maintenance

    def write_guest():
        resp = page.request.post(base + "/api/baas/v1/" + OTHER + "/auth/guest",
                                 headers={"X-Baas-Api-Key": keys[OTHER]}, data={"display_name": "隔离访客"})
        assert resp.ok, resp.status
        return resp.json()["data"]["player_id"]

    page.goto(base + "/login")
    page.fill('[name=username]', "林遥")
    page.fill('[name=password]', password)
    with page.expect_navigation(wait_until="load"):
        page.press("[name=password]", "Enter")
    assert page.goto(base + "/admin/projects/cloudcape/baas-gm/" + OTHER + "?env_key=development").ok
    page.locator("#gmMaintSaveBtn:enabled").wait_for()
    before = get_maintenance(OTHER)
    first = write_guest()
    page.click('.gm-related [data-gm-view="broadcast"]')
    api = "/api/projects/cloudcape/baas/services/" + OTHER + "/gm/gameserver/maintenance?env_key=development"
    headers = {"X-CSRFToken": page.locator('meta[name="csrf-token"]').get_attribute("content")}

    def post(msg, path=api):
        return page.request.post(base + path, headers=headers, data={"message": msg})

    assert post("跨服务", api.replace(OTHER, TARGET).replace("development", "production")).status == 409
    assert post("  ").status == 400 and post("字" * 501).status == 400
    os.environ["GAME_OPS_GATEWAY_ID"] = "missing-gateway"
    try:
        assert post("错误目标").status == 502
    finally:
        os.environ["GAME_OPS_GATEWAY_ID"] = gateway_id

    with closing(websocket.create_connection(addr, timeout=6)) as client, \
            closing(websocket.create_connection(addr, timeout=2)) as idle:
        client.seq = 1
        send(client, 10001, "Login_c2s", {"Username": "notice" + secrets.token_hex(5),
                                           "Password": secrets.token_urlsafe(16)})
        login = receive(client, 10002)
        assert login["Success"], login.get("Message")
        token = login["Token"]["Token"]
        heartbeat(client, token)
        print("Live login and initial heartbeat PASS", flush=True)
        message = "服务例行维护 · " + secrets.token_hex(3)
        page.fill("#gmGsMessage", message)
        button = page.locator("#gmGsMaintBtn")
        button.click()
        page.keyboard.press("Escape")
        assert not any(r["action"] == "baas_gm_maintenance_broadcast" for r in list_gm_audit(OTHER))
        button.evaluate("b => {b.click();b.click()}")
        dialog = page.locator("dialog.p7-confirm")
        assert dialog.count() == 1 and message in dialog.inner_text() and OTHER in dialog.inner_text()
        page.screenshot(path=out / "broadcast-confirm.png")
        with page.expect_response(lambda r: r.url == base + api) as reply:
            dialog.get_by_text("发送广播", exact=True).click()
        response = reply.value
        assert response.ok, (response.status, response.text()[:180])
        data = response.json()["data"]
        assert data == {"success": True, "target": gateway_id, "sent": 1}, data
        chat = receive(client, 10163)["Chat"]
        assert chat["Content"] == message and chat["Channel"] == 4 and chat["Extra"] == "maintenance"
        assert chat["FromPlayerId"] == 0
        heartbeat(client, token)
        idle.settimeout(.4)
        try:
            idle.recv()
        except websocket.WebSocketTimeoutException:
            pass
        else:
            raise AssertionError("Unauthenticated connection received a frame or disconnected")
        assert first != write_guest() and get_maintenance(OTHER) == before
        audit = list_gm_audit(OTHER)
        assert [r["action"] for r in audit].count("baas_gm_maintenance_broadcast_failed") == 1
        sent = [r for r in audit if r["action"] == "baas_gm_maintenance_broadcast"]
        assert len(sent) == 1 and message in sent[0]["details"] and sent[0]["user"] == "林遥"
        assert not list_gm_audit(TARGET)
        page.screenshot(path=out / "broadcast-sent.png")
        print("10163 received once, idle excluded, heartbeat and new guest writes before/after, audit PASS", flush=True)
        idle.close()
        maintenance = api.replace("/gameserver", "")
        for paused in (True, False):
            state = page.request.get(base + maintenance).json()["data"]
            response = page.request.post(base + maintenance, headers=headers, data=dict(revision=state["revision"],
                enabled=paused, reason="隔离联调", confirmed=True, env_key="development"))
            assert response.ok, (response.status, response.text()[:120])
            heartbeat(client, token)
            if paused:
                denied = page.request.post(base + "/api/baas/v1/" + OTHER + "/auth/guest",
                                           headers={"X-Baas-Api-Key": keys[OTHER]}, data={"display_name": "隔离"})
                assert denied.json()["error_code"] == "BAAS_MAINTENANCE"
                snapshot = get_maintenance(OTHER)
                assert post("暂停期间广播").ok
                assert receive(client, 10163)["Chat"]["Content"] == "暂停期间广播"
                assert get_maintenance(OTHER) == snapshot
                heartbeat(client, token)
            else:
                assert write_guest()
        print("Paused writes, broadcast during pause, heartbeat, restored writes PASS", flush=True)
        stop_and_restore(page, client, token, api, base, cluster, gateway_id, out)
        assert write_guest()


def stop_and_restore(page, client, token, api, base, cluster, gateway_id, out):
    from gameserver_cluster_gate import probe
    from services.baas.gameserver_bridge_service import execute_action

    page.click('.gm-tabs [data-gm-view="gameserver"]')
    page.fill("#gmGsMessage", "单机网关停服联调")
    page.click("#gmGsStopBtn")
    page.keyboard.press("Escape")
    heartbeat(client, token)
    page.click("#gmGsStopBtn")
    page.screenshot(path=out / "gateway-stop.png")
    def receive_kick():
        frame = receive(client, 10009)
        assert frame["ReasonCode"] == "Maintenance" and frame["Message"] == "单机网关停服联调"
        assert not client.recv()

    with ThreadPoolExecutor(max_workers=1) as pool:
        checked = pool.submit(receive_kick)
        with page.expect_response(lambda r: r.url == base + api.replace("/maintenance", "/stop"), timeout=16000) as reply:
            page.locator("dialog.p7-confirm button[data-tone=danger]").click()
        checked.result()
        assert reply.value.ok, (reply.value.status, reply.value.text()[:140])
    page.locator("#gmGsHealth").get_by_text("未运行", exact=True).wait_for()
    assert page.locator("#gmGsStopBtn").is_disabled()
    assert page.locator("#gmGsKickBtn").is_disabled()
    assert page.locator("#gmGsHealth b").evaluate("el => getComputedStyle(el).color") == "rgb(201, 50, 63)"
    page.screenshot(path=out / "gateway-offline.png")
    checks = probe(cluster)
    assert not checks.pop("gateway_ws") and checks["ops_http"] and checks["auth_relay"] and checks["game_relay"], checks
    result = execute_action("start", target=gateway_id)
    assert result["success"], result
    for _ in range(20):
        if all(probe(cluster).values()):
            page.click("#gmGsHealthBtn")
            page.locator("#gmGsHealth").get_by_text("在线", exact=True).wait_for()
            assert page.locator("#gmGsStopBtn").is_enabled()
            assert page.locator("#gmGsHealth b").evaluate("el => getComputedStyle(el).color") == "rgb(8, 113, 87)"
            print("10009 custom disconnect, only gateway stopped, restart and readiness PASS", flush=True)
            return
        time.sleep(.25)
    raise AssertionError(probe(cluster))


def run_portal(standalone, cluster, key, gateway_id, out):
    from pathlib import Path
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    os.environ.update(GAME_OPS_SERVICE_ID=OTHER, GAME_OPS_GATEWAY_ID=gateway_id,
                      GAME_OPS_PORT=str(cluster["ops"][0]), GAME_OPS_HOST="127.0.0.1", GAME_OPS_WRITE_KEY=key,
                      NO_PROXY="127.0.0.1")
    port, path = cluster["gateway"]
    addr = f"ws://127.0.0.1:{port}/{path.strip('/')}/"
    password = secrets.token_urlsafe()
    out.mkdir(parents=True)
    with TemporaryDirectory(ignore_cleanup_errors=True) as root, sync_playwright() as pw:
        app, db, keys = site(Path(root), password, standalone)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(7000)
            exercise(page, f"http://127.0.0.1:{server.server_port}", password, keys, addr, gateway_id, out, cluster)
            browser.close()
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            db.reset_db_connection(close_all=True)


def run_notice_checks(cluster, key, gateway_id, out):
    for standalone in (False, True):
        path = out / ("standalone" if standalone else "integrated")
        worker = get_context("spawn").Process(target=run_portal, args=(standalone, cluster, key, gateway_id, path))
        worker.start()
        worker.join(55)
        if worker.is_alive():
            worker.terminate()
            worker.join()
            raise TimeoutError("Broadcast check timeout")
        assert worker.exitcode == 0, (path.name, worker.exitcode)
