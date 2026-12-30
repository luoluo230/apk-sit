# -*- coding: utf-8 -*-
"""项目测试设备：按阶段（开发/测试/线上）绑定 device_id。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from models.data import DATA_DIR
from repositories.admin.shared_documents import edit, read

TEST_DEVICES_FILE = DATA_DIR + "/project_test_devices.json"
VALID_STAGES = ("dev", "test", "production")


STALE = "设备已变更，请刷新后重新选择"


def list_devices(project_id: str) -> List[Dict[str, Any]]:
    pid = (project_id or "").strip()
    if not pid:
        return []
    rows = read(TEST_DEVICES_FILE, dict, empty_if_absent=True).get(pid) or []
    return [dict(x) for x in rows if isinstance(x, dict)]


def find_device(project_id: str, device_id: str) -> Optional[Dict[str, Any]]:
    needle = (device_id or "").strip()
    if not needle:
        return None
    for row in list_devices(project_id):
        if (row.get("device_id") or "").strip() == needle:
            return row
    return None


def resolve_stage_for_device(project_id: str, device_id: str) -> Optional[str]:
    row = find_device(project_id, device_id)
    if not row:
        return None
    stage = (row.get("stage") or "dev").strip() or "dev"
    return stage if stage in VALID_STAGES else "dev"


def save_device(project_id: str, payload: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[str]]:
    pid = (project_id or "").strip()
    if not pid:
        return {}, "缺少 project_id"
    fields = ("device_id", "stage", "platform", "label", "notes", "id", "expected_updated_at")
    if not isinstance(payload, dict) or any(not isinstance(payload.get(key, ""), str) for key in fields):
        return {}, "设备信息格式无效"
    with edit((TEST_DEVICES_FILE, dict)) as (data,):
        return _save(data, pid, payload)


def _save(data, pid, payload):
    device_id = (payload.get("device_id") or "").strip()
    if not device_id:
        return {}, "设备 ID 不能为空"
    stage = (payload.get("stage") or "dev").strip() or "dev"
    if stage not in VALID_STAGES:
        return {}, "阶段无效"
    platform = (payload.get("platform") or "android").strip().lower()
    if platform not in ("android", "ios"):
        return {}, "设备平台无效"
    label = (payload.get("label") or "").strip()
    notes = (payload.get("notes") or "").strip()
    record_id = (payload.get("id") or "").strip()

    rows = data.get(pid, [])
    if not isinstance(rows, list):
        return {}, "设备记录格式错误"
    now = datetime.now().isoformat()
    out: Dict[str, Any]

    if record_id:
        idx = next((i for i, x in enumerate(rows) if (x.get("id") or "") == record_id), -1)
        if idx < 0:
            return {}, "设备记录不存在"
        if "expected_updated_at" in payload and payload["expected_updated_at"] != rows[idx].get("updated_at", ""):
            return {}, STALE
        dup = next(
            (
                x
                for x in rows
                if (x.get("device_id") or "").strip() == device_id and (x.get("id") or "") != record_id
            ),
            None,
        )
        if dup:
            return {}, "设备 ID 已存在"
        rows[idx].update(
            {
                "device_id": device_id,
                "platform": platform,
                "stage": stage,
                "label": label,
                "notes": notes,
                "updated_at": now,
            }
        )
        out = dict(rows[idx])
    else:
        if any((x.get("device_id") or "").strip() == device_id for x in rows):
            return {}, "设备 ID 已存在"
        out = {
            "id": str(uuid.uuid4())[:8],
            "device_id": device_id,
            "platform": platform,
            "stage": stage,
            "label": label,
            "notes": notes,
            "created_at": now,
            "updated_at": now,
        }
        rows.append(out)

    data[pid] = rows
    return out, None


def delete_device(project_id: str, record_id: str, expected_updated_at=None) -> Optional[str]:
    pid = (project_id or "").strip()
    rid = (record_id or "").strip()
    if not pid or not rid:
        return "参数无效"
    with edit((TEST_DEVICES_FILE, dict)) as (data,):
        rows = data.get(pid, [])
        if not isinstance(rows, list):
            return "设备记录格式错误"
        for index, row in enumerate(rows):
            if row.get("id") == rid:
                if expected_updated_at is not None and expected_updated_at != row.get("updated_at", ""):
                    return STALE
                rows.pop(index)
                return None
        return "设备记录不存在"
