"""Per-request hooks, diagnostics and error responses."""
import logging
import os
import uuid

from flask import current_app, jsonify, request, send_file, session

from services.monitor import record_request_end, record_request_start
from services.portal import current_portal_mode, enforce_portal_access, portal_setting
from services.security import apply_security_headers

logger = logging.getLogger(__name__)


def register_http(app):
    if app.config["APP_PORTAL_MODE"] == "admin":
        from .admin_assets import admin_static
        app.view_functions["static"] = admin_static

    app.after_request(_security_headers)
    app.teardown_appcontext(_release_db_connection)
    app.before_request(_request_id)
    app.before_request(_monitor_start)
    app.before_request(_portal_guard)
    app.after_request(_monitor_end)
    app.add_url_rule("/health", view_func=health)
    app.add_url_rule("/favicon.ico", view_func=favicon)
    app.add_url_rule("/metrics", view_func=metrics)
    app.register_error_handler(404, not_found)
    app.register_error_handler(500, internal_error)
    app.register_error_handler(403, forbidden)
    app.add_url_rule("/internal/runtime/entrypoint", view_func=runtime_entrypoint)


def _security_headers(response):
    return apply_security_headers(response)


def _release_db_connection(_exc=None):
    """Return PG pooled connections after each request. Skip SQLite (thread-local reuse)."""
    try:
        db_url = (os.getenv("DATABASE_URL") or "").strip().lower()
        if not (db_url.startswith("postgresql://") or db_url.startswith("postgres://")):
            return
        from models.db import reset_db_connection

        reset_db_connection(close_all=False)
    except Exception:
        logger.exception("teardown reset_db_connection failed")


def _request_id():
    from flask import g

    g.request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:12]


def _monitor_start():
    from flask import g

    g._request_start = record_request_start()


def _portal_guard():
    return enforce_portal_access()


def _monitor_end(response):
    from flask import g

    if hasattr(g, "request_id"):
        response.headers["X-Request-ID"] = g.request_id
    if hasattr(g, "_request_start"):
        duration = record_request_end(request.path, g._request_start, response.status_code)
        if portal_setting("USE_SQLITE", False):
            try:
                from models.db import record_request_event

                record_request_event(
                    g.request_id,
                    request.path,
                    request.method,
                    response.status_code,
                    duration * 1000,
                )
            except Exception:
                logger.debug("request event persistence skipped", exc_info=True)

    # Keep cross-portal links usable after split deployment.
    mode = current_portal_mode()
    content_type = (response.headers.get("Content-Type") or "").lower()
    # Prevent stale admin pages after hot updates.
    if request.path.startswith('/admin') or request.path in ('/login', '/logout'):
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'

    if response.status_code == 200 and "text/html" in content_type and mode in ("player", "forum"):
        try:
            html_text = response.get_data(as_text=True)
            admin_base = (portal_setting("ADMIN_PUBLIC_URL", "") or "").strip().rstrip("/")
            player_base = (portal_setting("PLAYER_PUBLIC_URL", "") or "").strip().rstrip("/")
            forum_base = (portal_setting("FORUM_PUBLIC_URL", "") or "").strip().rstrip("/")
            if not admin_base:
                admin_base = f"http://127.0.0.1:{portal_setting('ADMIN_PORT', 5003)}"
            if not player_base:
                player_base = f"http://127.0.0.1:{portal_setting('PLAYER_PORT', 5004)}"
            if not forum_base:
                forum_base = f"http://127.0.0.1:{portal_setting('FORUM_PORT', 5005)}"

            replacements = {
                'href="/login"': f'href="{admin_base}/login"',
                'href="/logout"': f'href="{admin_base}/logout"',
                'href="/admin"': f'href="{admin_base}/admin"',
                'href="/download-center"': f'href="{admin_base}/download-center"',
            }
            if mode == "player":
                replacements.update(
                    {
                        'href="/forum"': f'href="{forum_base}/forum"',
                        'href="/forum/': f'href="{forum_base}/forum/',
                    }
                )
            if mode == "forum":
                replacements.update(
                    {
                        'href="/about/company"': f'href="{player_base}/about/company"',
                        'href="/news"': f'href="{player_base}/news"',
                        'href="/welfare"': f'href="{player_base}/welfare"',
                    }
                )

            for source, target in replacements.items():
                html_text = html_text.replace(source, target)
            response.set_data(html_text)
        except Exception:
            logger.debug("split link rewrite skipped", exc_info=True)
    return response


