# -*- coding: utf-8 -*-
"""One-click Public API contract qualify against a target base URL or Flask client."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple


def _now_ms() -> float:
    return time.perf_counter() * 1000.0


def _parse_json(raw: str) -> Dict[str, Any]:
    try:
        data = json.loads(raw or "{}")
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


class _HttpClient:
    def request(
        self, method: str, url: str, *, headers: Optional[Dict[str, str]] = None, body: Any = None
    ) -> Tuple[int, Dict[str, Any], float]:
        raise NotImplementedError


class UrlLibClient(_HttpClient):
    def request(
        self, method: str, url: str, *, headers: Optional[Dict[str, str]] = None, body: Any = None
    ) -> Tuple[int, Dict[str, Any], float]:
        data = None
        hdrs = dict(headers or {})
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            data = raw
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method.upper())
        t0 = _now_ms()
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                text = resp.read().decode("utf-8", errors="replace")
                return int(resp.status), _parse_json(text), _now_ms() - t0
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8", errors="replace")
            return int(exc.code), _parse_json(text), _now_ms() - t0
        except Exception as exc:
            return 0, {"ok": False, "error": str(exc)[:200]}, _now_ms() - t0


class FlaskClientAdapter(_HttpClient):
    def __init__(self, client: Any):
        self._client = client

    def request(
        self, method: str, url: str, *, headers: Optional[Dict[str, str]] = None, body: Any = None
    ) -> Tuple[int, Dict[str, Any], float]:
        # url may be absolute; strip to path+query for test_client
        parsed = urllib.parse.urlparse(url)
        path = parsed.path
        if parsed.query:
            path = f"{path}?{parsed.query}"
        t0 = _now_ms()
        kw: Dict[str, Any] = {"headers": dict(headers or {})}
        if body is not None:
            kw["data"] = json.dumps(body)
            kw["headers"].setdefault("Content-Type", "application/json")
        resp = self._client.open(path, method=method.upper(), **kw)
        payload = resp.get_json(silent=True) or _parse_json(resp.get_data(as_text=True))
        return int(resp.status_code), payload if isinstance(payload, dict) else {}, _now_ms() - t0


def _step(
    name: str,
    ok: bool,
    *,
    http_status: int = 0,
    latency_ms: float = 0,
    error_code: str = "",
    detail: str = "",
) -> Dict[str, Any]:
    return {
        "name": name,
        "pass": bool(ok),
        "http_status": int(http_status or 0),
        "latency_ms": round(float(latency_ms or 0), 2),
        "error_code": str(error_code or ""),
        "detail": str(detail or "")[:300],
    }


def run_contract(
    *,
    base_url: str,
    service_id: str,
    api_key: str,
    game_id: str = "",
    game_key: str = "",
    env_key: str = "development",
    http: Optional[_HttpClient] = None,
    expect_maintenance: bool = False,
) -> Dict[str, Any]:
    client = http or UrlLibClient()
    base = str(base_url or "").rstrip("/")
    sid = str(service_id or "").strip()
    key = str(api_key or "").strip()
    steps: List[Dict[str, Any]] = []
    svc_headers = {"X-Baas-Api-Key": key, "X-Baas-Service-Id": sid}

    # 1 health (+ optional ready)
    status, body, lat = client.request("GET", f"{base}/health")
    steps.append(
        _step("health", status == 200, http_status=status, latency_ms=lat, detail=str(body)[:120])
    )
    status, body, lat = client.request("GET", f"{base}/health/ready")
    # Some stacks only expose /health; treat 404 as skip-pass with note.
    ready_ok = status == 200 or status == 404
    steps.append(
        _step(
            "health_ready",
            ready_ok,
            http_status=status,
            latency_ms=lat,
            detail="ready optional" if status == 404 else str(body)[:120],
        )
    )

    # 2 bootstrap
    qs = urllib.parse.urlencode(
        {
            "game_id": game_id,
            "game_key": game_key,
            "env": env_key,
            "service_id": sid,
        }
    )
    boot_url = f"{base}/api/public/baas-bootstrap?{qs}"
    status, body, lat = client.request("GET", boot_url)
    boot_ok = status == 200 and body.get("ok") is True and "server_time_unix_ms" in body
    steps.append(
        _step(
            "bootstrap",
            boot_ok,
            http_status=status,
            latency_ms=lat,
            error_code=str(body.get("error_code") or ""),
            detail="missing server_time_unix_ms" if status == 200 and "server_time_unix_ms" not in body else "",
        )
    )

    api_base = f"{base}/api/baas/v1/{sid}"

    # 3 time
    status, body, lat = client.request("GET", f"{api_base}/time", headers=svc_headers)
    data = body.get("data") if isinstance(body.get("data"), dict) else body
    time_ok = status == 200 and isinstance(data, dict) and "server_time_unix_ms" in data
    steps.append(_step("time", time_ok, http_status=status, latency_ms=lat, error_code=str(body.get("error_code") or "")))

    # 4 guest
    status, body, lat = client.request(
        "POST",
        f"{api_base}/auth/guest",
        headers=svc_headers,
        body={"display_name": "qualify"},
    )
    if expect_maintenance:
        guest_ok = str(body.get("error_code") or "") == "BAAS_MAINTENANCE" or status in (403, 503)
    else:
        guest_ok = status == 200 and body.get("ok") is not False
    steps.append(
        _step(
            "auth_guest",
            guest_ok,
            http_status=status,
            latency_ms=lat,
            error_code=str(body.get("error_code") or ""),
        )
    )

    # 5 announce + mail (best-effort if feature on)
    status, body, lat = client.request("GET", f"{api_base}/announcements/active", headers=svc_headers)
    ann_ok = status in (200, 403, 404)
    steps.append(_step("announcements", ann_ok and status != 0, http_status=status, latency_ms=lat, error_code=str(body.get("error_code") or "")))

    status, body, lat = client.request("GET", f"{api_base}/mail/inbox", headers=svc_headers)
    # mail needs player auth → 401 is acceptable for service-only probe
    mail_ok = status in (200, 401, 403)
    steps.append(_step("mail", mail_ok and status != 0, http_status=status, latency_ms=lat, error_code=str(body.get("error_code") or "")))

    # 6 remote-config
    status, body, lat = client.request(
        "GET", f"{api_base}/remote-config?since_version=0", headers=svc_headers
    )
    rc_ok = status == 200 and body.get("ok") is not False
    steps.append(_step("remote_config", rc_ok, http_status=status, latency_ms=lat, error_code=str(body.get("error_code") or "")))

    # 7 telemetry
    status, body, lat = client.request(
        "POST",
        f"{api_base}/telemetry/events",
        headers=svc_headers,
        body={"events": [{"name": "qualify_ping", "props": {}}]},
    )
    tel_ok = status == 200 and body.get("ok") is not False
    steps.append(_step("telemetry", tel_ok, http_status=status, latency_ms=lat, error_code=str(body.get("error_code") or "")))

    failed = [s for s in steps if not s.get("pass")]
    ok = len(failed) == 0
    report = {
        "ok": ok,
        "base_url": base,
        "service_id": sid,
        "steps": steps,
        "failed_steps": [s["name"] for s in failed],
        "hint_zh": (
            "全部契约步骤通过"
            if ok
            else f"失败步骤: {', '.join(s['name'] for s in failed)}。请检查 API Key、服务是否启动、维护开关与路由注册。"
        ),
    }
    return report
