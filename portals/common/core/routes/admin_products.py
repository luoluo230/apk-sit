# -*- coding: utf-8 -*-
"""Admin product management for public site content."""

import json
import os
import uuid
import re
from contextlib import contextmanager
from datetime import datetime
from urllib.parse import quote

from flask import Blueprint, jsonify, make_response, render_template, request, session, send_from_directory
from data.products import PRODUCTS_FILE, PRODUCT_MEDIA_DIR
from repositories.admin import shared_documents

from models.data import (
    get_project_record,
    products_db,
    projects_db,
    resolve_project_id,
    resolve_project_id_for_product,
)
from services.authz import admin_required, is_super_admin_or_admin
from services.company_profile import get_company_profile
from services.media_library import normalize_local_media_url

bp = Blueprint("admin_products", __name__)

def _valid_id(value):
    return bool(re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value))


@contextmanager
def _edit_catalog():
    with shared_documents.edit((PRODUCTS_FILE, list)) as (rows,):
        yield rows
    _products_list()


def _current_username():
    return session.get("user") or ""


def _product_dir(product_id):
    if not _valid_id(product_id):
        return None
    directory = os.path.join(PRODUCT_MEDIA_DIR, product_id)
    os.makedirs(directory, exist_ok=True)
    return directory


def _product_media_url(product_id, filename):
    product_id = str(product_id or "").strip()
    filename = os.path.basename(str(filename or "").strip())
    if not product_id or not filename:
        return ""
    return "/api/admin/products/media/%s/%s" % (quote(product_id), quote(filename))


def _can_manage_products():
    return is_super_admin_or_admin()


def _products_list():
    rows = shared_documents.read(PRODUCTS_FILE, empty_if_absent=True)
    # Older same-process consumers hold a reference to this list.
    products_db[:] = rows
    return rows


def _safe_int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _normalize_gallery(raw):
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    normalized = []
    for item in data:
        text = os.path.basename(str(item or "").strip())
        if not text:
            continue
        normalized.append(text[:255])
    return normalized[:20]


def _normalize_project_id(value):
    project_id = str(value or "").strip()
    if not project_id:
        return ""
    resolved = resolve_project_id(project_id)
    return resolved or None


def _project_name(project_id):
    resolved_id, project = get_project_record(project_id)
    if isinstance(project, dict):
        return str(project.get("name") or resolved_id or project_id)
    return str(project_id or "")


def _project_choices(selected_project_id=""):
    selected_project_id = resolve_project_id(selected_project_id) or str(selected_project_id or "").strip()
    rows = []
    if isinstance(projects_db, dict):
        for project_id, project in projects_db.items():
            payload = project if isinstance(project, dict) else {}
            rows.append(
                {
                    "id": str(project_id),
                    "name": str(payload.get("name") or project_id),
                    "status": str(payload.get("status") or "active"),
                }
            )
    rows.sort(key=lambda item: (item["status"] == "archived", item["name"].lower(), item["id"].lower()))
    if selected_project_id and all(item["id"] != selected_project_id for item in rows):
        rows.append(
            {
                "id": selected_project_id,
                "name": "%s (已不存在)" % selected_project_id,
                "status": "missing",
            }
        )
    return rows


def _store_links_from_product(product):
    store_links = product.get("store_links") if isinstance(product, dict) else {}
    if not isinstance(store_links, dict):
        store_links = {}
    channels = store_links.get("android_channels")
    if not isinstance(channels, list):
        channels = []
    normalized = []
    for item in channels[:4]:
        if not isinstance(item, dict):
            continue
        normalized.append(
            {
                "name": str(item.get("name") or "").strip()[:40],
                "url": str(item.get("url") or "").strip()[:300],
            }
        )
    while len(normalized) < 4:
        normalized.append({"name": "", "url": ""})
    return {
        "android_direct": str(store_links.get("android_direct") or "").strip()[:300],
        "ios_store": str(store_links.get("ios_store") or "").strip()[:300],
        "android_channels": normalized,
    }


def _store_links_from_form(form):
    channels = []
    for idx in range(1, 5):
        name = (form.get(f"android_channel_name_{idx}") or "").strip()[:40]
        url = (form.get(f"android_channel_url_{idx}") or "").strip()[:300]
        if name or url:
            channels.append({"name": name or f"渠道 {idx}", "url": url})
    return {
        "android_direct": (form.get("android_direct") or "").strip()[:300],
        "ios_store": (form.get("ios_store") or "").strip()[:300],
        "android_channels": channels,
    }


