# -*- coding: utf-8 -*-
"""System configuration and user task plans."""

from datetime import datetime

from flask import session

from repositories.admin import shared_documents
from data._store import (
    SYSTEM_CONFIG_FILE,
    USER_TASK_PLANS_FILE,
    load_document,
    save_document,
)

system_config_db = load_document(SYSTEM_CONFIG_FILE, {})
user_task_plans_db = load_document(USER_TASK_PLANS_FILE, {})


def save_system_config():
    save_document(SYSTEM_CONFIG_FILE, system_config_db)


def save_user_task_plans():
    save_document(USER_TASK_PLANS_FILE, user_task_plans_db)


def get_system_config(key, default=None):
    """读取系统配置项。"""
    item = shared_documents.read(SYSTEM_CONFIG_FILE, dict, empty_if_absent=True).get(key)
    if not item or not isinstance(item, dict):
        return default
    return item.get('value', default)


def set_system_config(key, value, value_type='string', description='', username=''):
    """写入系统配置项。"""
    update_system_config({key: (value, value_type, description)}, username)


def update_system_config(changes, username):
    """Merge only submitted keys under the same document lock on all portal workers."""
    when = datetime.now().isoformat()
    actor = username or session.get("user", "")
    with shared_documents.edit((SYSTEM_CONFIG_FILE, dict)) as (record,):
        for key, (value, value_type, description) in changes.items():
            record[key] = {
                "value": value, "type": value_type, "description": description,
                "updated_at": when, "updated_by": actor,
            }
    system_config_db.update(record)


def get_task_plan_key(project_id, task_id):
    return '%s:%s' % (project_id or '', task_id or '')


def set_task_plan(username, project_id, task_id, plan_type):
    """设置任务规划类型：today_todo, today_done, tomorrow_plan, backlog"""
    if not username:
        return
    with shared_documents.edit((USER_TASK_PLANS_FILE, dict)) as (users,):
        plans = users.setdefault(username, {})
        key = get_task_plan_key(project_id, task_id)
        if plan_type:
            plans[key] = plan_type
        else:
            plans.pop(key, None)


def task_plans_for_user(username):
    return shared_documents.read(USER_TASK_PLANS_FILE, dict).get(username) or {}


def get_task_plan(username, project_id, task_id):
    """获取任务规划类型"""
    plans = task_plans_for_user(username)
    return plans.get(get_task_plan_key(project_id, task_id), '')
