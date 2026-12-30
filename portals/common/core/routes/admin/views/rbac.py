# -*- coding: utf-8 -*-
"""RBAC dynamic configuration UI (§11.5)."""

from __future__ import annotations

import html

from services.authz import ADMIN_MODULES


def render_rbac_page(username: str, csrf_token: str) -> str:
    module_options = "".join(
        f'<label><input type="checkbox" class="module-opt" disabled '
        f'data-restricted="{int(restricted)}" value="{html.escape(key)}"> {html.escape(label)}</label>'
        for key, label, restricted in ADMIN_MODULES
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="csrf-token" content="{html.escape(csrf_token)}">
  <title>RBAC 动态配置</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 20px; max-width: 920px; }}
    .row {{ display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }}
    input[type=text] {{ padding: 8px 10px; border: 1px solid #cbd5e1; border-radius: 8px; min-width: 0; width: 220px; max-width: 100%; box-sizing: border-box; }}
    button {{ padding: 8px 14px; border: 0; border-radius: 8px; background: #0f172a; color: #fff; cursor: pointer; }}
    .modules {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin: 12px 0; }}
    label, #output {{ font-size: 14px; line-height: 22px; }}
    .card {{ overflow-wrap: anywhere; }}
    #output {{ background: #f1f5f9; padding: 12px; border-radius: 8px; }}
    #output[data-state=error] {{ color: #b91c1c; }}
    #output[data-state=success] {{ color: #166534; }}
    button:disabled {{ background: #64748b; cursor: not-allowed; }}
    button:enabled:hover {{ background: #2059d3; }}
    @media (max-width: 768px) {{ .modules {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <div class="card">
    <h1>RBAC 动态配置</h1>
    <p>当前操作者：<strong>{html.escape(username)}</strong></p>
    <form class="row" id="lookup">
      <input id="targetUser" type="text" aria-label="目标用户名" placeholder="目标用户名" required>
      <button type="submit" id="loadUser">加载</button>
      <button type="button" id="saveUser" disabled>保存权限</button>
    </form>
    <div class="modules">{module_options}</div>
    <p id="output" role="status">请输入用户名并加载权限</p>
  </div>
  <script src="/static/admin/rbac.js?v=20261230-1"></script>
</body>
</html>"""
