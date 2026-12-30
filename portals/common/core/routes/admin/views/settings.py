# -*- coding: utf-8 -*-
"""Admin system settings page."""

import html
import sys
from datetime import date, timedelta

from config import Config, DATA_DIR
from models.data import get_system_config

DEFAULT_SYSTEM_KEYS = [
    ("LOGIN_ATTEMPTS_LIMIT", "登录失败次数上限", "number", "5", "达到上限后暂时锁定来源 IP"),
    ("LOGIN_LOCKOUT_MINUTES", "锁定时长（分钟）", "number", "15", "锁定期间禁止登录"),
    ("AUDIT_LOG_RETENTION_DAYS", "操作日志保留天数", "number", "365", "查看到期日志，不自动删除"),
    ("NOTIFICATION_SITE_ENABLED", "站内通知开关", "boolean", "true", "是否开启站内通知"),
    ("PASSWORD_MIN_LENGTH", "密码最小长度", "number", "6", "新建/重置密码时的最小长度"),
    ("REQUIRE_APPROVAL_FOR_DELETE", "高危操作需审批", "boolean", "false", "删除项目、版本、Jenkins 实例前需审批"),
    ("webhook_url", "Webhook URL", "string", "", "留空保留原地址，勾选清除后停用推送"),
    ("USE_SQLITE", "启用 SQLite", "boolean", "false", "启用审计双写，主库由部署环境指定"),
]


def password_min_length():
    v = get_system_config("PASSWORD_MIN_LENGTH")
    try:
        return max(4, int(v)) if v is not None and str(v).strip() else 6
    except (ValueError, TypeError):
        return 6


def render_settings_page():
    from models import db
    from services.ops.storage import _use_sqlite

    backend = "PostgreSQL" if db.__name__.endswith("db_postgres") else "SQLite"
    ops_storage = backend if _use_sqlite() else "配置文档"
    rows = []
    for key, label, kind, default, description in DEFAULT_SYSTEM_KEYS:
        value = get_system_config(key, getattr(Config, key, default))
        title = html.escape(label)
        hint = html.escape(description)
        if key == "webhook_url":
            status = "已配置，输入新地址可替换" if value else "未配置"
            control = (
                f'<input id="cfg-{key}" type="password" name="{key}" autocomplete="new-password" placeholder="{status}">'
                f'<label class="clear-hook"{"" if value else " hidden"}><input type="checkbox" id="clearWebhook">清除地址</label>'
            )
        elif kind == "boolean":
            forced = key == "USE_SQLITE" and getattr(Config, "USE_SQLITE", False)
            checked = forced or str(value).lower() in ("true", "1", "yes")
            if key == "USE_SQLITE":
                caption = "部署环境已启用审计双写" if forced else "审计双写与运维存储"
                policy = "部署环境已固定启用数据库存储。" if forced else "运维专用配置优先。此开关不迁移历史记录。"
                hint = f"""
                  <details>
                    <summary>{caption} · 环境信息</summary>
                    <p>主库　{backend}（部署时指定）</p>
                    <p>运维记录　{ops_storage}</p>
                    <p>{policy}</p>
                    <p>Python {sys.version.split()[0]}</p>
                    <p>数据目录　{html.escape(str(DATA_DIR))}</p>
                    <p>APK 目录　{html.escape(str(Config.APK_DIR))}</p>
                  </details>"""
            control = (
                f'<input id="cfg-{key}" type="checkbox" role="switch" name="{key}"'
                f'{" checked" if checked else ""}{" disabled" if forced else ""}>'
            )
        else:
            if key == "PASSWORD_MIN_LENGTH":
                value = password_min_length()
            if key == "AUDIT_LOG_RETENTION_DAYS" and str(value).isdecimal() and len(str(value)) <= 15:
                today = date.today()
                limit = today - timedelta(days=min(today.toordinal() - 1, int(value)))
                hint = f'<a href="/admin/audit-log?date_to={limit.isoformat()}">查看到期日志</a>不自动删除'
            minimum = 4 if key == "PASSWORD_MIN_LENGTH" else 1
            control = (
                f'<input id="cfg-{key}" type="number" name="{key}" required '
                f'value="{html.escape(str(value))}" min="{minimum}">'
            )
        rows.append(f'<tr><td><label for="cfg-{key}">{title}</label></td><td>{control}</td>'
                    f'<td>{hint}</td></tr>')
    return f"""
    <link rel="stylesheet" href="/static/admin/records.css?v=20261230-2">
    <link rel="stylesheet" href="/static/admin/settings.css?v=20261230-4">
    <section class="record-page system-config">
      <div class="record-heading"><h1>系统设置</h1></div>
      <form id="settingsForm" class="record-card">
        <h2>登录与安全</h2>
        <div class="record-scroll">
          <table aria-label="登录与安全">
            <thead><tr><th>配置项</th><th>值</th><th>说明</th></tr></thead>
            <tbody>{''.join(rows)}</tbody>
          </table>
        </div>
        <div class="settings-footer">
          <span role="alert" id="settingsError"></span>
          <button type="submit" class="record-btn primary" disabled>保存设置</button>
        </div>
      </form>
    </section>
    <script src="/static/admin/settings.js?v=20261230-3"></script>
    """
