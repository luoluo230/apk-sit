"""Present the authorized navigation for the workstation pilots."""
from urllib.parse import quote, urlencode

from services.authz import can_access_module
from services.baas.project_nav_policy import filter_shell_groups
from services.company_profile import get_company_profile
from services.ops.platform_nav import GLOBAL_PAGES, PROJECT_PAGES, platform_crumbs, platform_sections
from services.ops.shell_nav import _project_groups, _studio

PILOTS = {"home", "projects", "versions", "baas-gm", "casual-services"}
LABELS = {
    "message-center": "消息中心", "site-config": "站点外观", "project-home": "项目概览",
    "release-orders": "发布单", "casual-services": "休闲服务", "baas-gm": "GM 管理",
}
MODULES = {"message-center": "notifications", "users": "user_management", "projects": "projects"}


def workstation_context(project, env, page, path, project_name="", members_tab=False):
    platform = page in GLOBAL_PAGES or (project and page in PROJECT_PAGES)
    if not platform and page not in PILOTS and not (page == "release-orders" and "/release-orders/" in path and not path.endswith(("/start", "/edit"))):
        return {}
    groups = _studio(page, path)
    if project:
        groups += _project_groups(project, env, page, path)
        groups = filter_shell_groups(groups, project)
    items = {
        item["id"]: {**item, "label": LABELS.get(item["id"], item["label"])}
        for group in groups for item in group["items"]
        if item["id"] not in MODULES or can_access_module(MODULES[item["id"]])
    }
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

    section("工作空间", ("home", "projects", "message-center"))
    if platform:
        platform_sections(items, section, project, env, page, members_tab)
    elif not project:
        section("工作室管理", ("users", "jenkins", "site-config"))
    else:
        section("项目交付", ("project-home", "versions", "builds", "release-orders", "download-center"))
        if "baas-gm" in items:
            section("运行与运维 · BaaS", ("casual-services", "baas-gm", "audit-log"))
        elif "agent-control" in items:
            items["topology"] = {
                "id": "topology", "label": "拓扑编排", "icon": "nav_topology", "active": False,
                "href": f"/admin/projects/{quote(project, safe='')}/topologies?{urlencode({'env_key': env})}",
            }
            section("运行与运维 · Topology", ("server-management", "topology", "audit-log"))
        else:
            section("运行与运维", ("audit-log",))
    return {
        "workstation": True,
        "platform_nav": bool(platform),
        "platform_crumbs": platform_crumbs(sections, project_name if project else "") if platform else [],
        "workspace_name": get_company_profile()["company_name"],
        "workspace_groups": sections,
        "workspace_more": list(items.values()),
    }
