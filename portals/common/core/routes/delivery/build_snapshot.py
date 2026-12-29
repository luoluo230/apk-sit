from __future__ import annotations
import hashlib
import json
import time
from typing import Any, Dict
from flask import request
from models.data import projects_db
from services.build_history_service import latest_build_for_delivery_line
from services.release.channel_journey_bff import _jenkins_progress_pct
from services.release.release_order_service import find_release_order_for_version, sync_building_release_orders


def _build_snapshot(project_id: str, version_id: str, *, sync: bool = True) -> Dict[str, Any]:
    vid = str(version_id or "").strip()
    env_key = str(request.args.get("env_key") or "").strip()
    plat = str(request.args.get("platform") or "").strip().lower()
    channel_id = str(request.args.get("channel_id") or "").strip()
    version_name = str(request.args.get("version_name") or "").strip()
    if sync and project_id in projects_db:
        try:
            sync_building_release_orders(project_id, actor="build-events")
        except Exception:
            pass
    build: Dict[str, Any] = {}
    if vid or channel_id:
        build = latest_build_for_delivery_line(
            project_id,
            env_key=env_key,
            version_id=vid,
            channel_id=channel_id,
            platform=plat,
            version_name=version_name,
        ) or {}
        if build:
            build = dict(build)
            build["progress_pct"] = _jenkins_progress_pct(build)
            try:
                from services.release.jenkins_step_detection import load_detection_for_build

                build = load_detection_for_build(build)
                if build.get("detection_progress_pct") is not None and build.get("building"):
                    build["progress_pct"] = max(
                        int(build.get("progress_pct") or 0),
                        int(build.get("detection_progress_pct") or 0),
                    )
            except Exception:
                build.setdefault("detection_steps", [])
    order_status = ""
    if vid and project_id in projects_db:
        try:
            order = find_release_order_for_version(project_id, vid) or {}
            order_status = str(order.get("status") or "")
        except Exception:
            order_status = ""
    building = bool(build.get("building")) or order_status == "building"
    return {
        "project_id": project_id,
        "version_id": vid,
        "env_key": env_key,
        "platform": plat,
        "channel_id": channel_id,
        "build": build or None,
        "building": building,
        "order_status": order_status,
        "match_scope": str((build or {}).get("match_scope") or ""),
        "polled_at": time.time(),
    }


def _etag_for_payload(payload: Dict[str, Any]) -> str:
    stable = {key: value for key, value in payload.items() if key != "polled_at"}
    raw = json.dumps(stable, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return f'"{hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]}"'
