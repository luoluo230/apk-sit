"""Document pages and mutations for the developer portal."""
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from flask import Blueprint, jsonify, render_template, request, send_file, session, url_for
from markupsafe import Markup
from werkzeug.utils import secure_filename

from config import Config
from repositories.admin import shared_documents
from routes.admin.views.list_pager import list_page
from services.admin import knowledge as docs
from services.admin.user_favorites_service import get_user_favorites
from services.admin.document_templates import DOC_MODULES, DOC_CATEGORIES, DOC_TEMPLATES
from services.authz import admin_required
from services.ui_assets import platform_icon_src
from services.ops.helpers import _render_ops_page

bp = Blueprint("docs", __name__)


@bp.after_request
def _private(response):
    response.cache_control.no_store = True
    return response


@bp.errorhandler(docs.InvalidDocument)
def _invalid(exc):
    if request.method in ("GET", "HEAD"):
        return render_template("knowledge/error.html", message=str(exc)), exc.status
    return jsonify(ok=False, error=str(exc)), exc.status


def _scope():
    keys = ("project_id", "module", "category", "q", "page", "from_project", "env_key")
    args = {k: request.args[k].strip() for k in keys if request.args.get(k, "").strip()}
    for key in ("project_id", "from_project"):
        docs.validate_project(args.get(key), session["user"])
    return args


def _page(view, title, args, doc=None, **values):
    projects = docs.visible_projects()
    origin = args.get("from_project")
    back = ""
    if origin:
        back = "/admin/projects/" + origin + "/docs?" + urlencode({"env_key": args.get("env_key", "")})
    html = render_template(
        "knowledge/" + view + ".html", doc=doc, title=title, args=args,
        suffix=("?" + urlencode(args)) if args else "", project_back=back,
        projects=projects, modules=dict(DOC_MODULES), categories=dict(DOC_CATEGORIES),
        rights=lambda row: docs.rights(row, session["user"]), tags=docs.tags,
        **values)
    return _render_ops_page(
        html, title, active_page="docs", breadcrumb_module="文档",
        extra_css='<link rel="stylesheet" href="/static/project_ui/studio-pages.css?v=20261230-p7">'
                  '<link rel="stylesheet" href="/static/admin/knowledge.css?v=20261229-1">',
        extra_js='<script src="/static/admin/knowledge.js?v=20261230-2"></script>')


@bp.get("/docs")
@admin_required("docs")
def docs_list_page():
    args = _scope()
    rows = [row for row in docs.visible_docs(args.get("project_id")) if docs.matches(row, args)]
    rows.sort(key=lambda d: (bool(d.get("pinned")), d.get("updated_at") or ""), reverse=True)
    week = (datetime.now() - timedelta(days=7)).isoformat()
    favorites = get_user_favorites(session["user"])["page_favorites"]
    starred = [row for row in rows if favorites.get("document::" + row["id"])]
    metrics = [("文档总数", len(rows)),
               ("近 7 日更新", sum((d.get("updated_at") or "") >= week for d in rows)),
               ("我的创建", sum(d.get("created_by") == session["user"] for d in rows)),
               ("我的收藏", len(starred))]
    attachments = sum(len(d.get("attachments") or []) for d in rows)
    items, pager = list_page(rows, size=5, label="文档")
    reset = {k: v for k, v in args.items() if k in ("from_project", "env_key", "project_id")}
    if not args.get("from_project"):
        reset.pop("project_id", None)
    return _page("index", "文档中心", args, items=items, pager=Markup(pager), metrics=metrics,
                 icon_src=platform_icon_src,
                 attachments=attachments, templates=DOC_TEMPLATES, reset=url_for(".docs_list_page", **reset))


@bp.get("/docs/new")
@admin_required("docs")
def docs_new_page():
    args = _scope()
    doc = dict(DOC_TEMPLATES.get(request.args.get("template"), {}))
    doc["project_id"] = args.get("project_id")
    return _page("editor", "新建文档", args, doc)


@bp.get("/docs/client_bootstrap_contract")
@admin_required("docs")
def bootstrap_contract():
    path = Path(__file__).resolve().parents[4] / "docs" / "client_bootstrap_contract.md"
    if not path.is_file():
        raise docs.InvalidDocument("契约文件未归档", 404)
    return send_file(path, as_attachment=True, mimetype="text/markdown")


