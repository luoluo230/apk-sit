"""Task data access wrappers."""

from __future__ import annotations

from copy import deepcopy
from functools import wraps
from typing import Any, Dict, List

from data._store import PROJECT_TASKS_FILE
from models.data import log_audit, can_view_project, can_edit_project
from repositories.admin.shared_documents import edit, read
from repositories.registry.accessors import get_project as _registry_get_project, has_project as _registry_has_project


def has_project(project_id: str) -> bool:
    return _registry_has_project(project_id)


def get_project(project_id: str) -> Dict[str, Any] | None:
    return _registry_get_project(project_id)


def can_view(project_id: str, username: str) -> bool:
    return can_view_project(project_id, username)


def can_edit(project_id: str, username: str) -> bool:
    return can_edit_project(project_id, username)


def list_tasks(project_id: str) -> List[Dict[str, Any]]:
    rows = all_tasks().get(project_id) or []
    return rows if isinstance(rows, list) else []


def all_tasks():
    return read(PROJECT_TASKS_FILE, dict)


def mutate(operation):
    """Serialize the ownership check, task edit and log append across HTTP workers."""
    @wraps(operation)
    def locked(project_id, *args, **kwargs):
        with edit((PROJECT_TASKS_FILE, dict)) as (projects,):
            rows = deepcopy(projects.get(project_id, []))
            result, status = operation(project_id, *args, rows=rows, **kwargs)
            if status == 200:
                projects[project_id] = rows
            return result, status
    return locked


def audit(action: str, target: str) -> None:
    log_audit(action, target)