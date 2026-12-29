# -*- coding: utf-8 -*-
"""Build status poll + SSE endpoints for journey pages."""

from __future__ import annotations

from routes.delivery.build_snapshot import _build_snapshot, _etag_for_payload

import json
import time

from flask import stream_with_context, Response, jsonify, make_response, request

from models.data import projects_db
from routes.delivery.project_access import delivery_access


def register_build_events_routes(bp) -> None:
    @bp.route("/api/projects/<project_id>/build-events")
    @delivery_access
    def build_events_poll(project_id: str):
        if project_id not in projects_db:
            return jsonify({"ok": False, "error": "项目不存在"}), 404
        version_id = str(request.args.get("version_id") or "").strip()
        if not version_id:
            return jsonify({"ok": False, "error": "version_id 必填"}), 400
        snapshot = _build_snapshot(project_id, version_id, sync=True)
        etag = _etag_for_payload(snapshot)
        if request.headers.get("If-None-Match") == etag:
            resp = make_response("", 304)
            resp.headers["ETag"] = etag
            resp.headers["Cache-Control"] = "no-cache"
            return resp
        resp = make_response(jsonify({"ok": True, "data": snapshot}))
        resp.headers["ETag"] = etag
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @bp.route("/api/projects/<project_id>/build-events/stream")
    @delivery_access
    def build_events_stream(project_id: str):
        if project_id not in projects_db:
            return jsonify({"ok": False, "error": "项目不存在"}), 404
        version_id = str(request.args.get("version_id") or "").strip()
        if not version_id:
            return jsonify({"ok": False, "error": "version_id 必填"}), 400

        def _generate():
            last_etag = ""
            idle_ticks = 0
            while idle_ticks < 40:
                snapshot = _build_snapshot(project_id, version_id, sync=True)
                etag = _etag_for_payload(snapshot)
                if etag != last_etag:
                    last_etag = etag
                    yield f"event: build\ndata: {json.dumps(snapshot, ensure_ascii=False)}\n\n"
                    idle_ticks = 0
                else:
                    idle_ticks += 1
                    yield f": heartbeat {int(time.time())}\n\n"
                if not snapshot.get("building"):
                    yield f"event: done\ndata: {json.dumps({'building': False, 'version_id': version_id}, ensure_ascii=False)}\n\n"
                    break
                time.sleep(3)

        return Response(
            stream_with_context(_generate()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )
