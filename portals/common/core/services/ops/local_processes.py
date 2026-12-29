"""Own local GameServer children by handle and delivery scope, never by port or process name."""
import subprocess
import threading


_lock = threading.RLock()
_children = {}
UNIFIED = "--all"


def scope(node):
    row = node or {}
    return tuple(str(v or "").strip() for v in (
        row.get("project_id"), row.get("env") or row.get("env_key"), row.get("topology_id"),
    ))


def _current(key):
    entry = _children.get(key)
    if entry and entry[1].poll() is not None:
        _children.pop(key)
        return None
    return entry


def owned_pid(key, node):
    with _lock:
        entry = _current(key)
        return entry[1].pid if entry and entry[0] == scope(node) else None


def spawn(key, node, args, **kwargs):
    with _lock:
        game = isinstance(key, str)
        if (_current(key) or (game and _current(UNIFIED))
                or (key == UNIFIED and any(_current(k) for k in list(_children) if isinstance(k, str)))):
            raise ValueError("已有本机进程占用该服务，请先核对所属拓扑")
        process = subprocess.Popen(args, **kwargs)
        _children[key] = scope(node), process
        return process


def stop(key, node, *, child=None):
    """Return False if absent. Refuse foreign or superseded children without sending a signal."""
    with _lock:
        entry = _current(key)
        if not entry:
            return False
        owner, process = entry
        if owner != scope(node) or (child is not None and child is not process):
            raise ValueError("进程属于其他项目、环境或拓扑，已拒绝停止")
        try:
            process.terminate()
            process.wait(timeout=5)
        except ProcessLookupError:
            process.wait(timeout=1)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("无法确认本机子进程已停止，请检查服务日志") from exc
        _children.pop(key)
        return True


def stop_unified(project, env, topology):
    node = {"project_id": project, "env": env, "topology_id": topology}
    with _lock:
        if owned_pid(UNIFIED, node):
            stop(UNIFIED, node)
