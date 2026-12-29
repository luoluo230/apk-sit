"""Keep unrelated list filters and page numbers intact across GET navigation."""
from flask import request

from .record_pages import pager


def list_page(items, key="page", size=6, *, label):
    last = max(1, (len(items) + size - 1) // size)
    current = min(last, max(1, request.args.get(key, default=1, type=int)))
    start = (current - 1) * size
    nav = pager(request.path, label, request.args.to_dict(), key, current - 1, len(items),
                size, base=1, anchor=key)
    return items[start:start + size], nav
