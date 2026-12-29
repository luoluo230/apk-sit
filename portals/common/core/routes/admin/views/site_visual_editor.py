# -*- coding: utf-8 -*-
"""Visual editor normalization, preview and rendering."""

import uuid

from flask import render_template

from models.data import products_db
from services.company_profile import get_company_profile
from services.media_library import normalize_local_media_url, normalize_local_media_urls
from services.player_content import (
    get_active_welfare,
    get_forum_posts,
    get_latest_news,
)
from services.portal_content import get_dev_portal_content, get_player_portal_content
from routes.admin.views.common import clean_display_text

_clean_display_text = clean_display_text

def _visual_editor_default_modules(portal_kind):
    if portal_kind == 'player':
        return [
            {"type": "hero", "title": "首页主视觉", "enabled": True, "order": 1},
            {"type": "products", "title": "游戏产品", "enabled": True, "order": 2},
            {"type": "news", "title": "新闻公告", "enabled": True, "order": 3},
            {"type": "welfare", "title": "福利中心", "enabled": True, "order": 4},
            {"type": "forum", "title": "玩家论坛", "enabled": True, "order": 5},
            {"type": "company", "title": "公司简介", "enabled": True, "order": 6},
            {"type": "media", "title": "视觉展示", "enabled": True, "order": 7},
            {"type": "timeline", "title": "公司历程", "enabled": True, "order": 8},
        ]
    return [
        {"type": "hero", "title": "首页主视觉", "enabled": True, "order": 1},
        {"type": "products", "title": "产品矩阵", "enabled": True, "order": 2},
        {"type": "company", "title": "品牌介绍", "enabled": True, "order": 3},
        {"type": "media", "title": "视觉展示", "enabled": True, "order": 4},
        {"type": "timeline", "title": "发展历程", "enabled": True, "order": 5},
    ]


def _visual_editor_default_layout(module_type, index):
    defaults = {
        'hero': {'x': 1, 'y': 1, 'w': 8, 'h': 5, 'z': 1},
        'products': {'x': 1, 'y': 6, 'w': 5, 'h': 4, 'z': 1},
        'news': {'x': 6, 'y': 6, 'w': 4, 'h': 2, 'z': 2},
        'welfare': {'x': 10, 'y': 6, 'w': 3, 'h': 2, 'z': 2},
        'forum': {'x': 6, 'y': 8, 'w': 4, 'h': 3, 'z': 2},
        'company': {'x': 1, 'y': 10, 'w': 4, 'h': 3, 'z': 1},
        'media': {'x': 5, 'y': 10, 'w': 5, 'h': 3, 'z': 1},
        'timeline': {'x': 10, 'y': 8, 'w': 3, 'h': 5, 'z': 1},
        'image': {'x': 1, 'y': 14 + (index * 2), 'w': 4, 'h': 3, 'z': 1},
        'video': {'x': 5, 'y': 14 + (index * 2), 'w': 4, 'h': 3, 'z': 1},
        'text': {'x': 9, 'y': 14 + (index * 2), 'w': 4, 'h': 2, 'z': 1},
        'stat': {'x': 9, 'y': 16 + (index * 2), 'w': 4, 'h': 2, 'z': 2},
    }
    return dict(defaults.get(module_type, {'x': 1, 'y': 14 + (index * 2), 'w': 4, 'h': 3, 'z': 1}))


