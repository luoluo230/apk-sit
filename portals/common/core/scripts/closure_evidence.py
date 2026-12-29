#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Helpers for Plan Closure evidence JSON files."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
EVIDENCE_ROOT = os.path.join(ROOT, "docs", "evidence")


def _today_dir() -> str:
    day = datetime.now().strftime("%Y-%m-%d")
    path = os.path.join(EVIDENCE_ROOT, day)
    os.makedirs(path, exist_ok=True)
    return path


def evidence_path(gap_id: str, day: Optional[str] = None) -> str:
    gid = str(gap_id or "").strip().replace("/", "_")
    if day:
        return os.path.join(EVIDENCE_ROOT, day, f"{gid}.json")
    return os.path.join(_today_dir(), f"{gid}.json")


def write_evidence(
    gap_id: str,
    *,
    command: str,
    exit_code: int,
    status: str = "DONE",
    artifact_paths: Optional[List[str]] = None,
    notes: str = "",
) -> str:
    path = evidence_path(gap_id)
    resolved_status = status
    if exit_code != 0 and status == "DONE":
        resolved_status = "FAIL"
    payload: Dict[str, Any] = {
        "gap_id": gap_id,
        "status": resolved_status,
        "timestamp": datetime.now(timezone.utc).astimezone().isoformat(),
        "command": command,
        "exit_code": exit_code,
        "artifact_paths": artifact_paths or [os.path.relpath(path, ROOT).replace("\\", "/")],
        "notes": notes,
    }
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    return path


def load_latest_evidence(gap_id: str) -> Optional[Dict[str, Any]]:
    gid = str(gap_id or "").strip().replace("/", "_")
    source = os.getenv("RELEASE_EVIDENCE_ROOT") or EVIDENCE_ROOT
    if not os.path.isdir(source):
        return None
    candidates: List[str] = []
    for day in sorted(os.listdir(source), reverse=True):
        p = os.path.join(source, day, f"{gid}.json")
        if os.path.isfile(p):
            candidates.append(p)
    if not candidates:
        return None
    with open(candidates[0], "r", encoding="utf-8") as fp:
        return json.load(fp)


def _valid_success(row: Dict[str, Any]) -> bool:
    code = row.get("exit_code")
    command = row.get("command")
    if type(code) is not int or code != 0 or not isinstance(command, str) or not command.strip():
        return False
    timestamp = row.get("timestamp")
    if not isinstance(timestamp, str):
        return False
    try:
        parsed = datetime.fromisoformat(timestamp[:-1] + "+00:00" if timestamp.endswith("Z") else timestamp)
    except ValueError:
        return False
    return parsed.utcoffset() is not None


def evidence_status(gap_id: str) -> str:
    try:
        row = load_latest_evidence(gap_id)
    except (ValueError, OSError):
        return "FAIL"
    if row is None:
        return "MISSING"
    if not isinstance(row, dict) or row.get("gap_id") != gap_id:
        return "FAIL"
    status = str(row.get("status") or "MISSING").upper()
    if status == "DONE" and not _valid_success(row):
        return "FAIL"
    return status
