"""Cross-check GET candidates by deployment, Flask rule and endpoint against local P7 evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path

PROJECT = "/admin/projects/<project_id>/"
WIDTHS = [1440, 1280, 1920, 768, 375, 390]
READS = {
    "/admin/project": "project",
    "/admin/projects/list": "projects/list",
    "/admin/projects/get/<project_id>": "projects/get/teamqa",
    "/admin/projects/user-options": "projects/user-options",
    "/admin/projects/validate-username": "projects/validate-username?username=platformqa",
    "/admin/users/list": "users/list",
    "/admin/users/get/<username>": "users/get/platformqa",
    "/admin/rbac/users/<username>": "rbac/users/platformqa",
    PROJECT + "tasks/list": "projects/teamqa/tasks/list",
}
EXPORTS = {
    "/admin/users/export": "CSV headers, duplicate and export",
    "/admin/audit-log/export": "expired pending and approval, audit export and filter",
    "/admin/reports/run/<template_id>": "Reports project isolation, exact filename, independent pagination, retry and CSV PASS",
}
FILES = {
    PROJECT + "tasks/file/<filename>", "/admin/projects/icon/<filename>",
    "/docs/<doc_id>/attachment/<att_id>", "/workspace/file/<path:filename>",
    "/pub/download/<path:filename>", "/pub/oss-download/<path:object_key>",
    "/qr/<path:filename>", "/uploaded-media/<path:relative_path>",
}


def require(ok, item):
    if not ok:
        raise ValueError(item)


def check_logs(path, *markers):
    lines = path.read_text(encoding="utf-8").splitlines()
    require(not any("Traceback (most recent call last)" in line for line in lines), path)
    for marker in markers:
        require(any(marker in line for line in lines), (path, marker))


def evidence(args):
    """These markers are specific to the isolated fixtures in the browser gates."""
    matrix = json.loads(args.matrix.read_text(encoding="utf-8"))
    require(len(matrix) == 50, "expected 50 browser visits")
    records = {}

    def add(mode, url, kind, proof, endpoint=None):
        key = mode, url
        require(key not in records, key)
        records[key] = (kind, proof, endpoint)

    for index, row in enumerate(matrix):
        require(row["index"] == index and row["status"] == 200 and not row.get("failure")
                and not row["errors"] and not row["overflow"] and row["widths"] == WIDTHS
                and row["destination"] == row["expected"], row)
        for width in (375, 1440):
            image = args.matrix.with_name(f"surface-{index}-{width}.png")
            require(image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), image)
        kind = "redirect" if row["path"] != row["destination"] else "page"
        add("admin", row["rule"], kind, index, row["endpoint"])

    check_logs(args.log, *(f"GET {s} 200" for s in READS.values()), *EXPORTS.values(),
               "Bootstrap Markdown download PASS")
    check_logs(args.roles, "Bootstrap Markdown ops denied 403")
    for url in READS:
        add("admin", url, "json", "log")
    for url in EXPORTS:
        add("admin", url, "csv", "log")
    add("admin", "/docs/client_bootstrap_contract", "download", "log+roles")
    for mode, name in (("admin", "gm"), ("baas", "standalone")):
        log = getattr(args, name)
        check_logs(log, "GM pause, resume, confirmation, audit and service isolation PASS")
        for suffix in ("casual-services", "casual-services/<service_id>", "baas-gm"):
            path = suffix.replace("<service_id>", "cloudcape-prod-01")
            check_logs(log, f"GET /admin/projects/cloudcape/{path}?env_key=production 200")
            add(mode, PROJECT + suffix, "request", name)
        add(mode, PROJECT + "baas-gm/<service_id>", "gm", name)
    check_logs(args.standalone, "GET /admin/baas 200")
    add("baas", "/admin/baas", "request", "standalone")
    check_logs(args.canvas, "/admin/projects/canvasqa/topologies/canvas?",
               "Canvas script loaded workbench.js?v=", "Zoom center, lock, grid toggle",
               "Live heartbeat and missing sample PASS")
    add("admin", PROJECT + "topologies/canvas", "canvas", "canvas")
    add("admin", "/ops-assets/workbench.js", "script", "canvas")
    return records


def exclusions():
    items = {}
    for mode in ("admin", "forum", "player"):
        for suffix in ("", "/portal/dev", "/portal/player"):
            items[mode, "/admin/community" + suffix] = "deferred"
    for url in FILES:
        items["admin", url] = "file"
    for url in ("/admin/fs/browse", "/workspace/credentials/<cid>/reveal"):
        items["admin", url] = "sensitive"
    return items


def audit(routes, records):
    remaining = records.copy()
    excluded = exclusions()
    rows = []
    duplicate = ("admin", PROJECT + "tasks", "project_delivery.project_tasks_page")
    seen = set()
    for route in routes:
        if route.get("batch") not in ("P7-04C", "P7-04D"):
            continue
        key = route["mode"], route["url"]
        identity = (*key, route["endpoint"])
        require(identity not in seen and "GET" in route["methods"], identity)
        seen.add(identity)
        proof = None
        if identity == duplicate:
            require(records[key][2] == "admin_routes.project_tasks_page", identity)
            kind = "duplicate"
        elif key in excluded:
            kind = excluded.pop(key)
        else:
            require(key in remaining, identity)
            kind, proof, endpoint = remaining.pop(key)
            require(endpoint is None or endpoint == route["endpoint"], identity)
        row = {field: route[field] for field in ("batch", "mode", "url", "endpoint", "source")}
        rows.append(dict(row, kind=kind, proof=proof))
    require(not remaining and not excluded and duplicate in seen, (list(remaining), list(excluded)))
    counts = Counter(row["kind"] for row in rows)
    require(counts["redirect"] == 6 and counts["page"] == 44, counts)
    return {"counts": counts, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inventory", "matrix", "log", "roles", "gm", "standalone", "canvas"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    routes = json.loads(args.inventory.read_text(encoding="utf-8"))["routes"]
    result = audit(routes, evidence(args))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