def health():
    return jsonify({"status": "ok", "service": "apk-site"}), 200


def favicon():
    icon_path = os.path.join(current_app.root_path, "static", "project_ui", "svg", "logo_mark.svg")
    return send_file(icon_path, mimetype="image/svg+xml")


def metrics():
    from services.metrics import render_prometheus

    body, content_type = render_prometheus()
    from flask import Response

    return Response(body, mimetype=content_type)

_ERROR_PAGE_CSS = (
    "html,body{margin:0;min-height:100%;font-family:Segoe UI,PingFang SC,Microsoft YaHei,sans-serif;background:#f5f7fb;color:#1d2939}"
    ".err-wrap{min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px}"
    ".err-card{max-width:420px;width:100%;padding:32px 28px;border:1px solid #e5eaf3;border-radius:12px;background:#fff;"
    "box-shadow:0 1px 2px rgba(16,24,40,.04),0 8px 24px rgba(16,24,40,.06)}"
    ".err-card h1{margin:0;font-size:22px;line-height:30px;font-weight:700}"
    ".err-card p{margin:10px 0 0;font-size:14px;line-height:22px;color:#667085}"
    ".err-card a{display:inline-flex;align-items:center;justify-content:center;margin-top:20px;min-height:36px;padding:0 16px;"
    "border-radius:8px;background:#1677ff;color:#fff;text-decoration:none;font-size:14px;font-weight:600}"
    ".err-card a:hover{background:#0958d9}"
)
ERROR_404_HTML = (
    '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    "<title>404</title><style>" + _ERROR_PAGE_CSS + "</style></head><body><div class=\"err-wrap\"><div class=\"err-card\">"
    "<h1>页面不存在</h1><p>请检查访问地址，或返回工作台继续操作。</p>"
    '<a href="/admin">返回工作台</a></div></div></body></html>'
)
ERROR_500_HTML = (
    '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    "<title>500</title><style>" + _ERROR_PAGE_CSS + "</style></head><body><div class=\"err-wrap\"><div class=\"err-card\">"
    "<h1>服务异常</h1><p>请稍后重试。若持续出现，请联系管理员并保留当前地址。</p>"
    '<a href="/admin">返回工作台</a></div></div></body></html>'
)
ERROR_403_HTML = (
    '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    "<title>403</title><style>" + _ERROR_PAGE_CSS + "</style></head><body><div class=\"err-wrap\"><div class=\"err-card\">"
    "<h1>无权限访问</h1><p>请先登录，或联系管理员开通对应权限。</p>"
    '<a href="/login">去登录</a></div></div></body></html>'
)


def not_found(_error):
    return ERROR_404_HTML, 404


def internal_error(_error):
    try:
        logger.error("Internal 500 on %s %s", request.method, request.path, exc_info=True)
        logger.error("500 error object: %r", _error)
    except Exception:
        pass
    return ERROR_500_HTML, 500


def forbidden(_error):
    return ERROR_403_HTML, 403


def _runtime_entrypoint_signature():
    return {
        "portal_mode": current_portal_mode(),
        "entrypoint": current_app.config["RUNTIME_ENTRYPOINT"],
        "entry_version": current_app.config["RUNTIME_ENTRY_VERSION"],
        "apk_port": current_app.config["APK_PORT"],
    }


def runtime_entrypoint():
    user = session.get("user")
    if not user:
        return jsonify({"error": "unauthorized"}), 401
    if hasattr(current_app, "is_admin") and not current_app.is_admin():
        return jsonify({"error": "forbidden"}), 403
    payload = _runtime_entrypoint_signature()
    payload["runtime_route_map"] = {
        "admin": "/admin",
        "project_workspace": "/admin/projects/{id}/overview",
        "release_orders": "/admin/projects/{id}/release-orders",
        "project_ops": "/admin/projects/{id}/ops",
    }
    return jsonify(payload), 200
