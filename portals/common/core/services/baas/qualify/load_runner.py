# -*- coding: utf-8 -*-
"""Business-path load qualify (not /health-only)."""

from __future__ import annotations

import json
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from services.baas.scale_profiles import LOAD_PATH_WEIGHTS, get_load_targets, require_tier


def _pick_path() -> str:
    r = random.random()
    acc = 0.0
    for name, weight in LOAD_PATH_WEIGHTS:
        acc += float(weight)
        if r <= acc:
            return name
    return LOAD_PATH_WEIGHTS[-1][0]


def _percentile(sorted_vals: List[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = int(round((len(sorted_vals) - 1) * p))
    return float(sorted_vals[max(0, min(len(sorted_vals) - 1, k))])


def _http_json(method: str, url: str, headers: Dict[str, str], body: Any = None) -> Tuple[int, float, bool]:
    data = None
    hdrs = dict(headers)
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            ok = 200 <= int(resp.status) < 400
            resp.read()
            return int(resp.status), (time.perf_counter() - t0) * 1000.0, ok
    except urllib.error.HTTPError as exc:
        try:
            exc.read()
        except Exception:
            pass
        # 401 on mail without player is still a valid route response for mix
        code = int(exc.code)
        ok = code in (401, 403) and "/mail" in url
        return code, (time.perf_counter() - t0) * 1000.0, ok
    except Exception:
        return 0, (time.perf_counter() - t0) * 1000.0, False


def _flask_json(client: Any, method: str, path: str, headers: Dict[str, str], body: Any = None) -> Tuple[int, float, bool]:
    t0 = time.perf_counter()
    kw: Dict[str, Any] = {"headers": dict(headers)}
    if body is not None:
        kw["data"] = json.dumps(body)
        kw["headers"].setdefault("Content-Type", "application/json")
    resp = client.open(path, method=method, **kw)
    code = int(resp.status_code)
    ok = 200 <= code < 400 or (code in (401, 403) and path.startswith("/api/baas/") and "/mail" in path)
    return code, (time.perf_counter() - t0) * 1000.0, ok


def run_load(
    *,
    base_url: str,
    service_id: str,
    api_key: str,
    tier: str,
    game_id: str = "",
    game_key: str = "",
    env_key: str = "development",
    smoke: bool = False,
    fixture: bool = False,
    duration_override: Optional[int] = None,
    flask_client: Any = None,
) -> Dict[str, Any]:
    require_tier(tier)
    targets = get_load_targets(tier, smoke=smoke, fixture=fixture)
    if duration_override is not None:
        try:
            targets["duration_sec"] = max(1, int(duration_override))
        except (TypeError, ValueError):
            pass

    base = str(base_url or "").rstrip("/")
    sid = str(service_id or "").strip()
    key = str(api_key or "").strip()
    headers = {"X-Baas-Api-Key": key, "X-Baas-Service-Id": sid}
    api_base = f"/api/baas/v1/{sid}"
    boot_qs = urllib.parse.urlencode(
        {"game_id": game_id, "game_key": game_key, "env": env_key, "service_id": sid}
    )

    # Probe reachability
    probe_path = "/health"
    if flask_client is not None:
        st, _, ok = _flask_json(flask_client, "GET", probe_path, {})
    else:
        st, _, ok = _http_json("GET", f"{base}{probe_path}", {})
    if not ok and st == 0:
        return {
            "ok": False,
            "status": "blocked",
            "tier": tier,
            "targets": targets,
            "error": "目标不可达",
            "hint_zh": "无法连接 Base URL /health，请确认服务已启动。",
        }

    duration = int(targets.get("duration_sec") or 10)
    vu = max(1, int(targets.get("virtual_users") or 4))
    stop_at = time.time() + duration
    lock = threading.Lock()
    latencies: List[float] = []
    by_path: Dict[str, Dict[str, int]] = {}
    ok_n = 0
    fail_n = 0

    def one_call(path_name: str) -> None:
        nonlocal ok_n, fail_n
        if path_name == "bootstrap":
            path = f"/api/public/baas-bootstrap?{boot_qs}"
            method, body = "GET", None
            hdr = {}
        elif path_name == "time":
            path, method, body, hdr = f"{api_base}/time", "GET", None, headers
        elif path_name == "remote_config":
            path, method, body, hdr = f"{api_base}/remote-config?since_version=0", "GET", None, headers
        elif path_name == "mail":
            path, method, body, hdr = f"{api_base}/mail/inbox", "GET", None, headers
        elif path_name == "telemetry":
            path, method, body, hdr = (
                f"{api_base}/telemetry/events",
                "POST",
                {"events": [{"name": "load_ping"}]},
                headers,
            )
        else:  # guest — sparse
            path, method, body, hdr = f"{api_base}/auth/guest", "POST", {"display_name": "load"}, headers

        if flask_client is not None:
            code, lat, success = _flask_json(flask_client, method, path, hdr, body)
        else:
            code, lat, success = _http_json(method, f"{base}{path}", hdr, body)
        with lock:
            latencies.append(lat)
            bucket = by_path.setdefault(path_name, {"ok": 0, "fail": 0})
            if success:
                ok_n += 1
                bucket["ok"] += 1
            else:
                fail_n += 1
                bucket["fail"] += 1
            _ = code

    def worker() -> None:
        while time.time() < stop_at:
            one_call(_pick_path())

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(vu)]
    t0 = time.perf_counter()
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    elapsed = max(0.001, time.perf_counter() - t0)
    total = ok_n + fail_n
    ratio = (ok_n / float(total)) if total else 0.0
    rps = ok_n / elapsed
    sorted_lat = sorted(latencies)
    p50 = _percentile(sorted_lat, 0.50)
    p95 = _percentile(sorted_lat, 0.95)
    p99 = _percentile(sorted_lat, 0.99)

    min_rps = float(targets.get("min_success_rps") or 0)
    min_ratio = float(targets.get("success_ratio_min") or 0.95)
    p99_max = float(targets.get("p99_ms_max") or 5000)
    paths_hit = sorted(by_path.keys())
    business_ok = len(paths_hit) >= 3 and "time" in by_path  # not health-only

    passed = (
        total > 0
        and ratio >= min_ratio
        and rps >= min_rps
        and p99 <= p99_max
        and business_ok
    )
    return {
        "ok": passed,
        "status": "pass" if passed else "fail",
        "tier": tier,
        "targets": targets,
        "requests": total,
        "ok_count": ok_n,
        "fail_count": fail_n,
        "elapsed_sec": round(elapsed, 3),
        "success_rps": round(rps, 2),
        "success_ratio": round(ratio, 4),
        "latency_ms": {"p50": round(p50, 2), "p95": round(p95, 2), "p99": round(p99, 2)},
        "by_path": by_path,
        "paths_hit": paths_hit,
        "hint_zh": (
            "压测达标"
            if passed
            else "压测未达标：检查副本数、PG 池、Redis，或确认未用 /health 冒充业务路径。"
        ),
    }
