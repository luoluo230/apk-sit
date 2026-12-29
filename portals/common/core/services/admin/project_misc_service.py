"""Project-side helper services (list/query/upload/file serve)."""

from __future__ import annotations

import os
import re
import secrets
from typing import Any, Dict, List, Optional, Tuple

from config import DATA_DIR
from models.data import (
    can_view_project,
    normalize_public_url,
    projects_db,
)
from repositories.admin import users_repo, tasks_repo


PROJECT_PHASES = [
    ("kickoff", "立项/预研"),
    ("prototype", "原型/白盒"),
    ("preprod", "预生产/绿光"),
    ("production", "正式开发"),
    ("alpha", "Alpha"),
    ("beta", "Beta"),
    ("polish", "调优/收尾"),
    ("launch", "上线/运营"),
    ("maintenance", "维护"),
]

PROJECT_ICONS_DIR = os.path.join(DATA_DIR, "project_icons")
TASK_UPLOADS_DIR = os.path.join(DATA_DIR, "task_uploads")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp")


def upload_project_icon(file_storage: Any) -> Tuple[Dict[str, Any], int]:
    if not file_storage or not getattr(file_storage, "filename", ""):
        return {"error": "未选择文件"}, 400
    ext = os.path.splitext(file_storage.filename)[1].lower()
    if ext not in IMAGE_EXTS:
        return {"error": "仅支持图片格式：png, jpg, gif, webp"}, 400
    from PIL import Image

    try:
        with Image.open(file_storage.stream) as image:
            if image.format != Image.registered_extensions().get(ext):
                return {"error": "图片内容与扩展名不匹配，请重新选择"}, 400
            image.verify()
        file_storage.stream.seek(0)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return {"error": "无法读取图片，请选择完整的图片文件"}, 400
    name = f"{secrets.token_hex(16)}{ext}"
    path = os.path.join(PROJECT_ICONS_DIR, name)
    try:
        os.makedirs(PROJECT_ICONS_DIR, exist_ok=True)
        file_storage.save(path)
    except OSError:
        return {"error": "图标保存失败，请稍后重试"}, 500
    return {"url": f"/admin/projects/icon/{name}"}, 200


def validate_icon_filename(filename: str) -> str | None:
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        return None
    path = os.path.join(PROJECT_ICONS_DIR, filename)
    if not os.path.isdir(PROJECT_ICONS_DIR):
        return None
    if not os.path.isfile(path) or not os.path.abspath(path).startswith(os.path.abspath(PROJECT_ICONS_DIR)):
        return None
    return filename


def upload_task_file(project_id: str, username: str, file_storage: Any) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403
    if not file_storage or not getattr(file_storage, "filename", ""):
        return {"error": "未选择文件"}, 400
    safe_name = re.sub(r"[^\w\-.]", "", os.path.basename(file_storage.filename))[:80] or "file"
    safe_name = re.sub(r"[.]{2,}", ".", safe_name).strip(".") or "file"
    name = f"{project_id}_{secrets.token_hex(4)}_{safe_name}"
    subdir = os.path.join(TASK_UPLOADS_DIR, project_id)
    os.makedirs(subdir, exist_ok=True)
    path = os.path.join(subdir, name)
    try:
        file_storage.save(path)
    except Exception as exc:
        return {"error": f"保存失败: {str(exc)}"}, 500
    return {"url": f"/admin/projects/{project_id}/tasks/file/{name}", "name": safe_name}, 200


def validate_task_file(project_id: str, filename: str, username: str) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_view(project_id, username):
        return {"error": "无权限"}, 403
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        return {"error": "not_found"}, 404
    subdir = os.path.join(TASK_UPLOADS_DIR, project_id)
    path = os.path.join(subdir, filename)
    if not os.path.isfile(path) or not os.path.abspath(path).startswith(os.path.abspath(subdir)):
        return {"error": "not_found"}, 404
    is_image = filename.lower().endswith(IMAGE_EXTS)
    download_name = filename.removeprefix(project_id + "_").partition("_")[2] or filename
    return {"subdir": subdir, "filename": filename, "is_image": is_image, "download_name": download_name}, 200


def project_user_options() -> Dict[str, Any]:
    users = []
    for uid, user in users_repo.list_users().items():
        if user.get("role") in ("super_admin", "admin"):
            continue
        if user.get("disabled"):
            continue
        users.append({"id": uid})
    return {"users": users}


