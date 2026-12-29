# -*- coding: utf-8 -*-
"""Dev delivery: ensure topology runtime is active before precheck/publish."""

from __future__ import annotations

import time
import uuid
from typing import Any, Dict

DEFAULT_ENSURE_POLL_SEC = 30.0
POLL_INTERVAL_SEC = 2.0


def ensure_runtime_for_scope(
    project_id: str,
    env_key: str,
    topology_id: str,
    actor: str,
    *,
    poll_sec: float = DEFAULT_ENSURE_POLL_SEC,
) -> Dict[str, Any]:
    """Start runtime when inactive and poll until active or timeout.

    Idempotent: returns immediately when runtime is already active for the scope.
    """
    from services.ops.runtime_service import _runtime_active_for_scope
    from services.ops.storage import _now_iso, _upsert_runtime_run
    from services.ops.topology_registry import (
        _load_scope_agent_bindings,
        _load_scope_service_bindings,
        _load_topology_scoped,
        _project_uses_runtime_topology,
    )
    from services.ops.runtime_orchestrator import _spawn_runtime_start_orchestration
    from services.ops.topology_service import _normalize_env_key

    pid = str(project_id or "").strip()
    env = _normalize_env_key(env_key)
    tid = str(topology_id or "").strip()
    if not pid or not tid:
        return {"active": False, "run_id": "", "started": False, "error": "缺少 project_id 或 topology_id"}

    current = _runtime_active_for_scope(pid, env, tid)
    if current.get("active"):
        return {
            "active": True,
            "run_id": str(current.get("run_id") or ""),
            "started": False,
            "error": "",
        }

    if current.get("reason") == "stop_in_progress":
        return dict(active=False, started=False, run_id=current.get("run_id"), error="正在停止拓扑")
    if current.get("reason") == "start_in_progress":
        return _wait_ready(pid, env, tid, current["run_id"], False, poll_sec)
    from services.ops.diagnostics import _change_freeze_for_project
    if _change_freeze_for_project(pid).get("active"):
        return dict(active=False, started=False, run_id="", error="项目处于变更冻结窗口")
    if not _project_uses_runtime_topology(pid):
        return {
            "active": False,
            "run_id": "",
            "started": False,
            "error": "项目未启用 Runtime 拓扑编排",
        }

    run_id = ""
    try:
        topo = _load_topology_scoped(pid, env, tid)
        row = topo.get("registry") or {}
        if (row.get("topology_id") != tid or row.get("project_id") != pid
                or _normalize_env_key(row.get("env_key")) != env):
            return dict(active=False, started=False, run_id="", error="拓扑与发布项目或环境不匹配")
        topo_nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
        topo_edges = topo.get("edges") if isinstance(topo.get("edges"), list) else []
        if not topo_nodes:
            return {"active": False, "run_id": "", "started": False, "error": "拓扑无可用节点"}

        run_id = "run-" + uuid.uuid4().hex[:12]
        now = _now_iso()
        _upsert_runtime_run(
            {
                "run_id": run_id,
                "project_id": pid,
                "env_key": env,
                "topology_id": tid,
                "op": "start",
                "managed": True,
                "status": "running",
                "created_at": now,
                "updated_at": now,
                "items": [],
                "logs": [],
            }
        )
        _spawn_runtime_start_orchestration(
            run_id,
            pid,
            env,
            tid,
            topo_nodes,
            topo_edges,
            _load_scope_service_bindings(tid),
            _load_scope_agent_bindings(tid),
            str(actor or "system"),
        )
    except Exception as exc:
        if run_id:
            from services.ops.runtime_orchestrator import _runtime_run_patch
            _runtime_run_patch(run_id, status="failed")
        return dict(active=False, started=False, run_id=run_id, error=str(exc))
    return _wait_ready(pid, env, tid, run_id, True, poll_sec)


def _wait_ready(pid, env, tid, run_id, started, poll_sec):
    from services.ops.runtime_service import _runtime_active_for_scope

    deadline = time.monotonic() + max(0.0, float(poll_sec))
    while True:
        current = _runtime_active_for_scope(pid, env, tid)
        if current.get("run_id") != run_id:
            error = "拓扑运行任务已变更，请重新检查"
            break
        if current.get("active"):
            return dict(active=True, run_id=run_id, started=started, error="")
        if current.get("reason") not in ("start_in_progress", "not_ready"):
            error = "拓扑启动失败或已停止，请检查运行日志"
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            error = f"拓扑启动超时（{int(poll_sec)}s）"
            break
        time.sleep(min(POLL_INTERVAL_SEC, remaining))
    return dict(active=False, run_id=run_id, started=started, error=error)
