# -*- coding: utf-8 -*-
"""Topology registry helpers (extracted from ops.helpers)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from services.ops.constants import OPS_TOPOLOGY_CONTENTS_KEY, OPS_TOPOLOGY_REGISTRY_KEY
from services.ops.storage import _load_json_config, _save_json_config


def node_disabled(node: Dict[str, Any]) -> bool:
    ui = node.get("ui") or {}
    return bool(ui.get("disabled") or node.get("disabled") or str(node.get("bizStatus")).lower() == "disabled")


class TopologyEditConflict(ValueError):
    """The workspace changed mode before an edit reached the server."""


def topology_write():
    # All topology IDs share the system config document, even across projects.
    from data._store import SYSTEM_CONFIG_FILE
    from repositories.admin.shared_documents import serialize_edits
    return serialize_edits(SYSTEM_CONFIG_FILE)


class TopologyChanged(ValueError):
    """An earlier edit committed after this client loaded the graph."""


class TopologyInProgress(ValueError):
    def __init__(self, run):
        self.run_id = run["run_id"]
        action = "启动" if run["op"] == "start" else "停止"
        super().__init__(f"拓扑正在{action}，请等待编排结束后再操作")


def require_idle(scope, *, stopping=False):
    from services.ops.runtime_service import pending_transition

    run = pending_transition(scope)
    if run and not (stopping and run["op"] == "start"):
        raise TopologyInProgress(run)


def require_revision(graph, expected):
    if not isinstance(expected, str):
        raise TopologyChanged("缺少拓扑版本，本次未保存。请刷新后重新核对")
    if expected != ((graph.get("meta") or {}).get("updated_at") or ""):
        raise TopologyChanged("拓扑已更新，本次未保存。请保留草稿，刷新后重新核对")


def require_editable(graph: Dict[str, Any]) -> None:
    require_idle(graph.get("registry") or {})
    meta = graph.get("meta") or {}
    mode = meta.get("workbench_locked_mode") or meta.get("workbench_mode") or "edit"
    if mode != "edit":
        raise TopologyEditConflict("当前拓扑不在编辑模式，请刷新后切换到编辑模式")


def require_edit_mode(graph: Dict[str, Any], expected_revision) -> None:
    require_editable(graph)
    require_revision(graph, expected_revision)


class TopologyMismatch(ValueError):
    """An explicitly requested topology is no longer available in this scope."""

    def __init__(self, topology_id: str):
        self.topology_id = topology_id
        super().__init__("该拓扑已失效，请重新选择")


def _normalize_env_key(value: Any) -> str:
    text = str(value or "").strip().lower()
    alias = {
        "dev": "development",
        "develop": "development",
        "development": "development",
        "test": "testing",
        "testing": "testing",
        "qa": "testing",
        "staging": "staging",
        "pre": "staging",
        "preprod": "staging",
        "pre-release": "staging",
        "prod": "production",
        "production": "production",
        "online": "production",
    }
    return alias.get(text, text or "production")


def _default_env_options() -> List[Dict[str, str]]:
    return [
        {"env_key": "development", "label": "开发环境"},
        {"env_key": "testing", "label": "测试环境"},
        {"env_key": "staging", "label": "预发环境"},
        {"env_key": "production", "label": "生产环境"},
    ]


def _env_label(env_key: str) -> str:
    key = _normalize_env_key(env_key)
    for item in _default_env_options():
        if str(item.get("env_key") or "") == key:
            return str(item.get("label") or key)
    return key or "生产环境"


def _load_topology_registry() -> List[Dict[str, Any]]:
    raw = _load_json_config(OPS_TOPOLOGY_REGISTRY_KEY, [])
    return raw if isinstance(raw, list) else []


def _save_topology_registry(rows: List[Dict[str, Any]]) -> None:
    items = rows if isinstance(rows, list) else []
    _save_json_config(OPS_TOPOLOGY_REGISTRY_KEY, items, description="Ops 拓扑注册表")


def _load_topology_contents() -> Dict[str, Any]:
    raw = _load_json_config(OPS_TOPOLOGY_CONTENTS_KEY, {})
    return raw if isinstance(raw, dict) else {}


def _save_topology_contents(data: Dict[str, Any]) -> None:
    payload = data if isinstance(data, dict) else {}
    _save_json_config(OPS_TOPOLOGY_CONTENTS_KEY, payload, description="Ops 拓扑内容分片")


def _scope_binding_key(topology_id: str, node_id: str) -> str:
    return f"{str(topology_id or '').strip()}::{str(node_id or '').strip()}"


def _topology_content_counts(topology_id: str) -> Tuple[int, int]:
    tid = str(topology_id or "").strip()
    if not tid:
        return 0, 0
    contents = _load_topology_contents()
    topo = contents.get(tid) if isinstance(contents.get(tid), dict) else {}
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    edges = topo.get("edges") if isinstance(topo.get("edges"), list) else []
    return len(nodes), len(edges)


def _runtime_default_topology_id(project_id: str = "", env_key: str = "") -> str:
    pid = str(project_id or "").strip() or "GomeKu"
    env = _normalize_env_key(env_key or "production")
    safe = pid.replace("/", "-").replace(" ", "-").lower() or "default"
    return f"topology-{safe}-{env}-default"
