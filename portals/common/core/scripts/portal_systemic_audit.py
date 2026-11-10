# -*- coding: utf-8 -*-
"""Systemic portal quality audit — pages, APIs, JSON shape, primary CSS markers, JS patterns.
Exit 1 if any FAIL. Writes docs/evidence/portal_systemic_audit_<date>.json when possible.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "portals" / "common" / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.chdir(str(Path(__file__).resolve().parents[1]))

from app_new import app  # noqa: E402

PID = "GomeKu"
ENV = "development"
CORE = Path(__file__).resolve().parents[1]


def _login(c):
    with c.session_transaction() as s:
        s["user"] = "admin"
        s["admin_logged_in"] = True
        s["admin_username"] = "admin"
        s["username"] = "admin"


def _add(findings: List[Dict[str, Any]], severity: str, area: str, detail: str, **extra):
    findings.append({"severity": severity, "area": area, "detail": detail, **extra})


def check_pages(c, findings: List[Dict[str, Any]]) -> None:
    pages = [
        "/admin",
        "/admin/projects",
        f"/admin/projects/{PID}",
        f"/admin/projects/{PID}/overview?env_key={ENV}",
        f"/admin/projects/{PID}/versions?env_key={ENV}",
        f"/admin/projects/{PID}/build-history?scoped=1&env_key={ENV}",
        f"/admin/projects/{PID}/release?env_key={ENV}",
        f"/admin/projects/{PID}/release-hub?env_key={ENV}",
        f"/admin/projects/{PID}/release-orders?env_key={ENV}",
        f"/admin/projects/{PID}/download-center?env_key={ENV}",
        f"/admin/projects/{PID}/server-management?env_key={ENV}",
        f"/admin/projects/{PID}/settings",
        f"/admin/projects/{PID}/activities",
        f"/admin/projects/{PID}/channels",  # legacy → overview?tab=channels
        f"/admin/projects/{PID}/members",  # legacy → settings?tab=members
        "/admin/approval",
        "/admin/notifications",
        "/admin/my-tasks",
        "/admin/jenkins",
        "/admin/members",  # legacy → /admin/users
    ]
    for path in pages:
        resp = c.get(path, follow_redirects=True)
        body = resp.get_data(as_text=True)
        if resp.status_code >= 400:
            _add(findings, "FAIL", "page", f"{path} HTTP {resp.status_code}")
            continue
        if "服务异常" in body and "<h1>服务异常</h1>" in body:
            _add(findings, "FAIL", "page", f"{path} 服务异常页")
            continue
        empties = re.findall(
            r'<a[^>]*class="[^"]*pm-btn--primary[^"]*"[^>]*>\s*</a>',
            body,
            flags=re.I,
        )
        if empties:
            _add(findings, "FAIL", "page", f"{path} empty primary x{len(empties)}")
        # visible instructional crumbs that are not ui-explain-hidden
        crumb_m = re.search(
            r'class="vw-scope-crumb"[^>]*>(.*?)</p>',
            body,
            flags=re.S,
        )
        if crumb_m and "先点选" in crumb_m.group(1):
            _add(findings, "FAIL", "copy", f"{path} vw-scope-crumb 仍含操作指引")
        if "ui_page_help" not in body and path.startswith("/admin"):
            # some redirects/minimal pages may omit — warn only for project shells
            if f"/projects/{PID}/" in path or path in ("/admin", "/admin/projects"):
                if "ui-page-help" not in body and "本页帮助" not in body and "ui_page_help" not in body:
                    _add(findings, "WARN", "help", f"{path} 未见帮助入口标记")
        _add(findings, "PASS", "page", f"{path} ok")


def check_apis(c, findings: List[Dict[str, Any]]) -> Dict[str, Any]:
    ctx: Dict[str, Any] = {"order_id": "", "version_id": ""}
    apis = [
        f"/admin/projects/list?status=active",
        f"/admin/projects/{PID}/versions/list",
        f"/api/projects/{PID}/release-hub?env_key={ENV}",
        f"/api/projects/{PID}/release-orders?env_key={ENV}&limit=20",
        f"/api/projects/{PID}/overview?env_key={ENV}",
        f"/api/projects/{PID}/download-catalog?env_key={ENV}",
        f"/api/jenkins-manage/list",
    ]
    # wrong path that previously caused 404 noise — must stay documented
    wrong = f"/api/projects/{PID}/versions"
    resp_wrong = c.get(wrong)
    if resp_wrong.status_code == 200:
        _add(findings, "WARN", "api", f"{wrong} unexpectedly 200 (check ambiguity)")
    else:
        _add(findings, "PASS", "api", f"{wrong} correctly not a list endpoint ({resp_wrong.status_code})")

    for path in apis:
        resp = c.get(path)
        ct = (resp.headers.get("Content-Type") or "").lower()
        if resp.status_code >= 400:
            _add(findings, "FAIL", "api", f"{path} HTTP {resp.status_code}")
            continue
        if "json" not in ct:
            _add(findings, "FAIL", "api", f"{path} non-json ct={ct}")
            continue
        try:
            payload = resp.get_json(silent=True) or json.loads(resp.get_data(as_text=True))
        except Exception as exc:  # noqa: BLE001
            _add(findings, "FAIL", "api", f"{path} json parse: {exc}")
            continue
        if isinstance(payload, dict) and payload.get("ok") is False:
            _add(findings, "FAIL", "api", f"{path} ok=false error={payload.get('error')}")
            continue
        _add(findings, "PASS", "api", f"{path} ok")

        if "release-orders" in path and isinstance(payload, dict):
            data = payload.get("data") or payload.get("items") or []
            if isinstance(data, dict):
                data = data.get("items") or data.get("orders") or data.get("rows") or []
            rows = list(data or [])
            empty = 0
            for row in rows:
                rid = str(row.get("release_order_id") or row.get("id") or "").strip()
                if not rid:
                    empty += 1
                elif not ctx["order_id"]:
                    ctx["order_id"] = rid
            if empty:
                _add(findings, "FAIL", "api-shape", f"release-orders empty release_order_id x{empty}/{len(rows)}")
            elif rows:
                _add(findings, "PASS", "api-shape", f"release-orders ids present n={len(rows)}")
            else:
                _add(findings, "WARN", "api-shape", "release-orders empty list")

        if path.endswith("/versions/list") and isinstance(payload, dict):
            data = payload.get("data") or payload.get("items") or payload.get("versions") or []
            if isinstance(data, dict):
                data = data.get("items") or data.get("versions") or []
            rows = list(data or [])
            for row in rows:
                vid = str(row.get("id") or row.get("version_id") or "").strip()
                if vid:
                    ctx["version_id"] = vid
                    break

    if ctx["order_id"]:
        oid = ctx["order_id"]
        for path in (
            f"/admin/projects/{PID}/release-orders/{oid}",
            f"/api/projects/{PID}/release-orders/{oid}",
            f"/api/projects/{PID}/release-orders/{oid}/next-action",
        ):
            resp = c.get(path, follow_redirects=True)
            body = resp.get_data(as_text=True)
            if resp.status_code >= 400:
                _add(findings, "FAIL", "order", f"{path} HTTP {resp.status_code}")
            elif "item is not defined" in body:
                _add(findings, "FAIL", "order", f"{path} contains item is not defined")
            elif path.startswith("/api/") and "json" not in (resp.headers.get("Content-Type") or "").lower():
                _add(findings, "FAIL", "order", f"{path} non-json")
            else:
                _add(findings, "PASS", "order", f"{path} ok")
    else:
        _add(findings, "WARN", "order", "no order_id to deep-check")

    return ctx


def check_static_patterns(findings: List[Dict[str, Any]]) -> None:
    # CSS: version primary washed out
    vw_css = (CORE / "static" / "project_versions_workspace.css").read_text(encoding="utf-8")
    if re.search(
        r"\.version-btn\.pm-btn--primary\s*\{[^}]*background:\s*var\(--vw-info-bg\)",
        vw_css,
        flags=re.S,
    ):
        _add(
            findings,
            "FAIL",
            "css",
            "version-btn.pm-btn--primary 被洗成浅蓝字（蓝底蓝字观感）",
        )
    else:
        _add(findings, "PASS", "css", "version primary button not info-washed")

    # pagination a11y
    vw_html = (CORE / "templates" / "project_versions_workspace.html").read_text(encoding="utf-8")
    prev_chunk = vw_html.split("data-version-prev", 1)[-1][:120] if "data-version-prev" in vw_html else ""
    next_chunk = vw_html.split("data-version-next", 1)[-1][:120] if "data-version-next" in vw_html else ""
    if "data-version-prev" in vw_html and "aria-label" not in prev_chunk:
        _add(findings, "FAIL", "a11y", "version pagination prev 缺 aria-label")
    elif "data-version-next" in vw_html and "aria-label" not in next_chunk:
        _add(findings, "FAIL", "a11y", "version pagination next 缺 aria-label")
    else:
        _add(findings, "PASS", "a11y", "version pagination labeled")

    crumb_idx = vw_html.find("vw-scope-crumb")
    if crumb_idx >= 0:
        crumb_chunk = vw_html[crumb_idx : crumb_idx + 280]
        if "先点选" in crumb_chunk and "ui-explain" not in crumb_chunk:
            _add(findings, "FAIL", "copy", "vw-scope-crumb 内联操作指引未迁出到帮助")
        else:
            _add(findings, "PASS", "copy", "vw-scope-crumb 无内联操作指引")

    # scan JS for renderIssueAction(issue, item) regressions and bare item refs in templates
    js_root = CORE / "static"
    bad_item = []
    for path in js_root.rglob("*.js"):
        if "jenkins-clone" in str(path) or "vendor" in path.name.lower():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "renderIssueAction(issue, item)" in text:
            bad_item.append(str(path.relative_to(CORE)))
        # toast(error.message) without Chinese fallback for ReferenceError is soft warn if naked
    if bad_item:
        _add(findings, "FAIL", "js", "renderIssueAction(issue, item) still present", files=bad_item)
    else:
        _add(findings, "PASS", "js", "renderIssueAction arity OK")

    # studio-page a color override without primary exception would be bad — ensure exception exists
    studio = (CORE / "static" / "project_ui" / "studio-pages.css").read_text(encoding="utf-8")
    if ".studio-page a.pm-btn--primary" not in studio or "color: #fff" not in studio:
        _add(findings, "FAIL", "css", "studio-page primary white-label override missing")
    else:
        _add(findings, "PASS", "css", "studio-page primary override present")

    # light-primary anti-pattern across css
    washed = []
    for path in (CORE / "static").rglob("*.css"):
        if "jenkins-clone" in str(path):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(
            r"pm-btn--primary[^{]*\{[^}]*(?:#e6f4ff|vw-info-bg|oc-info-bg)",
            text,
            flags=re.S,
        ):
            washed.append(str(path.relative_to(CORE)))
    if washed:
        _add(findings, "FAIL", "css", "pm-btn--primary washed to info style", files=washed)
    else:
        _add(findings, "PASS", "css", "no pm-btn--primary info-wash (outside known)")


def main() -> int:
    findings: List[Dict[str, Any]] = []
    with app.test_client() as c:
        _login(c)
        check_pages(c, findings)
        check_apis(c, findings)
        check_static_patterns(findings)

    fails = [f for f in findings if f["severity"] == "FAIL"]
    warns = [f for f in findings if f["severity"] == "WARN"]
    passes = [f for f in findings if f["severity"] == "PASS"]
    report = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "summary": {"FAIL": len(fails), "WARN": len(warns), "PASS": len(passes)},
        "fails": fails,
        "warns": warns,
        "passes": passes,
    }
    out_dir = ROOT / "docs" / "evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    out = out_dir / f"portal_systemic_audit_{stamp}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
    for f in fails:
        print("FAIL", f["area"], f["detail"])
    for w in warns:
        print("WARN", w["area"], w["detail"])
    print("evidence", str(out))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