def validate_username(username: str) -> Dict[str, Any]:
    user = (username or "").strip()
    if not user:
        return {"exists": False}
    known = users_repo.list_users()
    if user not in known:
        return {"exists": False}
    if known[user].get("disabled"):
        return {"exists": False, "disabled": True}
    return {"exists": True, "username": user}


def _release_status_label(status: str) -> str:
    mapping = {
        "verified": "成功",
        "published": "成功",
        "precheck_failed": "失败",
        "publish_failed": "失败",
        "verify_failed": "失败",
        "cancelled": "失败",
        "verifying": "部分成功",
        "publishing": "部分成功",
        "building": "部分成功",
        "prechecking": "部分成功",
        "artifacts_ready": "部分成功",
        "awaiting_approval": "待审批",
        "ready": "待发布",
        "approved": "待发布",
        "draft": "草稿",
        "rolled_back": "已回滚",
    }
    key = str(status or "").strip().lower()
    if key in mapping:
        return mapping[key]
    raw = str(status or "").strip()
    if raw and not all(ch.isascii() and (ch.isalnum() or ch == "_") for ch in raw):
        return raw
    return raw.replace("_", " ") if raw else "--"


def _published_scope_versions() -> Dict[str, str]:
    """Published bundle version by scope. One table read for the whole list."""
    from services.release.storage import load_bundles

    versions: Dict[str, str] = {}
    gate: Dict[str, str] = {}
    for row in load_bundles():
        if str(row.get("publish_status") or "").strip() != "published":
            continue
        scope_id = str(row.get("scope_id") or "").strip()
        if not scope_id:
            continue
        client = row.get("client") if isinstance(row.get("client"), dict) else {}
        version = str(client.get("version_name") or row.get("version_name") or "").strip()
        bundle_id = str(row.get("bundle_id") or "")
        order_id = str(row.get("release_order_id") or "")
        is_gate = bundle_id.startswith("rb-gate-") or order_id.startswith("ro-gate-") or bool(row.get("is_gate_fixture"))
        if is_gate:
            gate.setdefault(scope_id, version)
            continue
        versions.setdefault(scope_id, version)
    for scope_id, version in gate.items():
        versions.setdefault(scope_id, version)
    return versions


def _package_totals() -> Tuple[Dict[str, int], Dict[str, int]]:
    from data.downloads import download_stats
    from data.packages import extract_project_name, iter_package_files

    apk: Dict[str, int] = {}
    downloads: Dict[str, int] = {}
    for filename, _ in iter_package_files():
        project_id = extract_project_name(filename)
        apk[project_id] = apk.get(project_id, 0) + 1
        downloads[project_id] = downloads.get(project_id, 0) + int(
            download_stats.get(filename, download_stats.get(os.path.basename(filename), 0)) or 0
        )
    return apk, downloads


def _list_card_indexes() -> Dict[str, Any]:
    from services.release.order_crud import list_release_order_heads

    orders: Dict[str, List[Dict[str, str]]] = {}
    for row in list_release_order_heads():
        orders.setdefault(row["project_id"], []).append(row)
    apk, downloads = _package_totals()
    return {"orders": orders, "versions": _published_scope_versions(), "apk": apk, "downloads": downloads}


def _scope_version(versions: Dict[str, str], project_id: str, env_key: str, channel_id: str, platform: str) -> Optional[str]:
    from services.release.scope_ids import build_scope_id, project_slug

    slug = project_slug(project_id)
    scope_id = build_scope_id(slug, env_key, channel_id, platform)
    if scope_id in versions:
        return versions[scope_id]
    if str(platform or "").strip().lower() in {"android", "ios"}:
        legacy = build_scope_id(slug, env_key, channel_id)
        if legacy in versions:
            return versions[legacy]
    return None


