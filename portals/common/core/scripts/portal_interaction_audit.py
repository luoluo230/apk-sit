"""Audit a single normal, throttled and zoomed run across the three Chrome suites."""
import argparse
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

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
EXCLUDED = {"03-build-history", "07-runtime", "23-audit-log",
            "04-channels", "25-channel-bindings",  # JSON
            "46-edit", "47-instance-log"}  # no Jenkins instance in the disposable site


# Describe what was actually asserted, including actions that deliberately stop before committing.
CHECKS = {
    "projects": "项目搜索无结果后清空并回读两张卡片", "members": "成员邀请用户名、角色与按钮的键盘顺序",
    "accounts": "检索账号并清空", "editor": "复制模块，核对草稿卡片数量",
    "maintenance": "取消维护确认并恢复焦点", "topology": "选择网关并回读属性栏编号",
    "settings": "改动后还原登录限制，核对保存按钮", "messages": "筛选消息类型并回读地址参数",
    "approval": "按项目筛选审批并回读参数", "audit": "长中文关键词检索并回读参数",
    "reports": "按项目筛选报表并回读参数", "docs": "长中文关键词检索文档并回读参数",
    "analytics": "按项目筛选分析并回读参数", "tasks": "键盘打开并取消新建任务",
    "ops": "展开运行详情，核对拓扑链接", "actions": "选择网关并核对预检按钮，不执行",
    "diagnostics": "打开详情、退出并清空筛选", "governance": "打开并取消冻结确认",
    "filter-openapi": "检索并展开接口定义", "runtime-tab": "切换运行节点并检查空状态",
    "commercial-filter": "切换商业构建筛选", "status-filter": "任务状态筛选后回读",
    "product-edit": "进入编辑，核对产品名称", "product-draft": "改写并还原产品名，不提交",
    "load-admin": "加载管理员并核对只读限制", "project-search": "检索项目并核对概览链接",
    "cancel-server": "新建服务弹窗取消", "open-editor": "进入开发者站编辑器并查看模块",
    "environment-filter": "切换活动环境并核对响应", "cancel-agent": "打开并取消新增 Agent",
    "channel-to-overview": "从渠道返回并核对项目概览", "read-project-doc": "打开项目文档并回读正文",
    "download-filter": "筛选测试环境并检查无版本提示", "member-role": "切换并恢复邀请角色",
    "task-list": "从统计进入任务列表并保留环境", "cancel-device": "取消添加设备",
    "cancel-topology": "取消创建拓扑", "close-expired-binding": "过期绑定拒绝保存并关闭抽屉",
    "doc-draft": "改写并还原标题，不提交", "open-doc-edit": "打开编辑并核对文档标题",
    "open-doc": "从权限页返回文档并回读正文", "bookmarks-tab": "切换书签并回读标签状态",
    "reselect-agent": "失效链接返回管理页重选", "clear-device": "清空设备编号并核对刷新提示",
    "history-build-focus": "从构建历史直达版本工作台构建步骤", "channels-json": "检查渠道 JSON 响应",
    "runtime-service-filter": "运行详情按服务筛选", "redirect-audit-filter": "按项目检索审计记录",
    "bindings-json": "检查渠道绑定 JSON 响应", "isolated-jenkins-draft": "核对隔离实例，改写并还原名称",
    "isolated-jenkins-log": "检查日志地址脱敏，回到对应实例",
}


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
                after = {"47-instance-log": "/admin/jenkins/edit",
                         "03-build-history": "/admin/projects/canvasqa/versions"}.get(name, path)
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
        with Image.open(image) as shot:
            require(shot.format == "PNG" and min(shot.size) > 0, detail)
            shot.verify()
        rows[key] = row, image
    missing = {(name, mode) for name in cases for mode in MODES} - rows.keys()
    require(not missing, f"{folder}: missing {sorted(missing)}")
    return rows


