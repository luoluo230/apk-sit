"""Shared zero-based paging for the platform review and audit tables."""

from html import escape
from urllib.parse import urlencode


def size_for(raw):
    try:
        return min(100, max(8, int(raw)))
    except (ValueError, TypeError):
        return 8


def page_for(raw, total, size=8):
    try:
        requested = int(raw)
    except (TypeError, ValueError):
        return 0
    return max(0, min((total - 1) // size, requested))


def href(path, params):
    query = urlencode({key: value for key, value in params.items() if value not in (None, "")})
    return path + ("?" + escape(query) if query else "")


def pager(path, label, params, key, page, total, size=8, *, base=0, anchor=''):
    pages = max(1, (total + size - 1) // size)
    start = max(0, min(page - 2, pages - 5))

    def link(number, text, title):
        if not 0 <= number < pages:
            return f'<span aria-disabled="true" aria-label="{title}">{text}</span>'
        url = href(path, {**params, key: number + base})
        if anchor:
            url += "#" + anchor
        current = ' aria-current="page"' if number == page else ''
        return f'<a href="{url}" aria-label="{title}"{current}>{text}</a>'

    numbers = "".join(link(i, str(i + 1), f"第 {i + 1} 页") for i in range(start, min(pages, start + 5)))
    return (
        f'<nav class="record-pager" aria-label="{label}分页"><span>共 {total} 条</span>'
        f'<span>每页 {size} 条</span>{link(page - 1, "‹", "上一页")}{numbers}'
        f'{link(page + 1, "›", "下一页")}</nav>'
    )
