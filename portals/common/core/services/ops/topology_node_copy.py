"""Create an unbound node in a free space below the source column."""
from copy import deepcopy
import math
import re
import uuid


def _bounds(node):
    ui = node.get("ui") or {}
    left = float(ui.get("x", node.get("x")) or 0)
    top = float(ui.get("y", node.get("y")) or 0)
    width = max(float(ui.get("w") or 240), 160)
    height = max(float(ui.get("h") or 136), 136)
    return left, top, left + width, top + height


def copy_node(source, nodes):
    clone = deepcopy(source)
    used = {str(row.get(key) or "").casefold() for row in nodes for key in ("id", "server_id")}
    node_id = f"copy-{uuid.uuid4().hex[:16]}"
    while node_id in used:
        node_id = f"copy-{uuid.uuid4().hex[:16]}"
    title = re.sub(r" 副本(?: [0-9]+)?$", "", source.get("name") or source["id"])
    labels = {row.get("name") for row in nodes}
    name = f"{title} 副本"
    index = 1
    while name in labels:
        index += 1
        name = f"{title} 副本 {index}"
    for key in ("base_url", "ops_base_url", "ops_read_key", "ops_write_key", "ops_actor",
                "ops_role", "username", "password", "agent_id", "service_id"):
        clone.pop(key, None)
    clone.update(id=node_id, server_id=node_id, name=name,
                 daemon_port=0, daemon_start_cmd="", daemon_stop_cmd="")
    left, _, right, bottom = _bounds(source)
    for other in nodes:
        x, _, end, base = _bounds(other)
        if end + 24 > left and x < right + 24:
            bottom = max(bottom, base)
    y = math.ceil((bottom + 48) / 20) * 20
    ui = clone.setdefault("ui", {})
    ui.update(x=left, y=y, network={"endpoints": []}, remote={"port": 0})
    clone.update(x=left, y=y)
    return clone