def audit(root, folders, remaining=None, same_source=False):
    routes, expected = performance_routes("canvasqa")
    require(set(CASES) | set(PAGES) == set(COVERED) | OUTSIDE, "action list changed")
    mapped = list(COVERED.values()) + list(INTERACTIONS) + list(EXCLUDED)
    require(set(mapped) == routes.keys() and len(mapped) == len(routes), "route gap or overlap")
    rows = {}
    environments = []
    sources = []
    for folder, cases in zip(folders, (CASES, PAGES, INTERACTIONS), strict=True):
        data = root / folder
        info = json.loads((data / "environment.json").read_text(encoding="utf8"))
        environments.append((info["commit"], info["version"]))
        sources.append(info)
        rows.update(read_run(data, cases, expected))
    require(len(set(environments)) == 1, "browser or base commit differs")
    names = set(CASES) | set(PAGES) | set(INTERACTIONS)
    scope = "50 个路由中 43 个进入操作检查，另有 3 个项目流程、2 个 JSON 和 2 个缺少实例参数的入口。"
    if remaining:
        require(REMAINING.keys() == EXCLUDED, "supplement routes differ")
        folder = root / remaining
        extra = json.loads((folder / "environment.json").read_text(encoding="utf8"))
        require(extra["version"] == info["version"], "browser differs")
        rows.update(read_run(folder, REMAINING, expected))
        names.update(REMAINING)
        scope = (f"补测基线 {escape(extra['commit'][:8])}，涵盖构建定位、服务筛选、项目审计、2 个 JSON 响应和 2 个隔离实例页面。"
                 "合计 50 个路由，JSON 仅验响应，不计页面交互。")
        sources.append(extra)
    clean = all(s.get("tracked_changes") == [] and s.get("untracked") == [] for s in sources)
    same_commit = len({s["commit"] for s in sources}) == 1
    if same_source:
        require(clean and same_commit, "core files changed or baseline differs")
    if not clean:
        scope += "源文件有变动或缺少记录，不能按同一提交汇总。"
    elif not same_commit:
        scope += "两批基线不同，不能用于同版本性能汇总。"
    else:
        scope += "各批次为同一提交，采集时核心目录未记录文件变动。"
    body = []
    for name in sorted(names, key=lambda n: COVERED.get(n, n)):
        label = COVERED.get(name, name)
        task = CHECKS[INTERACTIONS.get(name, REMAINING.get(name, name))]
        cells = []
        for mode in MODES:
            r, image = rows[name, mode]
            href = escape(image.relative_to(root).as_posix())
            cells.append(f'<td><a href="{href}">{r["ready"]} / {r["interaction"]} / {r["api"]}</a></td>')
        path = routes[label][0] if label in routes else rows[name, "normal"][0]["destination"]
        body.append(f'<tr><td>{escape(label)}<small>{escape(path)}</small></td>'
                    f'<td>{escape(task)}</td>{"".join(cells)}</tr>')
    report = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>开发者平台交互复验</title>
<style>body{{max-width:1240px;margin:32px auto;padding:0 16px;font:16px/1.6 system-ui;color:#142747}}
small{{display:block;color:#586989;white-space:normal;overflow-wrap:anywhere;max-width:350px}}
div{{overflow:auto}}table{{width:100%;white-space:nowrap;border-collapse:collapse}}
th,td{{text-align:left;padding:7px 12px;border-bottom:1px solid #dae2ee}}th{{background:#eef4ff}}
a{{color:#164eae}}a:hover{{color:#983400}}</style>
<h1>开发者平台交互复验</h1><p>{len(body)} 个检查场景，共 {len(rows)} 次。Chrome {escape(info['version'])}，
基线 {escape(info['commit'][:8])}。每格依次为就绪毫秒、操作毫秒和接口响应数。点击数值查看操作后截图。</p>
<p>各场景每档一次。慢网延迟 160 毫秒，下行 200 KB/s。就绪按场景选择器计时，操作含跳转等待。
{scope}
另测项目列表、GM 维护、拓扑画布和数据分析。仅验证表内动作，不含所有按钮。耗时仅供本机回归排查，不能代替独立性能测试和视觉验收。</p>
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
    parser.add_argument("--same-source", action="store_true", help="Require clean core sources at a single commit")
    args = parser.parse_args()
    audit(args.root, args.folders, args.remaining, args.same_source)
