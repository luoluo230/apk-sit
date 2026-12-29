"""Channel data access wrappers."""

from __future__ import annotations

from typing import Any, Dict, List

from models.data import log_audit
from repositories.registry.channel_repo import get_channel_repository
from repositories.registry.accessors import list_all_project_versions
from repositories.registry.accessors import list_channels as _registry_list_channels
from repositories.registry.accessors import replace_all_channels


def list_channels() -> List[Dict[str, Any]]:
    return _registry_list_channels()


def get(channel_id: str) -> Dict[str, Any] | None:
    return get_channel_repository().get(channel_id)


def create(payload: Dict[str, Any]) -> bool:
    return get_channel_repository().create(payload["id"], payload)


def update(payload: Dict[str, Any]) -> bool:
    return get_channel_repository().update(payload["id"], payload)


def delete(channel_id: str) -> bool:
    return get_channel_repository().delete(channel_id)


def audit(action: str, target: str) -> None:
    log_audit(action, target)


def replace_channels(channels: List[Dict[str, Any]]) -> None:
    replace_all_channels(channels if isinstance(channels, list) else [])


def version_project_ids_using_channel(channel_id: str) -> List[str]:
    project_ids: List[str] = []
    for pid, versions in list_all_project_versions().items():
        rows = versions or []
        if any(
            str(row.get("channel_id") or row.get("channel") or "").strip() == channel_id
            for row in rows if isinstance(row, dict)
        ):
            project_ids.append(str(pid))
    return project_ids
