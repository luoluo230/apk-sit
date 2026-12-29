"""Notification page data builder."""

from __future__ import annotations

import html
from typing import Any, Dict, List

from services.admin import notification_service


NOTIFICATION_TYPE_LABELS = {
    "": "全部",
    "project": "项目",
    "task_assign": "任务",
    "task_comment": "任务评论",
    "approval_result": "审批",
    "build_done": "构建",
    "announcement": "系统公告",
}


def build_notifications_view_model(username: str, type_filter: str, page: int = 1) -> Dict[str, Any]:
    payload, _status = notification_service.list_user_notifications(username, "", limit=None)
    all_items = payload["data"]["notifications"]
    items = [item for item in all_items if not type_filter or item.get("type") == type_filter]
    labels = dict(NOTIFICATION_TYPE_LABELS)
    for item in all_items:
        key = item.get("type") or ""
        labels.setdefault(key, key)
    labels.setdefault(type_filter, type_filter)
    type_options = "".join(
        f'<option value="{html.escape(value)}"' + (" selected" if value == type_filter else "") + f">{html.escape(label)}</option>"
        for value, label in labels.items()
    )
    size = 8
    total = len(items)
    pages = max(1, (total + size - 1) // size)
    page = min(max(1, page), pages)
    rows = _build_rows(items[(page - 1) * size:page * size])

    rows_html = (
        "".join(rows)
        if rows
        else (
            '<tr><td colspan="4"><div class="pm-placeholder-page">'
            "<h2>暂无通知</h2><p>有任务分配、审批结果或构建完成时会出现在这里。</p>"
            '<a class="pm-btn" href="/admin">返回工作台</a></div></td></tr>'
        )
    )
    return {"type_options": type_options, "rows_html": rows_html, "page": page, "total": total, "size": size,
            "unread": any(not row.get("read_at") for row in all_items)}


def _build_rows(items: List[Dict[str, Any]]) -> List[str]:
    rows: List[str] = []
    for item in items:
        ntype = item.get("type") or ""
        label = NOTIFICATION_TYPE_LABELS.get(ntype, ntype)
        read_at = item.get("read_at")
        row_cls = "is-unread" if not read_at else ""
        link = (item.get("link") or "").strip()
        title_esc = html.escape(item.get("title") or "")
        time_esc = (item.get("created_at") or "")[:19].replace("T", " ")
        nid = item.get("id") or ""
        if link.startswith("/") and not link.startswith("//") and chr(92) not in link and link.isprintable():
            title_cell = f'<a href="{html.escape(link)}">{title_esc}</a>'
        else:
            title_cell = f"<span>{title_esc}</span>"
        button = "<small>已读</small>"
        if not read_at:
            button = (
                f'<button type="button" data-notice="{html.escape(nid)}">标为已读</button>'
            )
        tone = "muted" if read_at else "amber"
        rows.append(
            f'<tr class="{row_cls}"><td title="{html.escape(time_esc)}">{html.escape(time_esc[5:16])}</td>'
            f'<td><span class="record-tag {tone}">{html.escape(label)}</span></td>'
            f"<td>{title_cell}</td><td>{button}</td></tr>"
        )
    return rows
