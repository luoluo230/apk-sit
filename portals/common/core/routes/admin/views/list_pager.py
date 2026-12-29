"""Keep unrelated list filters and page numbers intact across GET navigation."""
from flask import request

from .record_pages import pager


def list_page(items, key="page", size=6, *, label, omit_single_page=False):
    last = max(1, (len(items) + size - 1) // size)
    current = min(last, max(1, request.args.get(key, default=1, type=int)))
    start = (current - 1) * size
    if omit_single_page and last == 1:
        return items, ""
    params = request.args.to_dict()
    params.pop("section", None)
    nav = pager(request.path, label, params, key, current - 1, len(items),
                size, base=1, anchor=key)
    return items[start:start + size], nav
