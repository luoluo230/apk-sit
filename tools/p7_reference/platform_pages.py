"""Management and collaboration artboards for 04D and 06A."""
from layout import (SP, bar, box, btn, field, form, icon, link, metrics, person,
                    row, section, shell, stack, table, tabs, tag)

NAMES = ["林遥", "顾南", "周晓雨", "徐帆", "许安", "陆衡", "夏晨", "陈梦"]
DATES = ["12-29 16:08", "12-29 15:48", "12-29 15:02", "12-29 14:36",
         "12-29 14:19", "12-29 12:17", "12-29 10:18", "12-28 19:56"]
PROJECTS = ["云岸来信", "星野漫游", "风之原", "云岸来信", "星野漫游", "云岸来信", "风之原", "云岸来信"]
EXPORT = btn("导出 CSV", symbol="action_export")
RESET = btn("重置")
FILTER = btn("筛选", "primary")
REMOVE = '<span class="danger">移除</span>'


def accounts():
    roles = ["超级管理员", "管理员"] + ["普通用户"] * 6
    scopes = ["全部", "全部", "项目、审批、报表", "项目、文档", "项目、任务、文档",
              "项目、审批", "项目、文档", "项目、任务"]
    data = [(person(name, i), tag(roles[i], "blue"), scopes[i], "全部" if i < 2 else PROJECTS[i],
             tag("正常") if i != 6 else tag("停用", "red"), DATES[i],
             link("权限　 更多") if i else '<small>受保护</small>') for i, name in enumerate(NAMES)]
    return shell("成员", bar(field("搜索用户名、角色", "search", True)) +
                 table("用户名 角色 模块权限 操作权限 状态 最后登录 操作", data, total=18),
                 btn("批量导入", symbol="action_upload") + EXPORT + btn("添加用户", "primary", "action_add"))


def members():
    roles = ["负责人", "管理员", "开发者", "开发者", "查看者", "查看者", "开发者"]
    data = [(person(name, i), PROJECTS[0], field(roles[i], "select") if i else tag(roles[i], "blue"),
             REMOVE if i else '<small>受保护</small>') for i, name in enumerate(NAMES[:7])]
    before = tabs("项目成员", "服务器架构", "交付范围") + row(field("搜索成员用户名", "search", True),
                 field("查看者", "select"), btn("添加成员", "primary", "action_add"), cls="head")
    return shell("项目设置", table("成员 所属项目 角色 操作", data, before=before), active="项目成员", group="项目协作")


def settings():
    options = [("登录失败次数上限", "5", "超过上限后锁定账号"), ("锁定时长（分钟）", "15", "锁定期间禁止登录"),
               ("操作日志保留天数", "365", "过期日志自动清理"), ("站内通知开关", True, "是否开启站内通知"),
               ("会话超时（小时）", "6", "登录后保持会话的最长时间"), ("启用操作白名单", False, "仅允许白名单中的用户执行受限操作"),
               ("Webhook URL", "未配置", "仅显示配置状态，更新时填写新地址"), ("启用 SQLite", False, "将本地存储切换到 SQLite")]
    rows = [(name, field(value) if isinstance(value, str) else '<i class="toggle ' + ('on' if value else '') + '"></i>',
             f'<p>{help_text}</p>') for name, value, help_text in options]
    return shell("系统设置", table("配置项 值 说明", rows, "登录与安全",
                 after=row(SP, btn("保存设置", "primary"), cls="pager")))