def _project_card_summary(project_id: str, item: Dict[str, Any], indexes: Dict[str, Any]) -> Dict[str, Any]:
    """Aggregate delivery metrics for the project list card grid."""
    status = str(item.get("status") or "active").strip().lower()
    editors = item.get("editors") or []
    owner = str(item.get("created_by") or (editors[0] if editors else "")).strip()
    updated_at = str(item.get("updated_at") or item.get("created_at") or "").strip()
    if status == "archived":
        return {
            "owner": owner,
            "updated_at": updated_at,
            "card_status": "archived",
            "card_status_label": "已归档",
            "env_health_pct": None,
            "prod_version": None,
            "pending_approval": 0,
            "blocker_count": 0,
            "latest_release": None,
            "health_state": "archived",
        }

    from data.delivery_scope import get_channels_for_env, get_platform_defs_for_env
    from services.release.env_registry import list_project_env_keys, normalize_release_env_key

    env_keys = list_project_env_keys(project_id)
    primary_env = next(
        (key for key in env_keys if normalize_release_env_key(key, project_id=project_id) == "production"),
        env_keys[0] if env_keys else "production",
    )
    orders = indexes["orders"].get(project_id) or []
    pending = sum(1 for row in orders if row.get("status") == "awaiting_approval")
    failed = sum(1 for row in orders if row.get("status") in {"precheck_failed", "publish_failed", "verify_failed"})
    latest_order = orders[0] if orders else None
    versions = indexes["versions"]

    total_lines = 0
    configured_lines = 0
    prod_version = ""
    for env_key in env_keys:
        channels = get_channels_for_env(project_id, env_key)
        platforms = get_platform_defs_for_env(project_id, env_key)
        for channel in channels:
            channel_id = str(channel.get("id") or "").strip()
            for platform in platforms:
                total_lines += 1
                version = _scope_version(versions, project_id, env_key, channel_id, str(platform.get("value") or ""))
                if version is None:
                    continue
                configured_lines += 1
                if env_key == primary_env and version:
                    prod_version = version

    blockers = total_lines - configured_lines
    health_pct = round(100.0 * configured_lines / total_lines, 1) if total_lines else 0.0
    if failed or blockers > 0:
        card_status = "blocked"
        card_status_label = "阻塞中"
        health_state = "blocked"
    elif pending > 0:
        card_status = "warning"
        card_status_label = "风险中"
        health_state = "warning"
    else:
        card_status = "running"
        card_status_label = "运行中"
        health_state = "healthy"

    latest_release = None
    if latest_order:
        rel_status = str(latest_order.get("status") or "").strip().lower()
        latest_release = {
            "release_order_id": str(latest_order.get("release_order_id") or "").strip(),
            "version_name": str(latest_order.get("version_name") or "").strip(),
            "updated_at": str(latest_order.get("updated_at") or latest_order.get("created_at") or "").strip(),
            "status": rel_status,
            "status_label": _release_status_label(rel_status),
        }

    return {
        "owner": owner,
        "updated_at": updated_at,
        "card_status": card_status,
        "card_status_label": card_status_label,
        "env_health_pct": health_pct,
        "prod_version": prod_version or None,
        "pending_approval": pending,
        "blocker_count": blockers + failed,
        "latest_release": latest_release,
        "health_state": health_state,
    }


def list_projects_for_user(username: str, status_filter: str = "active") -> Dict[str, Any]:
    projects = []
    phase_map = dict(PROJECT_PHASES)
    indexes = _list_card_indexes()
    for project_id, item in projects_db.items():
        if not can_view_project(project_id, username):
            continue
        status = item.get("status", "active")
        if status_filter == "active" and status == "archived":
            continue
        if status_filter == "archived" and status != "archived":
            continue
        phase = item.get("phase", "kickoff")
        tasks = tasks_repo.list_tasks(project_id)
        projects.append(
            {
                "id": project_id,
                "name": item.get("name", project_id),
                "name_en": item.get("name_en", ""),
                "icon": item.get("icon", ""),
                "phase": phase,
                "phase_label": phase_map.get(phase, phase),
                "intro": item.get("intro", "") or item.get("description", ""),
                "created_by": item.get("created_by", ""),
                "created_at": item.get("created_at", ""),
                "task_count": len(tasks),
                "apk_count": indexes["apk"].get(project_id, 0),
                "download_count": indexes["downloads"].get(project_id, 0),
                "status": status,
                "is_template": bool(item.get("is_template")),
                "player_public_url": normalize_public_url(item.get("player_public_url")),
                "forum_public_url": normalize_public_url(item.get("forum_public_url")),
                "admin_public_url": normalize_public_url(item.get("admin_public_url")),
                "server_mode": str(item.get("server_mode") or "topology"),
                "baas_service_id": str(item.get("baas_service_id") or ""),
                **_project_card_summary(project_id, item, indexes),
            }
        )
    projects.sort(key=lambda row: (projects_db.get(row["id"]) or {}).get("order", 9999))
    return {"projects": projects}
