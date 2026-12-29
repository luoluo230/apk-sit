"""Construct a complete, validated topology in memory before persisting it."""
import uuid

from flask import jsonify
from routes.ops import bp, deps as ops_helpers


class InvalidBlueprint(ValueError):
    pass


@bp.errorhandler(InvalidBlueprint)
def blueprint_error(error):
    missing = str(error) == "blueprint_not_found"
    return jsonify(ok=False, error=str(error),
                   message="蓝图已失效，请重新选择" if missing else "蓝图配置有误，请重新选择"), 404 if missing else 400


def empty_diagram():
    return {"nodes": [], "edges": [], "meta": {
        "viewport": {"x": 0, "y": 0, "zoom": 1}, "version": 1,
        "updated_at": ops_helpers._now_iso(), "layout_mode": "structured",
    }}


def _blueprint_plan(bid):
    definition = next((b for b in ops_helpers._load_topology_blueprints()
                       if isinstance(b, dict) and b.get("blueprint_id") == bid), None)
    if not definition:
        raise InvalidBlueprint("blueprint_not_found")
    nodes = definition.get("nodes")
    edges = definition.get("edges", [])
    if not isinstance(nodes, list) or not nodes or not isinstance(edges, list):
        raise InvalidBlueprint("invalid_blueprint")
    presets = {p.get("preset_id"): p for p in ops_helpers._load_node_presets() if isinstance(p, dict)}
    plan = {}
    for entry in nodes:
        if not isinstance(entry, dict):
            raise InvalidBlueprint("invalid_blueprint_node")
        pid = str(entry.get("preset_id") or "").strip()
        count = str(entry.get("count", 1))
        if not pid or pid not in presets or pid in plan or not count.isdecimal() or len(count) > 2 or not 1 <= int(count) <= 20:
            raise InvalidBlueprint("invalid_blueprint_node")
        plan[pid] = (presets[pid], int(count))
    for edge in edges:
        rel = ops_helpers._normalize_blueprint_edge_rel(edge)
        if (not rel or rel["from"] not in plan or rel["to"] not in plan or rel["from"] == rel["to"]
                or rel["mode"] not in {"each_to_all", "each_to_first", "indexed", "round_robin"}):
            raise InvalidBlueprint("invalid_blueprint_edge")
    return plan, edges


def populate_blueprint(topo, bid, project_id, env_key, owner):
    plan, plan_edges = _blueprint_plan(bid)
    existing_ids = {n["id"] for n in topo["nodes"]}
    created_node_ids = []
    created_by_preset = {}
    for preset_id, (preset, count) in plan.items():
        for idx in range(count):
            new_id = f"{preset_id}-{uuid.uuid4().hex[:6]}"
            while new_id in existing_ids:
                new_id = f"{preset_id}-{uuid.uuid4().hex[:6]}"
            existing_ids.add(new_id)
            role = str(preset.get("role") or "business")
            node_kind = ops_helpers._infer_node_kind(role, str(preset.get("kind") or ""))
            contract = ops_helpers._load_node_contract(preset_id) or {}
            default_port = int(preset.get("default_port") or contract.get("default_port") or 0)
            daemon_defaults = ops_helpers._contract_daemon_defaults(preset_id, default_port) if preset_id else {}
            created_node_ids.append(new_id)
            created_by_preset.setdefault(preset_id, []).append(new_id)
            remote_ui = {"port": default_port} if default_port > 0 else {}
            network_ui = {"endpoints": [f"127.0.0.1:{default_port}"]} if default_port > 0 else {}
            node_ports = ops_helpers._gateway_blueprint_ports() if preset_id == "gateway_http" else ops_helpers._normalize_ports(node_kind, None)
            topo["nodes"].append(
                {
                    "id": new_id,
                    "name": f"{str(preset.get('name') or preset_id)}-{idx + 1}",
                    "server_id": new_id,
                    "preset_id": preset_id,
                    "project_id": project_id,
                    "env": env_key,
                    "role": role,
                    "kind": node_kind,
                    "desc": str(preset.get("default_desc") or ""),
                    "bizStatus": "normal",
                    "owner": owner,
                    "daemon_profile": str(preset.get("daemon_profile") or ""),
                    "daemon_start_cmd": str(daemon_defaults.get("StartCommand") or ""),
                    "daemon_stop_cmd": str(daemon_defaults.get("StopCommand") or ""),
                    "daemon_port": default_port,
                    "x": 160.0,
                    "y": 160.0,
                    "tags": [str(preset.get("category") or ""), role],
                    "ui": {
                        "x": 160.0,
                        "y": 160.0,
                        "w": 220,
                        "h": 90,
                        "color": "#0f172a",
                        "locked": False,
                        "ports": node_ports,
                        "remote": remote_ui,
                        "network": network_ui,
                    },
                }
            )

    ops_helpers._layout_blueprint_nodes_by_layer(topo, created_node_ids)
    ops_helpers._apply_topology_blueprint_edges(topo, created_by_preset, plan_edges)
    return created_node_ids
