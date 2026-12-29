"""Reports data access wrappers."""

from __future__ import annotations

from typing import Any, Dict, List

from data._store import EXPORT_RECORDS_FILE, REPORT_TEMPLATES_FILE, load_document
from repositories.admin import shared_documents
from models.data import (
    report_templates_db,
    export_records_db,
    log_audit,
    resolve_project_id,
    download_stats,
    load_download_events,
    extract_project_name,
    extract_version_from_filename,
)


def list_templates() -> List[Dict[str, Any]]:
    return load_document(REPORT_TEMPLATES_FILE, [])


def list_exports():
    return load_document(EXPORT_RECORDS_FILE, [])


def append_template(item: Dict[str, Any]) -> None:
    report_templates_db[:] = shared_documents.append(REPORT_TEMPLATES_FILE, item)


def find_template(template_id: str) -> Dict[str, Any] | None:
    return next((t for t in list_templates() if t.get("id") == template_id), None)


def append_export_record(item: Dict[str, Any]) -> None:
    export_records_db[:] = shared_documents.append(EXPORT_RECORDS_FILE, item)


def audit(action: str, target: str) -> None:
    log_audit(action, target)


def resolve_project(project_ref: str) -> str:
    return resolve_project_id(project_ref) or ""


def download_stats_items():
    return download_stats.items()


def load_events() -> List[Dict[str, Any]]:
    return load_download_events()


def parse_project(filename: str) -> str:
    return extract_project_name(filename)


def parse_version(filename: str) -> str:
    return extract_version_from_filename(filename)
