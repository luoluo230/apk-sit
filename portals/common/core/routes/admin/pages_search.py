# -*- coding: utf-8 -*-
"""Admin global search page."""

from __future__ import annotations

import html

from flask import current_app, jsonify, request

from services.admin.global_search_service import flatten_search_hits, search_admin_content
from services.authz import login_required


def _search(query, username):
    try:
        return search_admin_content(query, username)
    except Exception:
        current_app.logger.exception("Global search failed")
        return None


def register_routes(bp, *, admin_layout, current_username):
    @bp.route("/admin/search")
    @login_required
    def admin_search():
        """全局搜索：项目、任务、用户、发布单、版本、文档。"""
        q = (request.args.get("q") or "").strip()[:80]
        username = current_username()
        results = _search(q, username)

        def _rows(items, cols):
            if not items:
                return '<tr><td class="px-4 py-2 text-gray-500">无结果</td></tr>'
            out = []
            for item in items[:20]:
                if cols == 1:
                    out.append(
                        '<tr><td class="px-4 py-2"><a href="%s" class="text-indigo-600 hover:underline">%s</a></td></tr>'
                        % (
                            html.escape(item["link"]),
                            html.escape(str(item.get("title") or item.get("id") or "")),
                        )
                    )
                else:
                    out.append(
                        '<tr><td class="px-4 py-2"><a href="%s" class="text-indigo-600 hover:underline">%s</a></td>'
                        '<td class="px-4 py-1.5 text-sm text-gray-500">%s</td></tr>'
                        % (
                            html.escape(item["link"]),
                            html.escape(str(item.get("title") or item.get("name") or item.get("id") or "")),
                            html.escape(str(item.get("project_id") or item.get("id") or "")),
                        )
                    )
            return "".join(out)

        escaped_q = html.escape(q)
        content = (
            f"""
    <header class="pm-page-head"><h1>全局搜索</h1></header>
    <div class="admin-search portal-panel">
        <form method="get" action="/admin/search" class="portal-toolbar">
            <input type="search" aria-label="搜索内容" maxlength="80" name="q" value="{escaped_q}" placeholder="搜索项目、文档、任务、版本、发布单、用户…" class="portal-field">
            <button type="submit" class="pm-btn pm-btn--primary">搜索</button>
        </form>"""
        )
        css = '<link rel="stylesheet" href="/static/admin/global_search.css?v=20261230-2">'
        if results is None:
            content += '<p role="alert">搜索失败，请重新搜索。</p></div>'
            return admin_layout(content, "全局搜索", extra_css=css), 503
        content += (
            f"""
        <div class="search-groups">
            <div><h3 class="font-semibold text-gray-800 mb-2">项目</h3><table class="min-w-full text-sm">{_rows(results["projects"], 2)}</table></div>
            <div><h3 class="font-semibold text-gray-800 mb-2">发布单</h3><table class="min-w-full text-sm">{_rows(results["release_orders"], 2)}</table></div>
            <div><h3 class="font-semibold text-gray-800 mb-2">版本</h3><table class="min-w-full text-sm">{_rows(results["versions"], 2)}</table></div>
            <div><h3 class="font-semibold text-gray-800 mb-2">文档</h3><table class="min-w-full text-sm">{_rows(results["docs"], 1)}</table></div>
            <div><h3 class="font-semibold text-gray-800 mb-2">任务</h3><table class="min-w-full text-sm">{_rows(results["tasks"], 2)}</table></div>
            <div><h3 class="font-semibold text-gray-800 mb-2">用户</h3><table class="min-w-full text-sm">{_rows([{"link": u["link"], "title": u["id"], "id": u["id"]} for u in results["users"]], 1)}</table></div>
        </div>
    </div>"""
        )
        return admin_layout(content, "全局搜索", back_href="/admin", extra_css=css)

    @bp.route("/api/admin/search")
    @login_required
    def admin_search_api():
        q = (request.args.get("q") or "").strip()[:80]
        username = current_username()
        results = _search(q, username)
        if results is None:
            return jsonify(ok=False, error="搜索失败，请重新搜索。"), 503
        hits = flatten_search_hits(results, limit=12)
        total = sum(len(results.get(key) or []) for key in results)
        return jsonify({"ok": True, "query": q, "total": total, "results": results, "hits": hits})