def _render_edit_page(product=None):
    current = product if isinstance(product, dict) else {}
    product_id = str(current.get("id") or "").strip()
    store_links = _store_links_from_product(current)
    gallery_files = [item for item in _normalize_gallery(json.dumps(current.get("gallery") or []))] if current else []
    company_name = (get_company_profile().get("company_name") or "星云游戏站").strip()
    from services.ops.helpers import _render_ops_page

    content = render_template(
        "admin_product_edit.html",
        company_name=company_name,
        page_title="编辑产品" if product_id else "新增产品",
        product=current,
        product_id=product_id,
        draft_id="" if product_id else uuid.uuid4().hex[:12],
        project_choices=_project_choices(resolve_project_id_for_product(current) or current.get("project_id") or ""),
        selected_project_id=resolve_project_id_for_product(current) or str(current.get("project_id") or ""),
        store_links=store_links,
        cover_url=_product_media_url(product_id, current.get("cover_image") or ""),
        gallery_files=gallery_files,
        gallery_previews=[
            {"name": filename, "url": _product_media_url(product_id, filename)}
            for filename in gallery_files
        ],
    )
    return _render_ops_page(
        content,
        "编辑产品" if product_id else "新增产品",
        active_page="products",
        breadcrumb_module="工作室",
    )


@bp.route("/admin/products")
@admin_required()
def list_page():
    if not _can_manage_products():
        return "无权限", 403
    products = sorted(
        [product for product in _products_list()],
        key=lambda item: (_safe_int(item.get("order"), 999), item.get("updated_at", "")),
        reverse=False,
    )
    rows = []
    for product in products:
        raw_project_id = str(product.get("project_id") or "").strip()
        project_id = resolve_project_id(raw_project_id) or raw_project_id
        canonical_project_id = resolve_project_id_for_product(product) or project_id
        rows.append(
            {
                "id": product.get("id", ""),
                "version": product.get("updated_at", ""),
                "name": product.get("name") or "未命名产品",
                "intro": (product.get("intro") or "")[:50],
                "project_id": canonical_project_id,
                "raw_project_id": raw_project_id,
                "project_name": _project_name(canonical_project_id) if canonical_project_id else "",
                "updated_at": (product.get("updated_at") or "")[:16].replace("T", " "),
            }
        )
    company_name = (get_company_profile().get("company_name") or "星云游戏站").strip()
    from services.ops.helpers import _render_ops_page

    content = render_template(
        "admin_products_list.html",
        products=rows,
        company_name=company_name,
    )
    return _render_ops_page(content, "产品管理", active_page="products", breadcrumb_module="工作室")


@bp.route("/admin/products/new")
@bp.route("/admin/products/<product_id>/edit")
@admin_required()
def edit_page(product_id=None):
    if not _can_manage_products():
        return "无权限", 403
    product = None
    if product_id:
        product = next((item for item in _products_list() if item.get("id") == product_id), None)
        if not product:
            return "产品不存在", 404
    response = make_response(_render_edit_page(product))
    response.cache_control.no_store = True
    return response


def _product_fields(name, project_id, cover=""):
    form = request.form
    return {
        "name": name[:100],
        "intro": (form.get("intro") or "")[:300],
        "description": (form.get("description") or "")[:5000],
        "cover_image": os.path.basename(form.get("cover_image") or cover or "")[:255],
        "gallery": _normalize_gallery(form.get("gallery")),
        "video_url": normalize_local_media_url(
            (form.get("video_url") or "").strip()[:500],
            allowed_prefixes=("/product-media/", "/uploaded-media/", "/static/"),
        ),
        "store_links": _store_links_from_form(form),
        "project_id": project_id or None,
        "order": _safe_int(form.get("order"), 0),
    }


def _same_submission(product, fields):
    return (product.get("updated_by") == _current_username()
            and all(product.get(key) == value for key, value in fields.items()))


@bp.route("/admin/products", methods=["POST"])
@admin_required()
def create():
    if not _can_manage_products():
        return jsonify({"error": "无权限"}), 403
    name = (request.form.get("name") or "").strip()
    if not name:
        return jsonify({"error": "请填写产品名称"}), 400
    project_id = _normalize_project_id(request.form.get("project_id"))
    if project_id is None:
        return jsonify({"error": "关联项目不存在，请刷新页面后重试"}), 400
    product_id = (request.form.get("id") or "").strip()
    if not product_id or request.form.get("draft_id") != product_id:
        return jsonify(error="产品草稿编号无效，请重新打开创建页"), 400
    if not _valid_id(product_id):
        return jsonify(error="产品编号格式错误"), 400
    fields = _product_fields(name, project_id)
    with _edit_catalog() as products:
        product = next((row for row in products if row.get("id") == product_id), None)
        if product:
            if product.get("created_at") == product.get("updated_at") and _same_submission(product, fields):
                return jsonify(ok=True, id=product_id)
            return jsonify(error="此草稿已提交，请保留当前内容并在列表核对原产品"), 409
        now = datetime.now().isoformat()
        products.append(dict(fields, id=product_id, slug=product_id, created_at=now,
                             updated_at=now, updated_by=_current_username()))
    return jsonify({"ok": True, "id": product_id})


