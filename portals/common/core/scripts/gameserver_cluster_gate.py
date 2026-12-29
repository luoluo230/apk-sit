"""Probe the local MA GameServer gateway, Ops endpoints and business relays."""

import argparse
import json
import os
from pathlib import Path
import socket
import sys

import requests


def resolve_config():
    if os.getenv("GAME_SERVER_REPO"):
        return Path(os.environ["GAME_SERVER_REPO"]) / "config/cluster.json"
    root = Path(os.getenv("MACLIENT_ROOT") or os.getenv("UNITY_PROJECT_PATH") or "E:/maclient")
    for name in ("Server", "game-server"):
        path = root / name / "config/cluster.json"
        if path.is_file():
            return path
    return None


def endpoints(config):
    if config is None:
        return {"gateway": (15050, "ws"), "ops": (5504, ""), "auth": (15501, ""), "game": (15502, "")}
    rows = json.loads(config.read_text(encoding="utf-8-sig"))["Servers"]
    result = {}
    for row in rows:
        kind = str(row["Type"]).lower()
        if kind not in {"gateway", "ops", "auth", "game"}:
            continue
        if kind in result:
            raise ValueError(f"Multiple {kind} nodes. Provide a single local test topology.")
        meta = row.get("Metadata") or {}
        port = meta.get("ClusterRelayPort", row["Port"]) if kind in {"auth", "game"} else row["Port"]
        name = meta.get("WebSocketPath", "ws") if kind == "gateway" else row["ServerId"]
        result[kind] = int(port), str(name)
    return result


def _relay(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def _get(port, route):
    with requests.Session() as session:
        session.trust_env = False
        try:
            response = session.get(f"http://127.0.0.1:{port}/ops/{route}", timeout=3, allow_redirects=False)
            body = response.json()
            if response.status_code == 200 and body.get("success") is True:
                return body.get("data") or {}
        except (requests.RequestException, ValueError):
            pass
        return {}


def probe(nodes):
    from websocket import WebSocketException, create_connection

    port, path = nodes["gateway"]
    try:
        ws = create_connection(f"ws://127.0.0.1:{port}/{path.strip('/')}/", timeout=2,
                               http_no_proxy=["127.0.0.1"])
        ws.close(timeout=1)
        gateway = True
    except (OSError, WebSocketException):
        gateway = False
    ops_port, expected = nodes.get("ops", (0, ""))
    health = _get(ops_port, "health") if ops_port else {}
    ready = _get(ops_port, "ready") if ops_port else {}
    name = health.get("ServerId") or health.get("serverId")
    checks = {"gateway_ws": gateway,
              "ops_http": (health.get("Status") or health.get("status")) == "OK" and (not expected or name == expected),
              "ops_ready": ready.get("ready") is True}
    for kind in ("auth", "game"):
        checks[kind + "_relay"] = kind in nodes and _relay(nodes[kind][0])
    return checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cluster", type=Path, default=resolve_config())
    args = parser.parse_args()
    strict = os.environ.get("GAMESERVER_CLUSTER_GATE_STRICT") == "1"
    checks = probe(endpoints(args.cluster))
    ok = all(checks.values()) if strict else checks["gateway_ws"]
    print(json.dumps({"ok": ok, "checks": checks, "strict": strict}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
