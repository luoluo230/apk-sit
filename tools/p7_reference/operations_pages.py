"""06A operational views in the P7 project shell."""
from layout import SP, badge, bar, box, btn, field, form, link, metrics, row, section, shell, stack, table, tabs, tag


def page(title, content, actions):
    return shell(title, content, actions, group="运行与运维")


def overview():
    items = [
        ("performance", "项目运行态势", "查看当前环境的服务、节点和运行状态。", "运行详情"),
        ("topology", "拓扑资产与编排", "管理拓扑、服务端口及部署关系。", "进入拓扑管理"),
        ("execute", "动作执行中心", "预检并执行节点维护操作，查看结果。", "进入动作执行"),
        ("agent_server", "节点诊断", "按节点和健康状态筛选，查看诊断详情。", "进入节点诊断"),
        ("nav_change_governance", "变更治理", "核对变更窗口和环境冻结状态。", "进入变更治理"),
        ("audit_log", "操作日志", "追溯操作人、目标、时间和结果。", "查看日志")]
    top = metrics([("nav_agent_server", "节点总数", "7"), ("kpi_health", "健康节点", "5"),
                   ("status_warning", "异常节点", "2"), ("nav_execute", "执行中", "0")])
    cards = '<div class="tiles">'
    for i, (sym, label, desc, action) in enumerate(items):
        cards += box(stack(row(badge(sym if sym.startswith("nav_") else "nav_" + sym,
                                     ["blue","green","blue","amber","blue","green"][i]), f'<h2>{label}</h2>'),
                           f'<p>{desc}</p>', link(action + "　›")))
    return page("项目运维总览", bar("<b>云岸来信</b>", tag("开发环境","blue"), SP, "当前拓扑", link("开发联调集群")) +
                top + cards + '</div>', btn("进入拓扑编排", "primary", "nav_topology"))


def actions():
    control = box(stack(section("单节点执行"), form("动作类型", "健康检查", "select"),
                        form("中间件类型", "全部", "select"), form("运行范围", "当前环境", "select"),
                        form("目标节点", "world-01", "select"),
                        '<div class="note">目标为云岸来信的开发环境。执行前请核对节点与动作类型。</div>',
                        row(SP, btn("预检查"), btn("风险分析"), btn("执行", "primary"))))
    result = box(stack(section("执行结果", tag("检查通过")), '<div class="note">健康检查已返回，目标服务正常响应。</div>',
                       row("目标节点", SP, "<b>world-01</b>"), row("动作类型", SP, "健康检查"),
                       row("执行时间", SP, "12-29 16:08:24"), row("返回结果", SP, tag("正常")),
                       '<div class="rule"></div>', section("风险评估"), "<p>当前动作为只读检查，不会修改节点状态。</p>"))
    return page("动作执行", '<div class="card">' + tabs("执行", "任务队列", "关联视图") +
                '</div><div class="cols">' + control + result + '</div>', btn("Agent") + btn("变更治理"))


def diagnostics():
    summary = metrics([("nav_agent_server", "总节点", "7"), ("status_success", "健康", "5"),
                       ("status_warning", "警告", "1"), ("status_error", "严重", "1")])
    services = ["gateway", "world", "login", "redis", "mongo", "chat", "game"]
    rows = [(link(name + "-01"), "开发联调集群", name, tag("严重","red") if i == 0 else
             tag("警告","amber") if i == 1 else tag("健康"), "16:08:24", link("查看详情")) for i, name in enumerate(services)]
    return page("节点诊断", summary + bar(field("搜索节点 ID", "search", True), field("全部角色", "select"),
                field("全部状态", "select"), btn("清除筛选"), btn("导出 CSV", symbol="action_export")) +
                table("节点 拓扑 角色 健康状态 采样时间 操作", rows), btn("动作执行") + btn("刷新数据","primary","action_refresh"))


def governance():
    top = metrics([("nav_change_governance", "活跃变更单", "3"), ("status_success", "通过率（24h）", "100%"),
                   ("status_warning", "失败率（24h）", "0%"), ("nav_audit_log", "审计事件（24h）", "26")])
    left = box(stack(section("审批与风险联动"), row("审批中心", SP, link("打开审批中心　›")),
                     '<div class="note">核对变更对象、审批结果和目标环境，确认后再执行变更。</div>'))
    right = box(stack(section("全局窗口与冻结"), row("变更冻结", SP, tag("未冻结")),
                      row("执行许可", SP, tag("允许执行")), row(btn("开启冻结", "destructive"), btn("进入拓扑编排"))))
    records = [("16:08", "顾南", "节点健康检查", tag("成功")), ("15:24","林遥","解除冻结",tag("成功")),
               ("15:12","林遥","开启冻结",tag("成功"))]
    return page("变更治理", top + f'<div class="cols">{left}{right}</div>' +
                table("时间 操作人 操作 结果", records, "最近治理操作"), btn("节点诊断") + btn("刷新", "primary", "action_refresh"))


PAGES = dict(ops=overview, actions=actions, diagnostics=diagnostics, governance=governance)
