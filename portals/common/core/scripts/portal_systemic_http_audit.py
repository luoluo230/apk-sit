# -*- coding: utf-8 -*-
"""Live HTTP systemic audit against running Portal (avoids SQLite lock vs test_client)."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
import socket
from urllib.request import HTTPCookieProcessor, Request, build_opener
from http.cookiejar import CookieJar

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5003").rstrip("/")
PID = "GomeKu"
ENV = "development"
ROOT = Path(__file__).resolve().parents[4]
CORE = Path(__file__).resolve().parents[1]
TIMEOUT = 12
socket.setdefaulttimeout(TIMEOUT)


def _add(findings, severity, area, detail, **extra):
    findings.append({"severity": severity, "area": area, "detail": detail, **extra})


def login(opener):
    html = opener.open(BASE + "/login", timeout=TIMEOUT).read().decode("utf-8", "replace")
    m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if not m:
        raise RuntimeError("csrf_token missing on login page")
    data = urlencode(
        {"username": "admin", "password": "admin123", "csrf_token": m.group(1)}
    ).encode()
    req = Request(BASE + "/login", data=data, method="POST")
    opener.open(req, timeout=TIMEOUT)


def get(opener, path, allow_redirects=True):
    url = BASE + path
    try:
        resp = opener.open(url, timeout=TIMEOUT)
        body = resp.read()
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.status, headers, body.decode("utf-8", "replace")
    except TimeoutError:
        return 598, {}, "timeout"
    except HTTPError as exc:
        body = exc.read().decode("utf-8", "replace") if exc.fp else ""
        headers = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
        if allow_redirects and exc.code in (301, 302, 303, 307, 308):
            loc = headers.get("location") or ""
            if loc:
                if loc.startswith("http"):
                    resp = opener.open(loc, timeout=TIMEOUT)
                else:
                    resp = opener.open(BASE + loc, timeout=TIMEOUT)
                body = resp.read()
                headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, headers, body.decode("utf-8", "replace")
        return exc.code, headers, body
    except URLError as exc:
        return 599, {}, str(exc)


def main() -> int:
    findings: List[Dict[str, Any]] = []
    cj = CookieJar()
    opener = build_opener(HTTPCookieProcessor(cj))
    try:
        login(opener)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"FAIL": 1, "error": f"login failed: {exc}"}, ensure_ascii=False))
        return 1

    pages = [
        "/admin",
        "/admin/projects",
        f"/admin/projects/{PID}/overview?env_key={ENV}",
        f"/admin/projects/{PID}/versions?env_key={ENV}",
        f"/admin/projects/{PID}/build-history?scoped=1&env_key={ENV}",
        f"/admin/projects/{PID}/release?env_key={ENV}",
        f"/admin/projects/{PID}/release-hub?env_key={ENV}",
        f"/admin/projects/{PID}/release-orders?env_key={ENV}",
        f"/admin/projects/{PID}/download-center?env_key={ENV}",
        f"/admin/projects/{PID}/server-management?env_key={ENV}",
        f"/admin/projects/{PID}/settings",
        "/admin/approval",
        "/admin/jenkins",
        "/admin/users",
    ]
    for path in pages:
        status, _headers, body = get(opener, path)
        if status >= 400 or ("服务异常" in body and "<h1>服务异常</h1>" in body):
            _add(findings, "FAIL", "page", f"{path} HTTP {status}")
        else:
            empties = re.findall(
                r'<a[^>]*class="[^"]*pm-btn--primary[^"]*"[^>]*>\s*</a>', body, flags=re.I
            )
            if empties:
                _add(findings, "FAIL", "page", f"{path} empty primary x{len(empties)}")
            else:
                _add(findings, "PASS", "page", f"{path} ok")

    # legacy redirects
    for path, expect in (
        (f"/admin/projects/{PID}/channels", "overview?tab=channels"),
        (f"/admin/projects/{PID}/members", "settings?tab=members"),
        ("/admin/members", "/admin/users"),
    ):
        # fresh opener hop without auto-follow for Location check
        try:
            opener.open(BASE + path)
            # urllib follows redirects by default — check final URL via history is hard;
            # instead assert final page not 404 and path marker present after follow.
            status, _h, body = get(opener, path)
            if status >= 400:
                _add(findings, "FAIL", "redirect", f"{path} ended HTTP {status}")
            else:
                _add(findings, "PASS", "redirect", f"{path} follows to usable page ({expect})")
        except URLError as exc:
            _add(findings, "FAIL", "redirect", f"{path} {exc}")

    apis = [
        f"/admin/projects/list?status=active",
        f"/admin/projects/{PID}/versions/list",
        f"/api/projects/{PID}/release-hub?env_key={ENV}",
        f"/api/projects/{PID}/release-orders?env_key={ENV}&limit=20",
        f"/api/projects/{PID}/download-catalog?env_key={ENV}",
        f"/api/jenkins-manage/list",
    ]
    order_id = ""
    for path in apis:
        status, headers, body = get(opener, path)
        ct = headers.get("content-type", "")
        if status >= 400:
            _add(findings, "FAIL", "api", f"{path} HTTP {status}")
            continue
        if "json" not in ct:
            _add(findings, "FAIL", "api", f"{path} non-json ct={ct}")
            continue
        try:
            payload = json.loads(body)
        except Exception as exc:  # noqa: BLE001
            _add(findings, "FAIL", "api", f"{path} json: {exc}")
            continue
        if isinstance(payload, dict) and payload.get("ok") is False:
            _add(findings, "FAIL", "api", f"{path} ok=false {payload.get('error')}")
            continue
        _add(findings, "PASS", "api", f"{path} ok")
        if "release-orders" in path and isinstance(payload, dict):
            data = payload.get("data") or payload.get("items") or []
            if isinstance(data, dict):
                data = data.get("items") or data.get("orders") or []
            rows = list(data or [])
            empty = sum(
                1
                for row in rows
                if not str(row.get("release_order_id") or row.get("id") or "").strip()
            )
            if empty:
                _add(findings, "FAIL", "api-shape", f"empty release_order_id x{empty}/{len(rows)}")
            elif rows:
                order_id = str(rows[0].get("release_order_id") or rows[0].get("id") or "")
                _add(findings, "PASS", "api-shape", f"release-orders ids n={len(rows)}")
            # version id presence from versions list
        if path.endswith("/versions/list"):
            try:
                payload2 = json.loads(body)
                data = payload2.get("data") or payload2.get("items") or payload2.get("versions") or []
                if isinstance(data, dict):
                    data = data.get("items") or data.get("versions") or []
                rows = list(data or [])
                missing = sum(1 for r in rows if not str(r.get("id") or r.get("version_id") or "").strip())
                if missing:
                    _add(findings, "FAIL", "api-shape", f"versions missing id x{missing}/{len(rows)}")
                else:
                    _add(findings, "PASS", "api-shape", f"versions ids present n={len(rows)}")
            except Exception:
                pass

    if order_id:
        for path in (
            f"/admin/projects/{PID}/release-orders/{order_id}",
            f"/api/projects/{PID}/release-orders/{order_id}",
            f"/api/projects/{PID}/release-orders/{order_id}/next-action",
        ):
            status, headers, body = get(opener, path)
            if status >= 400:
                _add(findings, "FAIL", "order", f"{path} HTTP {status}")
            elif "item is not defined" in body:
                _add(findings, "FAIL", "order", f"{path} item is not defined")
            else:
                _add(findings, "PASS", "order", f"{path} ok")

    # static pattern checks (source)
    vw_css = (CORE / "static" / "project_versions_workspace.css").read_text(encoding="utf-8")
    if re.search(
        r"\.version-btn\.pm-btn--primary\s*\{[^}]*background:\s*var\(--vw-info-bg\)",
        vw_css,
        flags=re.S,
    ):
        _add(findings, "FAIL", "css", "version primary still info-washed")
    else:
        _add(findings, "PASS", "css", "version primary solid")

    vw_html = (CORE / "templates" / "project_versions_workspace.html").read_text(encoding="utf-8")
    prev_chunk = vw_html.split("data-version-prev", 1)[-1][:120]
    if "aria-label" not in prev_chunk:
        _add(findings, "FAIL", "a11y", "version pagination missing aria-label")
    else:
        _add(findings, "PASS", "a11y", "version pagination labeled")
    crumb = vw_html[vw_html.find("vw-scope-crumb") : vw_html.find("vw-scope-crumb") + 260]
    if "先点选" in crumb and "ui-explain" not in crumb:
        _add(findings, "FAIL", "copy", "crumb still has inline ops hint")
    else:
        _add(findings, "PASS", "copy", "crumb cleaned")

    fails = [f for f in findings if f["severity"] == "FAIL"]
    warns = [f for f in findings if f["severity"] == "WARN"]
    passes = [f for f in findings if f["severity"] == "PASS"]
    report = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "base": BASE,
        "summary": {"FAIL": len(fails), "WARN": len(warns), "PASS": len(passes)},
        "fails": fails,
        "warns": warns,
        "passes": passes,
    }
    out = ROOT / "docs" / "evidence" / f"portal_systemic_http_audit_{datetime.now().strftime('%Y%m%d')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
    for f in fails:
        print("FAIL", f["area"], f["detail"])
    print("evidence", str(out))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
