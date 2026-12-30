"""Task API service."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import date, datetime
from typing import Any, Dict, Tuple

from data.notifications import add_notification
from data.settings import set_task_plan
from repositories.admin import tasks_repo
from services.release.env_registry import get_project_env_defs, list_project_env_keys

TASK_STATUSES = [
    ("abandoned", "已作废"),
    ("not_started", "尚未开始"),
    ("in_progress", "进行中"),
    ("pending_review", "待验收"),
    ("review_passed", "验收通过"),
    ("review_failed", "验收未通过"),
    ("done", "已完成"),
]


def participants(project):
    users = [*(project.get("editors") or []), project.get("created_by")]
    return list(dict.fromkeys(user for user in users if user))


def _notify(project_id, task, actor, recipients, kind="task_assign"):
    allowed = participants(tasks_repo.get_project(project_id) or {})
    label = "新评论" if kind == "task_comment" else "任务分配"
    for user in set(recipients) - {actor}:
        if user in allowed:
            add_notification(user, kind, f"{label} · {task['title']}",
                             link=f"/admin/projects/{project_id}/tasks?task_id={task['id']}",
                             related_id=task["id"], related_type="task")


def role_to_first_assignee(project_id, role):
    if not role:
        return ""
    project = tasks_repo.get_project(project_id) or {}
    roles = project.get("member_roles") or {}
    return next((user for user in participants(project) if roles.get(user) == role), "")


@tasks_repo.mutate
def plan_task(project_id, task_id, username, plan_type, *, rows):
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403
    task = next((t for t in rows if t.get("id") == task_id), None)
    if not task:
        return {"error": "任务不存在"}, 404
    owner = task.get("current_assignee") or role_to_first_assignee(project_id, task.get("current_role"))
    if username != owner:
        return {"error": "只能设置自己负责任务的规划"}, 403
    set_task_plan(username, project_id, task_id, plan_type)
    return {"ok": True}, 200


def _history(task):
    if task.get("flow_log"):
        return task["flow_log"]
    return [{**entry, "from_user": entry.get("from_user") or entry.get("from_role", ""),
             "to_user": entry.get("to_user") or entry.get("to_role", "")}
            for entry in task.get("flow_history") or []]


def _revision(task):
    # Fields a stale editor could overwrite. Comments and personal plans are independent.
    keys = ("id", "title", "content", "start_time", "end_time", "env_key", "urgency",
            "attachments", "status", "current_assignee", "current_role", "created_by")
    data = json.dumps([task.get(key) for key in keys], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(data.encode("utf8")).hexdigest()


def _deletion_revision(task):
    return _revision(task) + ":" + str(task.get("updated_at") or task.get("created_at") or "")


def _stale(task, data):
    return data.get("expected_revision") != _revision(task)


def _conflict():
    return {"error": "任务已变更，请刷新后核对最新内容再操作。"}, 409


def list_tasks(project_id: str, username: str) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_view(project_id, username):
        return {"error": "无权限"}, 403

    tasks = tasks_repo.list_tasks(project_id)
    proj = tasks_repo.get_project(project_id) or {}
    editors = participants(proj)
    member_roles = proj.get("member_roles") or {}
    members = [{"user": u, "role": member_roles.get(u, "其他")} for u in editors]

    can_change = tasks_repo.can_edit(project_id, username)
    now = datetime.now()
    stats = {
        "total": len(tasks),
        "abandoned": 0,
        "not_started": 0,
        "in_progress": 0,
        "pending_review": 0,
        "review_passed": 0,
        "review_failed": 0,
        "done": 0,
        "overdue": 0,
        "soon_overdue": 0,
    }
    soon_days = 3
    out = []
    environments = {row["env_key"]: row for row in get_project_env_defs(project_id)}
    for t in tasks:
        t = dict(t)
        t["revision"] = _revision(t)
        t["deletion_revision"] = _deletion_revision(t)
        if key := t.get("env_key"):
            env = environments.get(key) or {}
            t["environment_label"] = env.get("label") or key
            t["environment_inactive"] = not env.get("enabled")
        try:
            u = int(t.get("urgency", 1))
            t["urgency"] = max(1, min(5, u))
        except (TypeError, ValueError):
            t["urgency"] = 1
        if not t.get("current_assignee") and t.get("current_role"):
            t["current_assignee"] = role_to_first_assignee(project_id, t.get("current_role"))
        t["can_delete"] = can_change and t.get("created_by") == username
        cur = t.get("current_assignee")
        t["can_edit"] = can_change and username in editors
        t["can_edit_status_assignee"] = can_change and (t.get("created_by") == username or cur == username)
        t["can_handoff"] = can_change and cur == username
        t["flow_log"] = _history(t)
        out.append(t)

        s = t.get("status", "open")
        if s in stats:
            stats[s] += 1
        else:
            stats["in_progress"] += 1
        t["deadline_state"] = "closed" if s in ("done", "abandoned") else "normal"
        et = t.get("end_time")
        if et and s not in ("done", "abandoned"):
            try:
                dt = datetime.strptime(et[:10], "%Y-%m-%d")
                days = (dt.date() - now.date()).days
                if days < 0:
                    t["deadline_state"] = "overdue"
                    stats["overdue"] += 1
                elif days <= soon_days:
                    t["deadline_state"] = "soon"
                    stats["soon_overdue"] += 1
            except Exception:
                pass

    return {"tasks": out, "can_create": can_change, "my_username": username, "participants": members, "stats": stats}, 200


def _task_schedule(project_id, data, previous=None):
    previous = previous or {}
    fields = {}
    if "env_key" in data:
        key = data["env_key"]
        if not isinstance(key, str) or (key and key not in list_project_env_keys(project_id)):
            raise ValueError("任务环境不存在或未启用，请重新选择")
        fields["env_key"] = key
    if "start_time" in data or "end_time" in data:
        for name in ("start_time", "end_time"):
            if name not in data:
                continue
            value = data[name]
            try:
                if not isinstance(value, str) or (value and date.fromisoformat(value).isoformat() != value):
                    raise ValueError
            except ValueError:
                raise ValueError("请填写有效日期，格式为 YYYY-MM-DD") from None
            fields[name] = value
        start = fields.get("start_time", previous.get("start_time") or "")
        end = fields.get("end_time", previous.get("end_time") or "")
        if start and end and start[:10] > end[:10]:
            raise ValueError("完成日期不能早于开始日期")
    return fields


@tasks_repo.mutate
def create_task(project_id: str, username: str, data: Dict[str, Any], *, rows) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    title = (data.get("title") or "").strip()
    assign_to_user = (data.get("assign_to_user") or "").strip()
    if not title:
        return {"error": "任务名称不能为空"}, 400

    proj = tasks_repo.get_project(project_id) or {}
    editors = participants(proj)
    if assign_to_user and assign_to_user != username and assign_to_user not in editors:
        return {"error": "流转对象必须是项目参与人"}, 400
    if not assign_to_user and editors:
        assign_to_user = editors[0]
    elif not assign_to_user:
        assign_to_user = username

    now_iso = datetime.now().isoformat()
    task_id = secrets.token_hex(8)
    attachments = data.get("attachments")
    if not isinstance(attachments, list):
        attachments = []
    attachments = [{"name": str(a.get("name", "")), "url": str(a.get("url", ""))} for a in attachments if isinstance(a, dict) and a.get("url")]

    try:
        urgency = int(data.get("urgency", 1))
    except (ValueError, TypeError):
        return {"error": "紧急程度无效"}, 400
    if urgency < 1 or urgency > 5:
        urgency = 1

    try:
        schedule = _task_schedule(project_id, data)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    task = {
        "id": task_id,
        "title": title,
        "content": (data.get("content") or "").strip(),
        "start_time": "",
        "end_time": "",
        **schedule,
        "created_by": username,
        "created_at": now_iso,
        "current_assignee": assign_to_user,
        "status": "not_started",
        "urgency": urgency,
        "flow_log": [{"from_user": username, "to_user": assign_to_user, "status": "not_started", "at": now_iso, "by": username}],
        "comments": [],
        "attachments": attachments,
    }

    rows.append(task)
    _notify(project_id, task, username, [assign_to_user])
    tasks_repo.audit("create_task", "%s %s" % (project_id, task_id))
    return {"success": True, "task_id": task_id}, 200


@tasks_repo.mutate
def handoff_task(project_id: str, task_id: str, username: str, data: Dict[str, Any], *, rows) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    task = next((t for t in rows if t.get("id") == task_id), None)
    if not task:
        return {"error": "任务不存在"}, 404
    cur = task.get("current_assignee") or role_to_first_assignee(project_id, task.get("current_role"))
    if cur != username:
        return {"error": "只能流转当前分配给自己的任务"}, 403

    if _stale(task, data):
        return _conflict()
    to_user = (data.get("passed_to_user") or "").strip()
    proj = tasks_repo.get_project(project_id) or {}
    editors = participants(proj)
    if to_user == username:
        return {"error": "请选择其他参与人"}, 400
    if to_user not in editors:
        return {"error": "流转对象必须是项目参与人"}, 400

    now_iso = datetime.now().isoformat()
    task["flow_log"] = _history(task)
    task["flow_log"].append({"from_user": username, "to_user": to_user, "status": task.get("status", ""), "at": now_iso, "by": username})
    task["current_assignee"] = to_user
    task["updated_at"] = now_iso
    _notify(project_id, task, username, [to_user])
    tasks_repo.audit("task_handoff", "%s %s -> %s" % (project_id, task_id, to_user))
    return {"success": True}, 200


@tasks_repo.mutate
def update_task_status(project_id: str, task_id: str, username: str, data: Dict[str, Any], *, rows) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    task = next((t for t in rows if t.get("id") == task_id), None)
    if not task:
        return {"error": "任务不存在"}, 404
    cur = task.get("current_assignee") or role_to_first_assignee(project_id, task.get("current_role"))
    if cur != username:
        return {"error": "只能修改分配给自己的任务状态"}, 403

    if _stale(task, data):
        return _conflict()
    status = (data.get("status") or "").strip()
    valid = [s[0] for s in TASK_STATUSES]
    if status not in valid:
        return {"error": "无效状态"}, 400

    task["status"] = status
    task["updated_at"] = datetime.now().isoformat()
    tasks_repo.audit("task_update_status", "%s %s -> %s" % (project_id, task_id, status))
    return {"success": True}, 200


@tasks_repo.mutate
def comment_task(project_id: str, task_id: str, username: str, data: Dict[str, Any], *, rows) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    proj = tasks_repo.get_project(project_id) or {}
    editors = participants(proj)
    if username not in editors:
        return {"error": "仅项目参与人可评论"}, 403

    content = (data.get("content") or "").strip()
    if not content:
        return {"error": "评论内容不能为空"}, 400

    task = next((t for t in rows if t.get("id") == task_id), None)
    if not task:
        return {"error": "任务不存在"}, 404

    now_iso = datetime.now().isoformat()
    task["updated_at"] = now_iso
    task["comments"] = task.get("comments") or []
    task["comments"].append({"user": username, "content": content, "at": now_iso})
    _notify(project_id, task, username, [task.get("created_by"), task.get("current_assignee")], "task_comment")
    tasks_repo.audit("task_comment", f"{project_id} {task_id}")
    return {"success": True, "user": username, "at": now_iso}, 200


@tasks_repo.mutate
def update_task(project_id: str, task_id: str, username: str, data: Dict[str, Any], *, rows) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    proj = tasks_repo.get_project(project_id) or {}
    editors = participants(proj)
    if username not in editors:
        return {"error": "仅项目参与人可编辑任务"}, 403

    task = next((t for t in rows if t.get("id") == task_id), None)
    if not task:
        return {"error": "任务不存在"}, 404

    cur = task.get("current_assignee") or role_to_first_assignee(project_id, task.get("current_role"))
    can_edit_status_assignee = task.get("created_by") == username or cur == username

    if not can_edit_status_assignee and any(key in data for key in ("status", "current_assignee")):
        return {"error": "无权修改状态或负责人"}, 403
    if _stale(task, data):
        return _conflict()
    if data.get("title") is not None:
        task["title"] = (data.get("title") or "").strip()
        if not task["title"]:
            return {"error": "任务名称不能为空"}, 400
    if data.get("content") is not None:
        task["content"] = (data.get("content") or "").strip()
    try:
        task.update(_task_schedule(project_id, data, task))
    except ValueError as exc:
        return {"error": str(exc)}, 400
    if data.get("urgency") is not None:
        try:
            u = int(data.get("urgency", 1))
        except (ValueError, TypeError):
            return {"error": "紧急程度无效"}, 400
        task["urgency"] = max(1, min(5, u))
    elif "urgency" not in task:
        task["urgency"] = 1
    if isinstance(data.get("attachments"), list):
        task["attachments"] = [{"name": str(a.get("name", "")), "url": str(a.get("url", ""))} for a in data["attachments"] if isinstance(a, dict) and a.get("url")]

    if can_edit_status_assignee:
        if data.get("status") is not None:
            s = (data.get("status") or "").strip()
            if s not in dict(TASK_STATUSES):
                return {"error": "无效状态"}, 400
            task["status"] = s
        if data.get("current_assignee") is not None:
            to_user = (data.get("current_assignee") or "").strip()
            if to_user != task.get("current_assignee"):
                if to_user not in editors:
                    return {"error": "流转对象必须是项目参与人"}, 400
                task["flow_log"] = _history(task)
                task["flow_log"].append({"from_user": task.get("current_assignee") or username, "to_user": to_user, "status": task.get("status", ""), "at": datetime.now().isoformat(), "by": username})
                task["current_assignee"] = to_user
                _notify(project_id, task, username, [to_user])

    task["updated_at"] = datetime.now().isoformat()
    tasks_repo.audit("task_update", "%s %s" % (project_id, task_id))
    return {"success": True}, 200


@tasks_repo.mutate
def delete_task(project_id: str, task_id: str, username: str, *, rows, expected_revision) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    task = next((t for t in rows if t.get("id") == task_id), None)
    if not task:
        return {"error": "任务不存在"}, 404
    if task.get("created_by") != username:
        return {"error": "仅创建者可删除任务"}, 403

    if expected_revision != _deletion_revision(task):
        return _conflict()
    rows.remove(task)
    tasks_repo.audit("task_delete", "%s %s" % (project_id, task_id))
    return {"success": True}, 200


@tasks_repo.mutate
def batch_delete_tasks(project_id: str, username: str, data: Dict[str, Any], *, rows) -> Tuple[Dict[str, Any], int]:
    if not tasks_repo.has_project(project_id) or not tasks_repo.can_edit(project_id, username):
        return {"error": "无权限"}, 403

    selected = data.get("task_ids") if isinstance(data, dict) else None
    if not isinstance(selected, list) or not all(isinstance(i, str) and i for i in selected):
        return {"error": "任务编号格式无效"}, 400
    ids = list(dict.fromkeys(selected))
    if not ids:
        return {"error": "未选择任务"}, 400

    kept = [t for t in rows if t.get("id") not in ids or t.get("created_by") != username]
    removed = [t for t in rows if t.get("id") in ids and t.get("created_by") == username]
    if len(removed) < len(ids):
        return {"error": "只能删除自己创建的任务，部分任务无法删除"}, 403

    versions = data.get("expected_revisions")
    if not isinstance(versions, dict) or any(versions.get(t["id"]) != _deletion_revision(t) for t in removed):
        return _conflict()
    rows[:] = kept
    tasks_repo.audit("task_batch_delete", "%s %s" % (project_id, ",".join(ids)))
    return {"success": True}, 200