@bp.route("/admin/products/<product_id>", methods=["PUT"])
@admin_required()
def update(product_id):
    if not _can_manage_products():
        return jsonify({"error": "无权限"}), 403
    with _edit_catalog() as products:
        product = next((item for item in products if item.get("id") == product_id), None)
        if not product:
            return jsonify({"error": "产品不存在"}), 404
        project_id = _normalize_project_id(request.form.get("project_id"))
        if project_id is None:
            return jsonify({"error": "关联项目不存在，请刷新页面后重试"}), 400
        name = request.form.get("name", product.get("name") or "").strip()
        if not name:
            return jsonify(error="请填写产品名称"), 400
        fields = _product_fields(name, project_id, product.get("cover_image"))
        if "version" not in request.form:
            return jsonify(error="缺少产品版本，请保留草稿并刷新后重试"), 409
        if request.form["version"] != product.get("updated_at", ""):
            if _same_submission(product, fields):
                return jsonify(ok=True)
            return jsonify(error="产品已更新，请保留草稿并刷新后重试"), 409
        product.update(fields)
        product["updated_at"] = datetime.now().isoformat()
        product["updated_by"] = _current_username()
    return jsonify({"ok": True})


@bp.route("/admin/products/<product_id>", methods=["DELETE"])
@admin_required()
def delete(product_id):
    if not _can_manage_products():
        return jsonify({"error": "无权限"}), 403
    with _edit_catalog() as products:
        product = next((row for row in products if row.get("id") == product_id), None)
        if not product:
            return jsonify(error="产品不存在"), 404
        version = request.headers.get("X-Product-Version")
        if version != product.get("updated_at", ""):
            return jsonify(error="产品已更新，请刷新列表后重试"), 409
        products.remove(product)
    return jsonify(ok=True)


@bp.get("/api/admin/products/media/<product_id>/<filename>")
@admin_required()
def preview_media(product_id, filename):
    if not _can_manage_products():
        return jsonify(error="无权限"), 403
    if not _valid_id(product_id) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:png|jpe?g|gif|webp|mp4|webm|mov)", filename, re.I):
        return jsonify(error="素材不存在"), 404
    return send_from_directory(os.path.join(PRODUCT_MEDIA_DIR, product_id), filename)


def _upload(kind):
    if not _can_manage_products():
        return jsonify(error="无权限"), 403
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify(error="请选择文件"), 400
    product_id = (request.form.get("product_id") or "").strip() or uuid.uuid4().hex[:12]
    if not _valid_id(product_id):
        return jsonify(error="产品编号格式错误"), 400
    if kind == "video":
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in {".mp4", ".webm", ".mov"}:
            return jsonify(error="请选择 MP4、WebM 或 MOV 视频"), 400
    else:
        from PIL import Image
        try:
            with Image.open(file.stream) as image:
                ext = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}.get(image.format)
                image.verify()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            ext = None
        if not ext:
            return jsonify(error="请选择有效的 PNG、JPEG、WebP 或 GIF 图片"), 400
        file.stream.seek(0)
    # A draft must never overwrite the asset still referenced by the saved product.
    filename = kind + "_" + uuid.uuid4().hex + ext
    path = os.path.join(_product_dir(product_id), filename)
    try:
        file.save(path)
    except OSError:
        if os.path.isfile(path):
            os.remove(path)
        return jsonify(error="素材写入失败，请重试"), 503
    result = dict(ok=True, path=filename, product_id=product_id, preview=_product_media_url(product_id, filename))
    if kind == "video":
        result["url"] = f"/product-media/{product_id}/{filename}"
    return jsonify(result)


@bp.post("/admin/products/upload-cover")
@admin_required()
def upload_cover():
    return _upload("cover")


@bp.post("/admin/products/upload-gallery")
@admin_required()
def upload_gallery():
    return _upload("gallery")


@bp.post("/admin/products/upload-video")
@admin_required()
def upload_video():
    return _upload("video")
