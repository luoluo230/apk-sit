"""Notify the project page of probe changes without exposing other projects' payloads."""
import queue

from flask import Response, jsonify

from routes.ops import bp, deps as ops_helpers
from services.authz import admin_required


def _events():
    updates = queue.Queue(maxsize=64)
    with ops_helpers._sse_sub_lock:
        ops_helpers._sse_subscribers.append(updates)
    try:
        yield ": connected\n\n"
        while True:
            try:
                updates.get(timeout=10)
            except queue.Empty:
                yield ": heartbeat\n\n"
                continue
            # The client reads authorized state through the project-scoped agents API.
            yield "event: change\ndata: {}\n\n"
    finally:
        with ops_helpers._sse_sub_lock:
            if updates in ops_helpers._sse_subscribers:
                ops_helpers._sse_subscribers.remove(updates)


@bp.route("/api/ops-platform/agents/stream")
@admin_required("gm_ops")
def ops_platform_agents_stream():
    if not ops_helpers._allow_ops_view():
        return jsonify({"ok": False, "error": "forbidden"}), 403
    ops_helpers._ensure_probe_bg_started()
    return Response(
        _events(), mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
