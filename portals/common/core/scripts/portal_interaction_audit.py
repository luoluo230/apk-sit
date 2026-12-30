"""Audit a single normal, throttled and zoomed run across the three Chrome suites."""
import argparse
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from platform_remaining_routes import REMAINING
from portal_performance_gate import CASES, INTERACTIONS, PAGES, performance_routes

MODES = ("normal", "slow", "zoom")
COVERED = {
    "members": "30-members", "editor": "18-dev", "accounts": "19-users",
    "approval": "01-approval", "audit": "02-audit-log", "messages": "09-notifications",
    "reports": "13-reports", "settings": "16-settings", "actions": "20-actions",
    "governance": "24-change-governance", "diagnostics": "27-diagnostics", "ops": "31-ops",
    "tasks": "34-tasks", "docs": "39-docs",
}
OUTSIDE = {"projects", "maintenance", "topology", "analytics"}
EXCLUDED = {"03-build-nodes", "07-members", "23-audit-log",  # aliases
            "04-channels", "25-channel-bindings",  # JSON
            "46-edit", "47-instance-log"}  # no Jenkins instance in the disposable site


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def read_run(folder, cases, expected):
    rows = {}
    for row in json.loads((folder / "measurements.json").read_text(encoding="utf8")):
        name, mode = key = row["name"], row["mode"]
        detail = f"{folder.name}: {key}"
        require(name in cases and mode in MODES and key not in rows and row["repeat"] == 0, detail)
        require("failure" not in row and not row["errors"] and not row["duplicates"]
                and row["overflow"] == 0 and row["ready"] > 0 and row["interaction"] >= 0, detail)
        if mode == "zoom":
            require(row["zoom"] == 2, detail)
        if name in REMAINING:
            require(row.get("action") == REMAINING[name], detail)
            path = expected[name]
            if name in ("04-channels", "25-channel-bindings"):
                require(type(row.get("json_items")) is int and row["json_items"] >= 0, detail)
            else:
                after = "/admin/jenkins/edit" if name == "47-instance-log" else path
                require(row.get("after") == after, detail)
        elif name in INTERACTIONS:
            require(row.get("action") == INTERACTIONS[name], detail)
            path = expected[name]
        else:
            path = urlsplit(cases[name][0]).path
            if name in COVERED:
                require(path == expected[COVERED[name]], detail)
        pattern = re.escape(path).replace(re.escape("{document}"), "[^/]+")
        require(re.fullmatch(pattern, row["destination"]), detail)
        image = folder / f"{mode}-{name}.png"
        require(image.is_file() and image.stat().st_size > 0, detail)
        rows[key] = row, image
    missing = {(name, mode) for name in cases for mode in MODES} - rows.keys()
    require(not missing, f"{folder}: missing {sorted(missing)}")
    return rows


def audit(root, folders, remaining=None):
    routes, expected = performance_routes("canvasqa")
    require(set(CASES) | set(PAGES) == set(COVERED) | OUTSIDE, "legacy action list changed")
    mapped = list(COVERED.values()) + list(INTERACTIONS) + list(EXCLUDED)
    require(set(mapped) == routes.keys() and len(mapped) == len(routes), "route gap or overlap")
    rows = {}
    environments = []
    for folder, cases in zip(folders, (CASES, PAGES, INTERACTIONS), strict=True):
        data = root / folder
        info = json.loads((data / "environment.json").read_text(encoding="utf8"))
        environments.append((info["commit"], info["version"]))
        rows.update(read_run(data, cases, expected))
    require(len(set(environments)) == 1, "browser or base commit differs")
    names = set(CASES) | set(PAGES) | set(INTERACTIONS)
    scope = "50 个路由中 43 个进入操作检查，另有 3 个别名、2 个 JSON 和 2 个缺少实例参数的入口。"
    if remaining:
        require(REMAINING.keys() == EXCLUDED, "supplement routes differ")
        folder = root / remaining
        extra = json.loads((folder / "environment.json").read_text(encoding="utf8"))
        require(extra["version"] == info["version"], "browser differs")
        rows.update(read_run(folder, REMAINING, expected))
        names.update(REMAINING)
        scope = (f"补测基线 {escape(extra['commit'][:8])}，涵盖 3 个旧地址跳转、2 个 JSON 响应和 2 个隔离实例页面。"
                 "合计 50 个路由，JSON 仅验响应，不计页面交互。两批基线不同，不能用于同版本性能汇总。")
    body = []
    for name in sorted(names, key=lambda n: COVERED.get(n, n)):
        label = COVERED.get(name, name)
        task = INTERACTIONS.get(name, REMAINING.get(name, name))
        cells = []
        for mode in MODES:
            r, image = rows[name, mode]
            href = escape(image.relative_to(root).as_posix())
            cells.append(f'<td><a href="{href}">{r["ready"]} / {r["interaction"]} / {r["api"]}</a></td>')
        body.append(f'<tr><td>{escape(label)}</td><td>{escape(task)}</td>{"".join(cells)}</tr>')
    report = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>开发者平台交互复验</title>
<style>body{{max-width:1000px;margin:32px auto;padding:0 16px;font:16px/1.6 system-ui;color:#142747}}
div{{overflow:auto}}table{{width:100%;white-space:nowrap;border-collapse:collapse}}
th,td{{text-align:left;padding:7px 12px;border-bottom:1px solid #dae2ee}}th{{background:#eef4ff}}
a{{color:#164eae}}a:hover{{color:#983400}}</style>
<h1>开发者平台交互复验</h1><p>{len(body)} 个检查场景，共 {len(rows)} 次。Chrome {escape(info['version'])}，
基线 {escape(info['commit'][:8])}。每格依次为就绪毫秒、操作毫秒和接口响应数。点击数值查看操作后截图。</p>
<p>各场景每档一次。慢网延迟 160 毫秒，下行 200 KB/s。就绪按场景选择器计时，操作含跳转等待。
{scope}
另测项目列表、GM 维护、拓扑画布和数据分析。该记录只用于回归，不代表生产性能或视觉验收。</p>
<div><table><thead><tr><th>入口</th><th>操作</th><th>常规</th><th>慢网</th><th>缩放 200%</th></tr></thead>
<tbody>{''.join(body)}</tbody></table></div></html>"""
    filename = "all-routes.html" if remaining else "interactions.html"
    (root / filename).write_text(report, encoding="utf8")
    print(f"{len(routes)} routes, {len(body)} scenarios, {len(rows)} checks and screenshots")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("folders", nargs=3, help="default, --platform and --interactions output directories")
    parser.add_argument("--remaining", help="Optional separate run of the seven supplemental checks")
    args = parser.parse_args()
    audit(args.root, args.folders, args.remaining)
