# -*- coding: utf-8 -*-
"""RBAC dynamic configuration UI (§11.5)."""

from __future__ import annotations

import html

from services.authz import ADMIN_MODULES
from services.ops.page_shell import _render_ops_page


def render_rbac_page(username: str) -> str:
    module_options = "".join(
        f'<label><input type="checkbox" class="module-opt" disabled '
        f'data-restricted="{int(restricted)}" value="{html.escape(key)}"> {html.escape(label)}</label>'
        for key, label, restricted in ADMIN_MODULES
    )
    content = f"""
  <section class="portal-stack rbac-page">
    <header class="pm-page-head">
      <h1>RBAC 动态配置</h1>
      <p>当前操作者：<strong>{html.escape(username)}</strong></p>
    </header>
    <div class="portal-panel">
    <form class="portal-toolbar" id="lookup">
      <input class="portal-field" id="targetUser" type="text" aria-label="目标用户名" placeholder="目标用户名" required>
      <button type="submit" class="pm-btn" id="loadUser">加载</button>
      <button type="button" class="pm-btn pm-btn--primary" id="saveUser" disabled>保存权限</button>
    </form>
    <div class="modules">{module_options}</div>
    <p id="output" role="status">请输入用户名并加载权限</p>
    </div>
  </section>"""
    return _render_ops_page(
        content, "RBAC 动态配置", active_page="rbac",
        extra_js='<script src="/static/admin/rbac.js?v=20261230-1"></script>',
    )
