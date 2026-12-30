"""Platform navigation for the P7 management and project workspaces."""
from urllib.parse import quote, urlencode

from services.authz import get_visible_modules

GLOBAL_PAGES = {
    "message-center", "users", "approval-center", "audit-log", "system-settings",
    "my-tasks", "docs", "dashboard", "reports",
}
PROJECT_PAGES = {"project-settings", "project-tasks", "topology", "overview", "actions", "diagnostics", "change-governance"}
STUDIO_TOOLS = {
    "rbac": ("权限配置", "/admin/rbac", "nav_roles_member"),
    "api-docs": ("API 文档", "/admin/api-docs", "nav_doc"),
    "search": ("全局搜索", "/admin/search", "global_search"),
    "workspace": ("个人工作区", "/workspace", "nav_doc"),
    "products": ("产品管理", "/admin/products", "nav_project_overview"),
    "infra-nodes": ("基础设施节点", "/admin/infra-nodes", "nav_agent_server"),
}
STUDIO_PAGES = {"home", "projects", "jenkins", "site-config", *STUDIO_TOOLS} | GLOBAL_PAGES
STUDIO_ROUTES = {
    "/admin/api-docs": "api-docs", "/admin/search": "search",
    "/admin/approval": "approval-center", "/admin/audit-log": "audit-log",
    "/admin/settings": "system-settings", "/admin/reports": "reports", "/admin/my-tasks": "my-tasks",
}
STUDIO_ITEMS = (
    ("approval", "approval-center", "审批中心", "/admin/approval", "approval_center"),
    ("audit_log", "audit-log", "操作日志", "/admin/audit-log", "audit_log"),
    ("system_settings", "system-settings", "系统设置", "/admin/settings", "project_setting"),
    ("projects", "my-tasks", "项目任务", "/admin/my-tasks", "task"),
    ("docs", "docs", "文档中心", "/docs", "doc"),
    ("dashboard", "dashboard", "数据分析", "/dashboard", "performance"),
    ("reports", "reports", "报表中心", "/admin/reports", "build_artifact"),
)


def platform_sections(items, section, project, env, page, members_tab):
    def add(key, label, href, icon):
        items[key] = dict(id=key, label=label, href=href, icon="nav_" + icon, active=page == key)

    if not project:
        modules = {row[0] for row in get_visible_modules()}
        for module, *args in STUDIO_ITEMS:
            if module in modules:
                add(*args)
        section("平台管理", ("users", "approval-center", "audit-log", "system-settings"))
        section("协作与数据", ("my-tasks", "docs", "dashboard", "reports"))
        return

    def link(path, **params):
        return f"/admin/projects/{quote(project, safe='')}/{path}?" + urlencode(dict(env_key=env, **params))

    if "project-settings" in items:
        add("project-members", "项目成员", link("settings", tab="members"), "roles_member")
        if members_tab and page == "project-settings":
            items["project-members"]["active"] = True
            items["project-settings"]["active"] = False
    collaboration = ["project-home", "project-tasks", "project-members"]
    if page == "project-settings" and not members_tab:
        collaboration.append("project-settings")
    section("项目协作", collaboration)
    if "server-management" in items:
        add("overview", "项目运维总览", link("ops"), "performance")
    if "agent-control" in items:
        add("topology", "拓扑管理", link("topologies"), "topology")
        items["diagnostics"]["icon"] = "nav_agent_server"
    section("运行与运维", ("overview", "actions", "diagnostics", "change-governance", "topology"))


def platform_crumbs(groups, project_name):
    crumbs = [dict(label="工作台", href="/admin")]
    if project_name:
        destinations = {item["id"]: item["href"] for group in groups for item in group["items"]}
        crumbs.append(dict(label=project_name, href=destinations.get("project-home") or destinations.get("overview", "")))
    for group in groups:
        for item in group["items"]:
            if item["active"]:
                label = "项目设置" if item["id"] == "project-members" else item["label"]
                crumbs.extend([dict(label=group["label"], href=""), dict(label=label, href="")])
                return crumbs
    return crumbs
