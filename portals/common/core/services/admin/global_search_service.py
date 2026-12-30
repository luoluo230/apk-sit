# -*- coding: utf-8 -*-
"""Admin global search aggregation."""

from __future__ import annotations

from heapq import nlargest
from itertools import islice
from typing import Any, Dict, List
from urllib.parse import quote, urlencode

from flask import has_request_context, session
from repositories import release_orders
from repositories.admin import users_repo
from repositories.registry.accessors import list_all_project_versions
from services.authz import module_allowed
from services.release.storage import _decode

from services.admin.knowledge import visible_docs
from repositories.admin.tasks_repo import all_tasks
from models.data import can_view_project, projects_db


def _orders(query, visible):
    for row in release_orders.search_candidates(visible):
        fields = [str(row[key] or "") for key in ("release_order_id", "version_name", "version_code", "status")]
        if query not in " ".join(fields).lower():
            reason = _decode(row["payload"]).get("release_reason_type")
            if query not in str(reason or "").lower():
                continue
        yield row


def _order_results(query, visible):
    ids = sorted(visible)
    batches = (ids[i:i + 400] for i in range(0, len(ids), 400))
    matches = (row for batch in batches for row in islice(_orders(query, batch), 20))
    rows = nlargest(20, matches,
                    key=lambda row: (str(row["updated_at"] or ""), row["release_order_id"]))
    for row in rows:
        pid, oid = row["project_id"], row["release_order_id"]
        yield {
            "id": oid, "project_id": pid,
            "title": "%s (%s)" % (row["version_name"] or oid, row["version_code"] or "-"),
            "category": "release_order",
            "link": "/admin/projects/%s/release-orders/%s" % (quote(pid, safe=""), quote(oid, safe="")),
        }


def _version_link(pid, version):
    params = {"env_key": version.get("env_key") or "development",
              "channel_id": version.get("channel_id") or version.get("channel"),
              "platform": version.get("platform"), "version_id": version.get("id")}
    query = urlencode({key: value for key, value in params.items() if value})
    return "/admin/projects/%s/versions?%s" % (quote(pid, safe=""), query)


def search_admin_content(query: str, username: str) -> Dict[str, List[Dict[str, Any]]]:
    """Search projects, tasks, users, release orders, versions, and docs."""
    q = str(query or "").strip()[:80]
    results: Dict[str, List[Dict[str, Any]]] = {
        "projects": [],
        "tasks": [],
        "users": [],
        "release_orders": [],
        "versions": [],
        "docs": [],
    }
    if not q:
        return results

    if has_request_context() and session.get("user") != username:
        return results
    actor = users_repo.get_user(username)
    if not actor or actor.get("disabled"):
        return results
    ql = q.lower()
    visible = {}
    if module_allowed(actor, "projects"):
        visible = {pid: project for pid, project in projects_db.items() if can_view_project(pid, username)}
    for pid, project in visible.items():
        if (
            ql in (pid or "").lower()
            or ql in (project.get("name") or "").lower()
            or ql in (project.get("name_en") or "").lower()
            or ql in (project.get("intro") or "").lower()
        ):
            results["projects"].append(
                {
                    "id": pid,
                    "name": project.get("name", pid),
                    "title": project.get("name", pid),
                    "category": "project",
                    "link": "/admin/projects/%s/overview" % quote(pid, safe=""),
                }
            )

    for pid, tasks in (all_tasks() if visible else {}).items():
        if pid not in visible:
            continue
        for task in tasks or []:
            if ql in (task.get("title") or "").lower() or ql in (task.get("content") or "").lower():
                results["tasks"].append(
                    {
                        "id": task.get("id"),
                        "project_id": pid,
                        "title": (task.get("title") or "")[:60],
                        "category": "task",
                        "link": "/admin/projects/%s/tasks?task_id=%s" % (quote(pid, safe=""), quote(task.get("id", ""), safe="")),
                    }
                )

    if module_allowed(actor, "user_management"):
        for uname in users_repo.list_users():
            if ql in (uname or "").lower():
                results["users"].append(
                    {
                        "id": uname,
                        "title": uname,
                        "category": "user",
                        "link": "/admin/users?" + urlencode({"username": uname}),
                    }
                )

    if visible:
        results["release_orders"] = list(_order_results(ql, visible))
    for pid, versions in (list_all_project_versions() if visible else {}).items():
        if pid not in visible:
            continue
        for ver in versions or []:
            if not isinstance(ver, dict):
                continue
            hay = " ".join(
                [
                    str(ver.get("id") or ""),
                    str(ver.get("version_name") or ""),
                    str(ver.get("version_code") or ""),
                    str(ver.get("channel_id") or ver.get("channel") or ""),
                    str(ver.get("platform") or ""),
                ]
            ).lower()
            if ql not in hay:
                continue
            vid = str(ver.get("id") or "")
            results["versions"].append(
                {
                    "id": vid,
                    "project_id": pid,
                    "title": "%s / %s" % (ver.get("version_name") or vid, ver.get("version_code") or "-"),
                    "category": "version",
                    "link": _version_link(pid, ver),
                }
            )
            if len(results["versions"]) >= 20:
                break
        if len(results["versions"]) >= 20:
            break

    for doc in visible_docs():
        hay = " ".join(str(doc.get(k) or "") for k in
                       ("id", "title", "summary", "description", "module", "category"))
        if ql not in hay.lower():
            continue
        did = str(doc["id"])
        results["docs"].append({"id": did, "title": str(doc.get("title") or did)[:60],
                                "category": "doc", "link": "/docs/" + quote(did, safe="")})
        if len(results["docs"]) >= 20:
            break
    return results


def flatten_search_hits(results: Dict[str, List[Dict[str, Any]]], *, limit: int = 12) -> List[Dict[str, Any]]:
    """Merge category buckets into a single ranked list for typeahead."""
    order = ("projects", "release_orders", "versions", "docs", "tasks", "users")
    hits: List[Dict[str, Any]] = []
    for bucket in order:
        for item in results.get(bucket) or []:
            if len(hits) >= limit:
                return hits
            hits.append(dict(item))
    return hits
