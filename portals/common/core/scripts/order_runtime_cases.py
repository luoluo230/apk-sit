"""Isolated developer console publication against a local WebSocket handshake endpoint."""
import base64
import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Gateway(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        key = self.headers.get("Sec-WebSocket-Key")
        if not key or self.path != "/ws/" or self.headers.get("Upgrade", "").lower() != "websocket":
            return self.send_error(400)
        digest = hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", base64.b64encode(digest).decode())
        self.end_headers()
        self.close_connection = True


def check_runtime_publish(page, base, sid, visit, operate):
    from models.data import project_versions_db, save_project_versions
    from repositories import release_orders
    from services.ops import topology_service as topology
    from services.ops.storage import _upsert_runtime_run, _now_iso
    from services.release.storage import find_scope, load_bundles
    from services.release.topology_binding_service import list_topology_bindings

    scope = find_scope(sid)
    target = dict(project_id="orderqa", env_key="testing", topology_id="orderqa-local")
    registry, contents = topology._load_topology_registry(), topology._load_topology_contents()
    bindings = list_topology_bindings("orderqa")
    endpoint = base + "/api/ops-platform/runtime/"

    def read(action, params):
        res = page.request.get(endpoint + action, params=params)
        assert res.ok, (action, res.status, res.text()[:160])
        return res.json()

    def create_order(oid, code):
        version = dict(scope, id="orderqa::" + oid, version_name="1.0." + code, version_code=code)
        project_versions_db["orderqa"] = [version] + list(project_versions_db.get("orderqa") or [])
        save_project_versions()
        release_orders.insert(order_id=oid, project_id="orderqa", env_key="testing", channel_id="1001",
                              platform="android", version=version, scope=scope, binding={}, status="approved",
                              reason="隔离发布验证", record_payload={"target_topology_id": target["topology_id"]},
                              actor="qa", now=_now_iso())
        visit(oid)

    with ThreadingHTTPServer(("127.0.0.1", 0), Gateway) as server:
        port = server.server_port
        node = dict(id="gateway-orderqa", role="gateway", ui={"remote": {"host": "127.0.0.1", "port": port}})
        topology._save_topology_registry(registry + [dict(target, name="本机发布验证")])
        topology._save_topology_contents({**contents, target["topology_id"]: dict(nodes=[node], edges=[])})
        run = dict(target, op="start", managed=True, status="running", items=[], logs=[],
                   run_id="orderqa-start", created_at=_now_iso(), updated_at=_now_iso())
        params = dict(target, run_id=run["run_id"])
        _upsert_runtime_run(run)
        assert read("flow-status", params)["status"] == "running"
        assert not read("active", target)["active"]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run.update(items=[dict(node_id=node["id"], status="SUCCESS")], status="success",
                       logs=[dict(message="本机网关监听已开启")], updated_at=_now_iso())
            _upsert_runtime_run(run)
            create_order("online", "104")
            page.reload()
            for _ in range(2):
                result = read("flow-status", params)
                assert result["items"] == run["items"] and result["logs"] == run["logs"]
                assert result["success"] == 1 and result["running"] == 0 and result["failed"] == 0
                assert result["created_at"] == run["created_at"] and result["duration_human"]
                assert result["debug"]["run_updated_at"] == run["updated_at"]
            active = read("active", target)
            assert active["live_verified"] and active["active"], active
            for action in ("active", "flow-status"):
                missing = page.request.get(endpoint + action, params=dict(params, topology_id="missing"))
                assert missing.status == 409 and missing.json()["error"] == "topology_mismatch"
            published = operate("publish")
            assert published["status"] == "published"
            bid = published["bundle_id"]
            bundle = next(item for item in load_bundles() if item["bundle_id"] == bid)
            assert bundle["server"]["runtime_run_id"] == run["run_id"]
            assert bundle["server"]["network_profile_snapshot"]["gateway_ws"] == f"ws://127.0.0.1:{port}/ws/"
            assert find_scope(sid)["active_bundle_id"] == bid
        finally:
            server.shutdown()
            thread.join()
    assert not read("active", target)["active"]
    create_order("offline", "105")
    assert "在线检查" in operate("publish", reject=True)["error"]
    assert find_scope(sid)["active_bundle_id"] == bid
    assert list_topology_bindings("orderqa") == bindings
    topology._save_topology_contents(contents)
    topology._save_topology_registry(registry)
    print("Local WebSocket verified, published, then rejected offline without changing target", flush=True)
