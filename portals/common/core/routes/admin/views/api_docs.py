# -*- coding: utf-8 -*-
"""Local reader and optional Swagger UI for curated OpenAPI spec."""

API_DOCS_PAGE = """
<div class="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
  <div class="api-reader-heading border-b border-gray-100 bg-gray-50/50">
    <h2 class="text-lg font-semibold text-gray-800">API 文档</h2>
    <p class="text-xs text-gray-500 mt-1">Release、Bootstrap、Ops 与 GM 核心路径（<a href="/api/openapi.json" class="text-blue-600"><code>/api/openapi.json</code></a>）。</p>
  </div>
  <link rel="stylesheet" href="/static/admin_api_docs.css?v=20261230">
  <section id="api-reader" aria-label="接口目录">
    <div class="api-tools">
      <input disabled type="search" aria-label="筛选接口" placeholder="搜索路径、方法、标签或摘要">
      <a href="?view=swagger">Swagger 交互调试</a>
    </div>
    <p role="status">正在加载接口定义…</p>
    <button type="button" id="api-retry" hidden>重新加载</button>
    <div id="api-operations"></div>
    <button type="button" id="api-more" hidden>显示更多</button>
  </section>
  <div id="api-debug" hidden>
    <a href="/admin/api-docs">返回接口目录</a>
    <p role="status">正在加载 Swagger…</p>
    <div id="swagger-ui"></div>
  </div>
</div>
<script defer src="/static/admin_api_docs.js?v=20261230"></script>
"""


def render_api_docs_page() -> str:
    return API_DOCS_PAGE
