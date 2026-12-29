"""Keep unrelated list filters and page numbers intact across GET navigation."""
from html import escape
from urllib.parse import urlencode

from flask import request


def list_page(items, key="page", size=20):
    last = max(1, (len(items) + size - 1) // size)
    current = min(last, max(1, request.args.get(key, default=1, type=int)))
    start = (current - 1) * size
    if last == 1:
        return items, ""

    def link(label, page):
        if not 1 <= page <= last:
            return f'<button class="pm-btn pm-btn--compact" type="button" disabled>{label}</button>'
        query = request.args.to_dict()
        query[key] = page
        return f'<a class="pm-btn pm-btn--compact" href="?{escape(urlencode(query))}#{key}">{label}</a>'

    nav = (f'<nav class="pm-filter-bar" aria-label="列表翻页" data-pager="{key}">'
           f'{link("上一页", current - 1)}<span>第 {current} / {last} 页，共 {len(items)} 条</span>'
           f'{link("下一页", current + 1)}</nav>')
    return items[start:start + size], nav