def _visual_editor_normalize_modules(modules, portal_kind):
    if not isinstance(modules, list) or not modules:
        modules = list(_visual_editor_default_modules(portal_kind))
    cleaned = []
    for index, item in enumerate(modules):
        if not isinstance(item, dict):
            continue
        module_type = str(item.get('type') or '').strip()
        if not module_type:
            continue
        layout = item.get('layout') if isinstance(item.get('layout'), dict) else {}
        fallback = _visual_editor_default_layout(module_type, index)

        def _layout_value(name, minimum, maximum, fallback_value):
            value = layout.get(name, item.get(name))
            try:
                value = int(value)
            except (TypeError, ValueError):
                value = fallback_value
            return max(minimum, min(maximum, value))

        width = _layout_value('w', 1, 12, fallback['w'])
        x = _layout_value('x', 1, 12, fallback['x'])
        x = min(x, max(1, 13 - width))
        height = _layout_value('h', 1, 12, fallback['h'])
        y = _layout_value('y', 1, 80, fallback['y'])
        z = _layout_value('z', 0, 20, fallback['z'])
        media_urls = normalize_local_media_urls(item.get('media_urls') or [], max_count=12)

        cleaned.append(
            {
                'id': str(item.get('id') or f'module-{uuid.uuid4().hex[:8]}'),
                'type': module_type,
                'title': str(item.get('title') or '').strip(),
                'description': str(item.get('description') or '').strip(),
                **({key: str(item.get(key) or '').strip() for key in ('local_title', 'local_summary')}
                   if portal_kind == 'dev' and module_type == 'products' else {}),
                'enabled': item.get('enabled', True) is not False,
                'order': index + 1,
                'limit': item.get('limit') if str(item.get('limit') or '').strip() else '',
                'size': str(item.get('size') or 'full').strip() or 'full',
                'source': str(item.get('source') or '').strip(),
                'image_url': normalize_local_media_url(item.get('image_url')),
                'video_url': normalize_local_media_url(item.get('video_url')),
                'media_urls': media_urls,
                'cta_text': str(item.get('cta_text') or '').strip(),
                'cta_link': str(item.get('cta_link') or '').strip(),
                'layout': {'x': x, 'y': y, 'w': width, 'h': height, 'z': z},
            }
        )
    return cleaned


def _visual_editor_product_options(portal_kind):
    if portal_kind == 'dev':
        from routes.products_public import _display_product_intro, _display_product_name

        rows = (item for item in products_db if item.get("id")) if isinstance(products_db, list) else ()
        return [dict(id=str(item["id"]), name=_display_product_name(item), intro=_display_product_intro(item))
                for item in sorted(rows, key=lambda p: (p.get("order", 999), p.get("updated_at", "")))]

    options = []
    for product in (products_db if isinstance(products_db, list) else []):
        product_id = str(product.get('id') or '').strip()
        if not product_id:
            continue
        name = _clean_display_text(product.get('name') or product.get('title') or product_id, product_id)
        options.append({'id': product_id, 'name': name})
    return options


def _visual_editor_preview_data():
    return {
        'news': list(get_latest_news(limit=6) or []),
        'welfare': list(get_active_welfare(limit=6) or []),
        'forum': list(get_forum_posts(limit=6) or []),
        'company': get_company_profile(),
    }


def render_site_config_visual_editor(portal_kind, get_csrf_token):
    if portal_kind not in ('player', 'dev'):
        return '<div class="rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-rose-700">未知官网类型</div>'

    from services.authz import can_access_module

    company = get_company_profile()
    portal = get_player_portal_content() if portal_kind == 'player' else get_dev_portal_content()
    modules = _visual_editor_normalize_modules(portal.get('home_modules'), portal_kind)
    product_options = _visual_editor_product_options(portal_kind)
    portal_label = '玩家官网' if portal_kind == 'player' else '开发者官网'
    company_name = _clean_display_text(company.get('company_name') or portal.get('site_name') or '星云游戏站', '星云游戏站')
    return render_template(
        'site_visual_editor.html',
        company_name=company_name,
        portal_kind=portal_kind,
        portal_label=portal_label,
        can_save_editor=can_access_module("system_settings"),
        portal_content=portal,
        modules=modules,
        module_types=[
            {'type': 'hero', 'label': '首页主视觉'},
            {'type': 'products', 'label': '产品入口'},
            {'type': 'news', 'label': '新闻公告'},
            {'type': 'welfare', 'label': '福利中心'},
            {'type': 'forum', 'label': '玩家论坛'},
            {'type': 'company', 'label': '公司简介'},
            {'type': 'media', 'label': '视觉展示'},
            {'type': 'timeline', 'label': '公司历程'},
            {'type': 'image', 'label': '图片模块'},
            {'type': 'video', 'label': '视频模块'},
            {'type': 'text', 'label': '文案模块'},
            {'type': 'stat', 'label': '指标模块'},
        ],
        product_options=product_options,
        preview_data=_visual_editor_preview_data(),
        csrf_token_value=get_csrf_token(),
    )


# API registration alias
visual_editor_normalize_modules = _visual_editor_normalize_modules
