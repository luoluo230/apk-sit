"""Coalesce agent-list and background observations of one live WebSocket endpoint."""

from threading import Lock
from time import monotonic

_guard = Lock()
_observations = {}


def sample(host, port, path, timeout, handshake):
    # Direct readiness and launch checks always call handshake independently.
    # The polling UI and background sampler may otherwise spend the gateway's
    # entire connection allowance on probes from the portal host.
    key = host, port, path
    with _guard:
        if len(_observations) >= 256:
            for endpoint, entry in list(_observations.items()):
                if not entry.lock.locked() and entry.expires <= monotonic():
                    _observations.pop(endpoint, None)
        entry = _observations.setdefault(key, _Observation())
    with entry.lock:
        if entry.expires <= monotonic():
            entry.ok = handshake(host, port, path=path, timeout_sec=timeout)[0]
            entry.expires = monotonic() + (2 if entry.ok else 0.5)
        return entry.ok


class _Observation:
    def __init__(self):
        self.lock = Lock()
        self.expires = 0
        self.ok = False
