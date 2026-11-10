# -*- coding: utf-8 -*-
"""Local smoke audit for admin workbench main path. Exit 1 on failures."""

from __future__ import annotations

import json
import re
import sys
from typing import Any, Dict, List, Tuple

sys.path.insert(0, ".")

from app_new import app  # noqa: E402


def _login(c):
    with c.session_transaction() as s:
        s["user"] = "admin"
        s["admin_logged_in"] = True
        s["admin_username"] = "admin"
        s["username"] = "admin"


def _check_page(c, path: str) -> Tuple[bool, str]:
    resp = c.get(path, follow_redirects=True)
    body = resp.get_data(as_text=True)
    if resp.status_code >= 400:
        return False, f"HTTP {resp.status_code}"
    if "服务异常" in body and "<h1>服务异常</h1>" in body:
        return False, "error page 服务异常"
    # primary buttons with empty text
    empties = re.findall(
        r'<a[^>]*class="[^"]*pm-btn--primary[^"]*"[^>]*>\s*</a>',
        body,
        flags=re.I,
    )
    if empties:
        return False, f"empty primary button x{len(empties)}"
    return True, f"ok len={len(body)}"


def _check_json(c, path: str) -> Tuple[bool, str]:
    resp = c.get(path)
    if resp.status_code >= 400:
        return False, f"HTTP {resp.status_code}"
    ct = (resp.headers.get("Content-Type") or "").lower()
    if "json" not in ct:
        return False, f"non-json content-type={ct}"
    try:
        payload = resp.get_json(silent=True) or json.loads(resp.get_data(as_text=True))
    except Exception as exc:  # noqa: BLE001
        return False, f"json parse: {exc}"
    if isinstance(payload, dict) and payload.get("ok") is False:
        return False, f"ok=false error={payload.get('error')}"
    return True, "ok"


def main() -> int:
    pid = "GomeKu"
    env = "development"
    pages = [
        "/admin",
        "/admin/projects",
        f"/admin/projects/{pid}",
        f"/admin/projects/{pid}/overview?env_key={env}",
        f"/admin/projects/{pid}/versions?env_key={env}",
        f"/admin/projects/{pid}/build-history?scoped=1&env_key={env}",
        f"/admin/projects/{pid}/release?env_key={env}",
        f"/admin/projects/{pid}/release-hub?env_key={env}",
        f"/admin/projects/{pid}/release-orders?env_key={env}",
        f"/admin/projects/{pid}/download-center?env_key={env}",
        f"/admin/projects/{pid}/server-management?env_key={env}",
        "/admin/approval",
        "/admin/notifications",
        "/admin/my-tasks",
        "/admin/jenkins",
    ]
    apis = [
        f"/admin/projects/list?status=active",
        f"/admin/projects/{pid}/versions/list",
        f"/api/projects/{pid}/overview?env_key={env}",
        f"/api/projects/{pid}/release-hub?env_key={env}",
        f"/api/projects/{pid}/client-server-alignment?env_key={env}",
        f"/api/projects/{pid}/release-orders?env_key={env}&limit=5",
        f"/api/projects/{pid}/context-options?env_key={env}",
    ]
    fails: List[Dict[str, Any]] = []
    with app.test_client() as c:
        _login(c)
        print("== pages ==")
        for path in pages:
            ok, msg = _check_page(c, path)
            print(("PASS" if ok else "FAIL"), path, msg)
            if not ok:
                fails.append({"kind": "page", "path": path, "msg": msg})
        print("== apis ==")
        for path in apis:
            ok, msg = _check_json(c, path)
            print(("PASS" if ok else "FAIL"), path, msg)
            if not ok:
                fails.append({"kind": "api", "path": path, "msg": msg})

        # release-order detail + next-action
        orders_resp = c.get(f"/api/projects/{pid}/release-orders?env_key={env}&limit=3")
        orders = (orders_resp.get_json(silent=True) or {}).get("data") or []
        if orders:
            oid = str(orders[0].get("release_order_id") or "")
            print("== order ==", oid)
            for path in (
                f"/admin/projects/{pid}/release-orders/{oid}",
                f"/api/projects/{pid}/release-orders/{oid}",
                f"/api/projects/{pid}/release-orders/{oid}/next-action",
            ):
                if path.startswith("/api/"):
                    ok, msg = _check_json(c, path)
                else:
                    ok, msg = _check_page(c, path)
                print(("PASS" if ok else "FAIL"), path, msg)
                if not ok:
                    fails.append({"kind": "order", "path": path, "msg": msg})
        else:
            print("WARN no release orders for detail probe")

        # workbench focus CTA for risks should point versions
        admin_html = c.get("/admin").get_data(as_text=True)
        m = re.search(r'class="studio-focus"[\s\S]*?href="([^"]+)"[^>]*>去处理', admin_html)
        focus = m.group(1) if m else ""
        print("focus_href", focus)
        if "/versions" not in focus:
            fails.append({"kind": "focus", "path": "/admin", "msg": f"unexpected focus href {focus}"})
            print("FAIL focus CTA not versions")
        else:
            print("PASS focus CTA versions")

    print("== summary ==")
    print("fails", len(fails))
    for row in fails:
        print(row)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