@bp.get("/docs/<doc_id>")
@admin_required("docs")
def docs_view_page(doc_id):
    doc = docs.read_doc(doc_id)
    try:
        import mistune
    except ImportError:
        rendered = None
    else:
        markdown = mistune.create_markdown(escape=True, plugins=["table", "strikethrough", "task_lists"])
        rendered = Markup(markdown(doc.get("content") or ""))
    favorites = get_user_favorites(session["user"])["page_favorites"]
    return _page("detail", "文档详情", _scope(), doc, rendered=rendered,
                 starred=favorites.get("document::" + doc_id, False))


@bp.get("/docs/<doc_id>/edit")
@admin_required("docs")
def docs_edit_page(doc_id):
    return _page("editor", "编辑文档", _scope(), docs.read_doc(doc_id, "edit"))


@bp.get("/docs/<doc_id>/permissions")
@admin_required("docs")
def docs_permissions_page(doc_id):
    return _page("permissions", "文档权限", _scope(), docs.read_doc(doc_id, "manage"))


@bp.post("/docs")
@admin_required("docs")
def docs_create():
    return jsonify(ok=True, id=docs.save_doc(request.get_json(silent=True)))


@bp.delete("/docs/<doc_id>")
@admin_required("docs")
def docs_delete(doc_id):
    data = request.get_json(silent=True)
    docs.delete_doc(doc_id, data.get("expected_updated_at") if isinstance(data, dict) else None)
    return jsonify(ok=True)


@bp.put("/docs/<doc_id>")
@admin_required("docs")
def docs_update(doc_id):
    return jsonify(ok=True, id=docs.save_doc(request.get_json(silent=True), doc_id))


@bp.post("/docs/<doc_id>/permissions")
@admin_required("docs")
def docs_set_permissions(doc_id):
    docs.change_access(doc_id, request.get_json(silent=True))
    return jsonify(ok=True)


def _attachments_dir():
    return (Path(__file__).resolve().parents[1] / Config.DOCS_ATTACHMENTS_DIR).resolve()


@bp.post("/docs/upload")
@admin_required("docs")
def docs_upload():
    doc_id = request.form.get("doc_id", "").strip()
    if doc_id:
        docs.read_doc(doc_id, "edit")
    upload = request.files.get("file")
    if not upload or not upload.filename:
        raise docs.InvalidDocument("请选择文件")
    name = Path(upload.filename.replace("\\", "/")).name.replace("\r", "").replace("\n", "")[:240]
    if not name or name in (".", ".."):
        raise docs.InvalidDocument("文件名无效")
    upload.seek(0, 2)
    limit = Config.DOCS_MAX_ATTACHMENT_MB
    if upload.tell() > limit * 1024 * 1024:
        raise docs.InvalidDocument(f"文件不得超过 {limit:g} MB")
    upload.seek(0)
    aid = uuid4().hex[:16]
    root = _attachments_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = root / (aid + Path(secure_filename(name)).suffix[:16])
    try:
        upload.save(path)
        with shared_documents.edit((docs.UPLOADS_FILE, dict)) as (pending,):
            pending[aid] = dict(id=aid, name=name, path=path.name, doc_id=doc_id,
                                uploaded_by=session["user"], uploaded_at=datetime.now().isoformat())
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return jsonify(ok=True, id=aid, name=name)


@bp.get("/docs/<doc_id>/attachment/<att_id>")
@admin_required("docs")
def docs_get_attachment(doc_id, att_id):
    doc = docs.read_doc(doc_id)
    info = next((a for a in doc.get("attachments", []) if a.get("id") == att_id), None)
    if not info:
        raise docs.InvalidDocument("附件不存在", 404)
    root = _attachments_dir()
    stored = info.get("path") or att_id
    path = (root / stored).resolve()
    if (path.parent != root or path.name != stored or not path.is_file()
            or not (stored == att_id or stored.startswith(att_id + "."))):
        raise docs.InvalidDocument("附件已失效", 404)
    return send_file(path, as_attachment=True, download_name=info["name"], mimetype="application/octet-stream")