def approval():
    subjects = ["安卓正式版 2.8.0", "版本回退 1.6.3", "测试渠道更新", "灰度放量至 20%", "开发环境回滚", "版本发布 2.7.0"]
    pending = [("2026-" + DATES[i], "版本发布" if i != 1 else "版本回退", NAMES[i+1], PROJECTS[i],
                link(subjects[i]), "生产环境" if i != 2 else "测试环境", link("查看详情")) for i in range(3)]
    mine = [(DATES[i], "版本发布", link(subjects[i]), tag(["已通过", "已拒绝", "已通过"][i-3],
            "red" if i == 4 else "green")) for i in range(3, 6)]
    return shell("审批中心", bar(field("全部类型", "select"), field("仅显示紧急", "select"), SP, RESET) +
                 table("申请时间 类型 申请人 项目 对象 说明 操作", pending, "待我审批　3") +
                 table("申请时间 类型 对象 状态", mine, "我的申请"), btn("发起申请", "primary", "action_add"))


def audit():
    actions = ["成员权限变更", "任务交接", "更新构建节点", "保存配置", "版本发布", "审批通过", "任务评论", "上传附件"]
    objects = ["顾南 · 管理员", "联机验证", "构建机 A", "会话超时时长", "2.8.0", "安卓正式版", "联机验证", "验收清单"]
    records = [("2026-" + DATES[i], NAMES[i], tag(a, "blue"), PROJECTS[i] + "　/　" + objects[i], "192.0.2." + str(i+1))
               for i, a in enumerate(actions)]
    return shell("操作日志", bar(field("搜索用户、操作", "search", True), field("全部用户", "select"),
                 field("全部操作", "select"), field("2026-12-01　至　2026-12-29"), FILTER, RESET) +
                 table("时间 用户 操作 详情 IP", records, total=20), EXPORT)


def messages():
    subjects = ["待审批 · 安卓正式版 2.8.0", "联机验证任务已交接", "构建完成 · 安卓测试包", "新增项目成员",
                "下载链接已生成", "灰度放量申请已通过", "收到任务评论", "版本发布完成"]
    data = [(DATES[i], tag(["审批", "任务", "构建", "项目"][i % 4], "amber" if i < 3 else ""),
             link(subject) if i < 3 else subject, link("标为已读") if i < 3 else "<small>已读</small>")
            for i, subject in enumerate(subjects)]
    return shell("消息中心", bar("类型", field("全部", "select")) +
                 table("时间 类型 标题 操作", data, total=17), btn("全部标为已读"), group="工作空间")


def tasks():
    items = ["核对安卓渠道配置", "联机验证与断线重连", "整理版本验收记录", "检查项目文档权限"]
    statuses = [tag("进行中", "blue"), tag("待开始", "amber"), tag("已完成"), tag("待开始", "amber")]
    cards = ""
    for i, item in enumerate(items):
        cards += box(stack(section(item, statuses[i]),
                     row(person(NAMES[i], i), "开发环境　 12 月 30 日", SP, link("编辑"), link("指派"),
                         link("活动日志"), link(f"评论（{i+1}）"), '<span class="danger">删除</span>')))
    return shell("项目任务", bar(field("搜索任务名称、内容", "search", True), field("全部状态", "select"),
                 btn("仅我的任务"), btn("全部任务", "primary"), btn("列表"), btn("卡片")) + cards,
                 btn("任务统计") + btn("创建任务", "primary", "action_add"), group="项目协作")


def reports():
    names = ["每周下载汇总", "构建成功率", "渠道下载分布", "版本交付明细", "每月下载汇总", "项目访问概览"]
    rows = [(link(name), PROJECTS[i], "2026-" + DATES[i], link("一键生成")) for i, name in enumerate(names)]
    form_row = box(stack(section("报表模板"), row(field("全部项目", "select", True),
                   field("模板名称", wide=True), field("说明", wide=True), btn("创建模板", "primary"))))
    return shell("报表中心", bar(field("全部项目", "select"), FILTER, RESET) + form_row +
                 table("名称 项目 创建时间 操作", rows), btn("数据分析看板"), group="协作与数据")


