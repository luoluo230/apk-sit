"""Present the authorized navigation for the developer portal."""
from urllib.parse import quote, urlencode

from services.authz import can_access_module
from services.baas.project_nav_policy import filter_shell_groups
from services.company_profile import get_company_profile
from services.ops.platform_nav import GLOBAL_PAGES, PROJECT_PAGES, STUDIO_TOOLS, platform_crumbs, platform_sections
from services.ops.shell_nav import _project_groups, _studio

PROJECT_CONTEXT = {"agent-detail": "agent-control", "agent-device-local": "agent-control",
                   "environment-runtime": "project-home"}
LABELS = {
    "message-center": "消息中心", "site-config": "站点外观", "project-home": "项目概览",
    "release-orders": "发布单", "casual-services": "休闲服务", "baas-gm": "GM 管理",
}
MODULES = {"message-center": "notifications", "users": "user_management", "projects": "projects"}


def workstation_context(project, env, page, path, project_name="", members_tab=False):
    platform = page in GLOBAL_PAGES or (project and page in PROJECT_PAGES)
    current = PROJECT_CONTEXT.get(page, page)
    groups = _studio(page, path)
    if project:
        groups += _project_groups(project, env, page, path)
        groups = filter_shell_groups(groups, project)
    items = {
        item["id"]: {**item, "label": LABELS.get(item["id"], item["label"])}
        for group in groups for item in group["items"]
        if item["id"] not in MODULES or can_access_module(MODULES[item["id"]])
    }
    if page in STUDIO_TOOLS:
        label, href, icon = STUDIO_TOOLS[page]
        items[page] = dict(id=page, label=label, href=href, icon=icon, active=True)
    if current in items:
        for key, item in items.items():
            item["active"] = key == current
    if "jenkins" in items:
        items["jenkins"]["icon"] = "nav_agent_server"
    if "release-orders" in items:
        items["release-orders"]["icon"] = "nav_release_order"
    if "casual-services" in items:
        items["casual-services"]["icon"] = "nav_environment"
    sections = []

    def section(title, keys):
        links = [items.pop(key) for key in keys if key in items]
        if links:
            sections.append({"label": title, "items": links})

    section("工作空间", ("home", "projects", "message-center", "workspace", "search"))
    if platform:
        platform_sections(items, section, project, env, page, members_tab)
    elif not project:
        section("工作室管理", ("users", "rbac", "jenkins", "infra-nodes", "site-config", "products", "api-docs"))
    else:
        delivery = ["project-home", "versions", "builds", "release-orders", "download-center"]
        if page in {"release-console", "release-hub", "builds", "download-center", "release-orders"}:
            delivery[3:3] = ["release-console", "release-hub"]
        section("项目交付", delivery)
        if current in {"test-devices", "project-channels", "project-docs"}:
            section("项目配置", ("project-channels", "test-devices", "project-docs"))
        if "baas-gm" in items:
            section("运行与运维 · BaaS", ("casual-services", "baas-gm", "audit-log"))
        elif "agent-control" in items:
            items["topology"] = {
                "id": "topology", "label": "拓扑编排", "icon": "nav_topology", "active": False,
                "href": f"/admin/projects/{quote(project, safe='')}/topologies?{urlencode({'env_key': env})}",
            }
            section("运行与运维 · Topology", ("server-management", "agent-control", "topology", "audit-log"))
        else:
            section("运行与运维", ("audit-log",))
    return {
        "show_environment": bool(project and page not in {"versions", "baas-gm", "casual-services"}),
        "platform_crumbs": platform_crumbs(sections, project_name if project else "") if platform or page in STUDIO_TOOLS else [],
        "workspace_name": get_company_profile()["company_name"],
        "workspace_groups": sections,
        "workspace_more": list(items.values()),
    }
