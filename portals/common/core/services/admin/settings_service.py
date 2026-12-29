"""Settings service layer."""

from __future__ import annotations

from typing import Any, Dict, Iterable, Tuple

from repositories.admin import settings_repo
from services.admin.envelope import ok


def save_settings(data: Dict[str, Any], setting_keys: Iterable[tuple], username: str) -> Tuple[Dict[str, Any], int]:
    setting_keys = tuple(setting_keys)
    for key, label, vtype, *_ in setting_keys:
        if key in data and vtype == "number":
            value = str(data[key]).strip()
            if not value.isascii() or not value.isdecimal() or not value.strip("0"):
                return {"error": f"{label}必须为正整数"}, 400
    for key, _label, vtype, _default, desc in setting_keys:
        if key not in data:
            continue
        val = data[key]
        if vtype == "boolean":
            val = "true" if str(val).lower() in ("true", "1", "yes") else "false"
        settings_repo.set_value(key, str(val).strip() if val else "", vtype, desc, username)
    settings_repo.audit("system_settings_update", "")
    return ok({}, legacy={"success": True}), 200
