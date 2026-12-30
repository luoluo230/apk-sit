"""Create an unbound node in a free space below the source column."""
from copy import deepcopy
import math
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
    node_id = f"{source['id']}-copy-{uuid.uuid4().hex[:8]}"
    clone.update(id=node_id, server_id=node_id, name=f"{source.get('name') or source['id']} 副本",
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
