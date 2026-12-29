"""Static P7 design components. No application templates or runtime data."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ICONS = ROOT / "portals/common/core/static/project_ui/svg"
OUT = ROOT / "docs/design_assets"
STYLE = Path(__file__).with_name("reference.css").read_text(encoding="utf8")
SP = '<div class="sp"></div>'


def icon(name):
    svg = (ICONS / (name + ".svg")).read_text(encoding="utf8")
    if name != "portal_mark":
        import re
        svg = re.sub(r'stroke="#[a-fA-F0-9]+"', 'stroke="currentColor"', svg)
    return svg


def row(*parts, cls=""):
    return f'<div class="row {cls}">{"".join(parts)}</div>'


def box(body, cls=""):
    return f'<div class="box {cls}">{body}</div>'


def btn(text, kind="", symbol=""):
    return f'<div class="btn {kind}">{icon(symbol) if symbol else ""}{text}</div>'


def field(text, kind="", wide=False):
    cls = ("search " if kind == "search" else "") + ("sp" if wide else "")
    before = icon("global_search") if kind == "search" else ""
    after = SP + icon("global_chevron_down") if kind == "select" else ""
    return f'<div class="field {cls}">{before}{text}{after}</div>'


def form(label, value, kind=""):
    return f'<div><label>{label}</label>{field(value, kind)}</div>'


def stack(*rows):
    return '<div class="stack">' + ''.join(rows) + '</div>'


def tabs(current, *others):
    return f'<div class="tabs"><b>{current}</b>' + ''.join(f'<span>{t}</span>' for t in others) + '</div>'


def badge(name, color="blue"):
    return f'<div class="badge {color}">{icon(name)}</div>'


def metrics(values):
    colors = ["blue", "green", "amber", "blue"]
    return '<div class="metrics">' + ''.join(
        box(badge(sym, col) + f'<div><p>{name}</p><strong>{value}</strong></div>', "metric")
        for (sym, name, value), col in zip(values, colors)) + '</div>'


def tag(text, color="green"):
    return f'<span class="tag {color}">{text}</span>'


def link(text):
    return f'<span class="link">{text}</span>'


def person(name, i):
    color = ["blue", "green", "amber", "blue", "green"][i % 5]
    return f'<div class="person"><span class="avatar {color}">{name[0]}</span><b>{name}</b></div>'


def table(headers, records, title="", total=0, before="", after=""):
    head = f'<h2 class="head">{title}</h2>' if title else ""
    result = '<div class="card">' + before + head + '<table><tr>'
    result += ''.join(f'<th>{h}</th>' for h in headers.split()) + '</tr>'
    for record in records:
        assert len(record) == len(headers.split())
        result += '<tr>' + ''.join(f'<td>{v}</td>' for v in record) + '</tr>'
    if total:
        result += '</table>' + row(f'共 {total} 条', SP, f"每页 {len(records)} 条", '<span>‹</span>',
                                    '<span class="blue">1</span><span>2</span>' + ('<span>3</span>' if total > len(records)*2 else '') + ('<span>4</span>' if total > len(records)*3 else '') + '<span>›</span>', cls="pager")
    else:
        result += '</table>'
    return result + after + '</div>'


def bar(*fields):
    return box(row(*fields), 'bar')


def section(title, *actions):
    return row(f'<h2>{title}</h2>', SP, *actions)


def shell(title, body, actions="", active="", group="平台管理"):
    active = active or title
    nav = '<aside><div class="brand">' + icon("portal_mark") + 'Dev Portal</div>'
    nav += '<div class="studio"><span class="avatar">岚</span>岚屿工作室' + SP + icon("global_chevron_down") + '</div>'
    menus = {
        "工作空间": [("workbench", "工作台"), ("project_list", "项目列表"), ("message_center", "消息中心")],
        "平台管理": [("roles_member", "成员"), ("approval_center", "审批中心"), ("audit_log", "操作日志"),
                   ("project_setting", "系统设置")],
        "协作与数据": [("task", "项目任务"), ("doc", "文档中心"), ("performance", "数据分析"), ("build_artifact", "报表中心")],
    }
    if group in ("项目协作", "运行与运维"):
        menus = {"工作空间": menus["工作空间"],
                 "项目协作": [("project_overview", "项目概览"), ("task", "项目任务"), ("roles_member", "项目成员")],
                 "运行与运维": [("performance", "项目运维总览"), ("execute", "动作执行"),
                               ("agent_server", "节点诊断"), ("change_governance", "变更治理"), ("topology", "拓扑管理")]}
    for key, items in menus.items():
        nav += f'<p>{key}</p>'
        for sym, label in items:
            cls = "active" if label == active else ""
            nav += f'<nav class="{cls}">{icon("nav_" + sym)}{label}</nav>'
    nav += '<nav class="help">' + icon("nav_docs") + '帮助文档' + SP + icon("action_next") + '</nav></aside>'
    project = "云岸来信　 /　" if group in ("项目协作", "运行与运维") else ""
    header = '<header>' + icon("global_menu") + f'<div class="crumb">工作台　 /　{project}{group}<em>›</em><b>{title}</b></div>' + SP
    if project:
        header += field("开发环境", "select")
    header += field("搜索项目、版本或任务" + SP + "<kbd>/</kbd>", "search")
    header += icon("global_help") + icon("global_bell") + person("林遥", 0) + icon("global_chevron_down") + '</header>'
    heading = row(f'<h1>{title}</h1>', SP, actions, cls="title")
    return nav + header + '<main>' + heading + body + '</main>'
