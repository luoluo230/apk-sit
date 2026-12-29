# -*- coding: utf-8 -*-
"""Portal-level routing isolation for split deployments."""

import os

from flask import abort, current_app, has_app_context, redirect, request

from config import Config

ALWAYS_ALLOWED_PREFIXES = (
    "/health",
    "/static",
    "/product-media/",
    "/uploaded-media/",
    "/favicon.ico",
    "/status",
    "/openapi.json",
)

PLAYER_SITE_PREFIXES = (
    "/",
    "/product/",
    "/about/company",
    "/news",
    "/welfare",
)

FORUM_PREFIXES = (
    "/forum",
)

ADMIN_PREFIXES = (
    "/admin",
    "/workspace",
    "/docs",
    "/dashboard",
    "/download-center",
    "/download/",
    "/upload",
    "/qr/",
    "/api/",
    "/login",
    "/logout",
    "/profile",
)

_MODE_ALIASES = {
    "all": "all",
    "": "all",
    "player": "player",
    "player-site": "player",
    "player_site": "player",
    "public": "player",
    "forum": "forum",
    "community": "forum",
    "admin": "admin",
    "backend": "admin",
    "developer": "admin",
    "dev": "admin",
}


def portal_setting(key, default=None):
    if has_app_context() and key in current_app.config:
        return current_app.config[key]
    return getattr(Config, key, default)


def normalize_portal_mode(value):
    raw = str(value or "all").strip().lower()
    if raw not in _MODE_ALIASES:
        raise ValueError(f"Unsupported APP_PORTAL_MODE: {raw}")
    return _MODE_ALIASES[raw]


def current_portal_mode():
    configured = os.getenv("APP_PORTAL_MODE") or Config.PORTAL_MODE
    return normalize_portal_mode(portal_setting("APP_PORTAL_MODE", configured))


def _host_matches(configured_host):
    if not configured_host:
        return True
    current = (request.host or "").split(":")[0].strip().lower()
    configured = configured_host.strip().lower()
    return current == configured


def _matches_prefix(path, prefixes):
    for prefix in prefixes:
        if prefix == "/":
            if path == "/":
                return True
            continue
        if path == prefix or path.startswith(prefix):
            return True
    return False


def _host_guard_for_mode(mode):
    if mode == "player":
        return portal_setting("PLAYER_DOMAIN", "") or ""
    if mode == "forum":
        return portal_setting("FORUM_DOMAIN", "") or ""
    if mode == "admin":
        return portal_setting("ADMIN_DOMAIN", "") or ""
    return ""


def _default_admin_base():
    configured = (portal_setting("ADMIN_PUBLIC_URL", "") or "").strip().rstrip("/")
    if configured:
        return configured
    return f"http://127.0.0.1:{portal_setting('ADMIN_PORT', 5003)}"


def _forward_to_admin(path):
    base = _default_admin_base()
    target = f"{base}{path}"
    query = (request.query_string or b"").decode("utf-8", errors="ignore")
    if query:
        target = f"{target}?{query}"
    return redirect(target)


def enforce_portal_access():
    path = request.path or "/"
    mode = current_portal_mode()

    if mode == "all":
        return None

    expected_host = _host_guard_for_mode(mode)
    if expected_host and not _host_matches(expected_host):
        abort(404)

    if _matches_prefix(path, ALWAYS_ALLOWED_PREFIXES):
        return None

    if mode == "player":
        if _matches_prefix(path, ("/login", "/logout", "/admin", "/download-center")):
            return _forward_to_admin(path)
        if _matches_prefix(path, ADMIN_PREFIXES) or _matches_prefix(path, FORUM_PREFIXES):
            abort(404)
        return None

    if mode == "forum":
        if _matches_prefix(path, ("/login", "/logout", "/admin", "/download-center")):
            return _forward_to_admin(path)
        if path == "/":
            return redirect("/forum")
        if not _matches_prefix(path, FORUM_PREFIXES):
            abort(404)
        return None

    if mode == "admin":
        if path == "/":
            return None
        if _matches_prefix(path, PLAYER_SITE_PREFIXES) or _matches_prefix(path, FORUM_PREFIXES):
            if not _matches_prefix(path, ADMIN_PREFIXES):
                abort(404)
        return None

    return None
