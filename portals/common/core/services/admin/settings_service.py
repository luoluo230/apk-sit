"""Settings service layer."""

from __future__ import annotations

from urllib.parse import urlsplit
from typing import Any, Dict, Iterable, Tuple

from repositories.admin import settings_repo
from services.admin.envelope import ok


def save_settings(data: Dict[str, Any], setting_keys: Iterable[tuple], username: str) -> Tuple[Dict[str, Any], int]:
    if not isinstance(data, dict):
        return {"error": "配置格式不正确"}, 400
    changes = {}
    for key, label, vtype, _, description in setting_keys:
        if key not in data:
            continue
        value = str(data[key]).strip()
        if vtype == "number":
            if not value.isascii() or not value.isdecimal() or not value.strip("0") or len(value) > 15:
                return {"error": f"{label}必须为正整数且不超过 15 位"}, 400
            if key == "PASSWORD_MIN_LENGTH" and not 4 <= int(value) <= 65536:
                return {"error": "密码最小长度应在 4 至 65536 之间"}, 400
            value = str(int(value))
        elif vtype == "boolean":
            if value.lower() not in ("true", "false", "yes", "no", "1", "0"):
                return {"error": f"{label}的开关值无效"}, 400
            value = "true" if value.lower() in ("true", "1", "yes") else "false"
        elif key == "webhook_url" and value:
            try:
                url = urlsplit(value)
                valid = (url.scheme in ("http", "https") and url.hostname and url.port != 0
                         and not any(char.isspace() for char in value))
            except ValueError:
                valid = False
            if not valid:
                return {"error": "请输入有效的 HTTP 或 HTTPS 地址"}, 400
        changes[key] = value, vtype, description
    if not changes or set(data) != changes.keys():
        return {"error": "请提交有效的配置项"}, 400
    settings_repo.apply(changes, username)
    settings_repo.audit("system_settings_update", "、".join(changes))
    return ok({}, legacy={"success": True}), 200
