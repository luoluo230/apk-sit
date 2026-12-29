"""Document access, filtering and transactional changes shared across portals."""
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from flask import has_request_context, session

from config import DATA_DIR
from data.projects import can_view_project
from repositories.admin import projects_repo, shared_documents, users_repo
from services.authz import can_access_module, is_super_admin_or_admin
from utils import load_json

DOCS_FILE = str(Path(DATA_DIR) / "documents.json")
UPLOADS_FILE = str(Path(DATA_DIR) / "document_uploads.json")


class InvalidDocument(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _find(rows, doc_id):
    doc = next((row for row in rows if row.get("id") == doc_id), None)
    if not doc:
        raise InvalidDocument("文档不存在", 404)
    return doc


def rights(doc, user, *, admin=None):
    owner = bool(user) and doc.get("created_by") == user
    perms = doc.get("permissions") or {}
    editor = owner or user in (perms.get("editors") or [])
    if admin is None:
        admin = is_super_admin_or_admin()
    return dict(view=editor or user in (perms.get("viewers") or []), edit=editor,
                manage=owner, delete=owner or admin)


def require(doc, user, action, expected=None):
    if not rights(doc, user)[action]:
        raise InvalidDocument("没有此文档的操作权限", 403)
    if expected is not None and expected != doc.get("updated_at", ""):
        raise InvalidDocument("文档已变更，请刷新后重新核对", 409)


def read_doc(doc_id, action="view"):
    doc = _find(load_json(DOCS_FILE, []), doc_id)
    require(doc, session["user"], action)
    return doc


def visible_docs(project_id=None):
    if not has_request_context() or not can_access_module("docs"):
        return []
    user = session["user"]
    return [row for row in load_json(DOCS_FILE, []) if isinstance(row, dict)
            and (project_id is None or row.get("project_id") == project_id)
            and rights(row, user, admin=False)["view"]]


def visible_projects():
    return {pid: project.get("name") or pid for pid, project in projects_repo.list_projects().items()
            if can_view_project(pid, session["user"])}


def validate_project(pid, user):
    if not pid:
        return
    if not projects_repo.has_project(pid):
        raise InvalidDocument("项目已失效，请重新选择", 404)
    if not can_view_project(pid, user):
        raise InvalidDocument("没有该项目的访问权限", 403)


def tags(doc):
    value = doc.get("tags") or ""
    return value if isinstance(value, str) else ",".join(value)


def matches(doc, filters):
    for key in ("module", "category", "project_id"):
        if filters.get(key) and doc.get(key) != filters[key]:
            return False
    text = filters.get("q", "").casefold()
    return not text or any(text in (v or "").casefold() for v in (
        doc.get("title"), doc.get("created_by"), tags(doc)))


def _attachments(items, doc, uploads, user):
    if not isinstance(items, list):
        raise InvalidDocument("附件列表无效")
    saved = {a["id"]: a for a in doc.get("attachments", [])}
    result = {}
    for ref in items:
        aid = ref.get("id") if isinstance(ref, dict) else None
        if not isinstance(aid, str) or not aid or aid in result:
            raise InvalidDocument("附件标识无效或重复")
        if aid in saved:
            result[aid] = saved[aid]
            continue
        upload = uploads.get(aid)
        if not upload or upload["uploaded_by"] != user or upload["doc_id"] != doc.get("id", ""):
            raise InvalidDocument("附件已失效，请重新选择文件", 409)
        result[aid] = uploads.pop(aid)
    return list(result.values())


def _validate_fields(data):
    if not isinstance(data, dict):
        raise InvalidDocument("文档内容格式无效")
    for field, limit in (("title", 200), ("content", 500000), ("tags", 500), ("project_id", 255),
                         ("module", 100), ("category", 100)):
        value = data.get(field, "")
        if not isinstance(value, str) or len(value) > limit:
            raise InvalidDocument("请检查文档字段类型与长度")
    if not isinstance(data.get("pinned", False), bool):
        raise InvalidDocument("置顶状态无效")


def save_doc(data, doc_id=""):
    _validate_fields(data)
    user = session["user"]
    now = datetime.now().isoformat()
    load_json(DOCS_FILE, [])  # Honor legacy import on the first write.
    with shared_documents.edit((DOCS_FILE, list), (UPLOADS_FILE, dict)) as (rows, uploads):
        if doc_id:
            doc = _find(rows, doc_id)
            require(doc, user, "edit", data.get("expected_updated_at"))
        else:
            doc = dict(created_by=user, created_at=now, permissions=dict(editors=[], viewers=[]))
        title = data.get("title", doc.get("title", "")).strip()
        if not title:
            raise InvalidDocument("请输入标题")
        project = data.get("project_id", doc.get("project_id") or "").strip()
        if project != (doc.get("project_id") or ""):
            if doc_id and not rights(doc, user)["manage"]:
                raise InvalidDocument("仅创建者可更换所属项目", 403)
            validate_project(project, user)
        if "attachments" in data or not doc_id:
            doc["attachments"] = _attachments(data.get("attachments", []), doc, uploads, user)
        doc.update(title=title, content=data.get("content", doc.get("content", "")), project_id=project or None,
                   updated_at=now, updated_by=user, pinned=data.get("pinned", doc.get("pinned", False)))
        for field in ("module", "category", "tags"):
            if not doc_id or field in data:
                doc[field] = data.get(field, "").strip()
        if not doc_id:
            doc["id"] = uuid4().hex[:16]
            rows.append(doc)
        return doc["id"]


def change_access(doc_id, data):
    if not isinstance(data, dict):
        raise InvalidDocument("请选择用户与权限")
    target = str(data.get("user") or "").strip()
    role = data.get("role")
    load_json(DOCS_FILE, [])  # Honor legacy import on the first write.
    with shared_documents.edit((DOCS_FILE, list)) as (rows,):
        doc = _find(rows, doc_id)
        require(doc, session["user"], "manage", data.get("expected_updated_at"))
        if role not in ("viewer", "editor", "remove") or not target or target == doc["created_by"]:
            raise InvalidDocument("请选择有效的用户与权限")
        perms = doc.setdefault("permissions", {})
        if role == "remove":
            if not any(target in (perms.get(key) or []) for key in ("editors", "viewers")):
                raise InvalidDocument("权限已经变更，请刷新", 409)
        elif not users_repo.get_user(target):
            raise InvalidDocument("用户不存在")
        for key in ("editors", "viewers"):
            perms[key] = [name for name in perms.get(key, []) if name != target]
        if role != "remove":
            perms[role + "s"].append(target)
        doc.update(updated_at=datetime.now().isoformat(), updated_by=session["user"])


def delete_doc(doc_id, expected):
    load_json(DOCS_FILE, [])  # Honor legacy import on the first write.
    with shared_documents.edit((DOCS_FILE, list)) as (rows,):
        doc = _find(rows, doc_id)
        require(doc, session["user"], "delete", expected)
        rows.remove(doc)