def analytics():
    top = metrics([("file_bundle", "历史构建数", "126"), ("nav_download_center", "区间下载量", "1,248"),
                   ("kpi_build", "总大小", "8.6 GB"), ("nav_project_list", "项目数", "3")])
    ring = '<div class="ring"><div><h1>1,248</h1><p>区间下载量</p></div></div>'
    labels = stack(*[row(tag("●", color), name, SP, val) for name, color, val in
                     zip(PROJECTS, ["blue","green","amber"], ["649", "374", "225"])])
    left = box(stack(section("项目分布"), '<div style="height:20px"></div>', row(ring, SP, labels, SP)))
    rows = [(f'{i+1:02}', link(f'{name}　{version}.apk'), count)
            for i, (name, version, count) in enumerate(zip(PROJECTS, ["2.8.0", "1.6.3", "1.0.4", "2.7.1", "1.6.2"],
            [421, 253, 225, 151, 121]))]
    right = table("排名 文件名 下载次数", rows, "累计下载排行")
    return shell("数据分析", bar("开始", field("2026-12-01"), "结束", field("2026-12-29"),
                 field("全部项目", "select", True), FILTER) + top + f'<div class="cols">{left}{right}</div>',
                 btn("返回工作台") + EXPORT, group="协作与数据")


def documents():
    labels = ["文档总数", "近 7 日更新", "我的创建", "我的收藏"]
    top = metrics(list(zip(["nav_doc","kpi_change","global_user","action_favorite"], labels, ["18","6","4","3"])))
    names = ["版本验收清单", "安卓发布流程", "开发环境接入指南", "项目成员权限说明", "任务交接记录"]
    rows = [(link(name), PROJECTS[i], NAMES[i], "2026-" + DATES[i], link("编辑　 权限") + '　<span class="danger">删除</span>')
            for i, name in enumerate(names)]
    create = row("<b>从模板创建</b>", *[btn(t) for t in ("产品需求", "发布流程", "运维手册", "接口文档")], cls="head")
    return shell("文档中心", top + bar(field("搜索标题、创建者、标签", "search", True),
                 field("全部项目","select"), field("全部模块","select"), field("全部分类","select"), FILTER, RESET) +
                 table("标题 项目 创建者 更新时间 操作", rows, before=create, total=18),
                 btn("新建文档","primary","action_add"), group="协作与数据")


def editor():
    title = row('<div><small>岚屿工作室　 /　 站点外观</small><h1>开发者官网可视化编辑器</h1></div>',
                SP, btn("返回站点配置"), btn("保存当前站点配置", "primary"), cls="title")
    modules = ["首页主视觉", "产品入口", "新闻动态", "帮助中心", "论坛动态", "公司简介", "媒体展示", "公司时间线"]
    sidebar = box('<h2>页面模块</h2>' + ''.join(
        f'<nav class="{"active" if i == 1 else ""}">{icon("global_menu")}{label}</nav>'
        for i, label in enumerate(modules)))
    center = box(stack(section("官网基础配置", field("传统模式", "select")),
                 form("站点名称", "岚屿游戏"), form("副标题", "开发者工作台与产品服务"),
                 form("首页主标题", "探索岚屿的游戏世界"), form("首页副标题", "查看产品动态，获取开发支持"),
                 form("主按钮文案", "浏览产品"), form("主按钮链接", "/products"),
                 form("次按钮文案", "帮助中心"), form("次按钮链接", "/support")))
    right = box(stack(section("模块属性"), form("模块类型", "产品入口", "select"), form("模块标题", "产品入口"),
                form("模块描述", "浏览全部产品"), form("本地标题", "产品入口"), form("本地摘要", "查看产品详情"),
                form("本地图片", "选择图片"), row(btn("上移"),btn("下移")), row(btn("复制"), btn("删除"))))
    return '<div class="editor">' + title + f'<div class="cols">{sidebar}{center}{right}</div></div>'


PAGES = dict(users=accounts, members=members, settings=settings, approval=approval, audit=audit,
             tasks=tasks, messages=messages, reports=reports, analytics=analytics, docs=documents, editor=editor)
