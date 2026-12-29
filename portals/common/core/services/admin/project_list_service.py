"""Project-list projection and read-only onboarding choices."""

from pathlib import Path

from data.builds import load_jenkins_instances
from data.platforms import get_platforms_for_project, PLATFORM_CATALOG
from models.data import can_edit_project
from repositories.admin import projects_repo, versions_repo
from repositories.admin.project_list_repo import production_orders
from services.admin.project_misc_service import list_projects_for_user
from services.release.env_registry import get_project_env_defs


def project_cards(username: str) -> dict:
    result = list_projects_for_user(username, "all")
    live = production_orders()
    for item in result["projects"]:
        pid = item["id"]
        item["can_edit"] = bool(can_edit_project(pid, username))
        item["platforms"] = [p["name"].removesuffix(" (64-bit)") for p in get_platforms_for_project(pid)]
        latest = max(
            versions_repo.list_versions(pid),
            key=lambda v: v.get("updated_at") or v.get("created_at") or "",
            default={},
        )
        order = item.get("latest_release") or {}
        version_time = latest.get("updated_at") or latest.get("created_at") or ""
        order_time = order.get("updated_at") or ""
        item["updated_at"] = max(item["updated_at"], version_time, order_time)
        item["latest_version"] = (
            (latest if version_time > order_time else order).get("version_name")
            or latest.get("version_name") or order.get("version_name") or item["prod_version"]
        )
        item["production_live"] = order.get("release_order_id") in live
    return result


def build_targets() -> list[dict]:
    """Only expose instance labels and configured job names; never sync Jenkins."""
    choices = []
    for row in load_jenkins_instances():
        if not row.get("id") or row.get("status") != "running":
            continue
        jobs = set()
        home = row.get("jenkins_home")
        if home:
            jobs.update(p.parent.name for p in (Path(home) / "jobs").glob("*/config.xml"))
        for job in row.get("jobs") or []:
            name = job.get("name") if isinstance(job, dict) else job
            if isinstance(name, str) and name.strip():
                jobs.add(name.strip())
        choices.append({
            "id": str(row["id"]), "name": row.get("name") or row.get("task_name") or str(row["id"]),
            "port": row.get("port"), "jobs": sorted(j for j in jobs if not j.isdigit()),
        })
    return choices


def wizard_catalog(can_build: bool) -> dict:
    return {
        "channels": [{"id": c["id"], "name": c.get("name") or c["id"]}
                     for c in projects_repo.list_channels() if c.get("id") and c.get("enabled", True)],
        "platforms": [{"id": p["id"], "name": p["name"]} for p in PLATFORM_CATALOG],
        "environments": [e["env_key"] for e in get_project_env_defs("") if e["enabled"]],
        "instances": build_targets() if can_build else [],
        "can_build": can_build,
    }
