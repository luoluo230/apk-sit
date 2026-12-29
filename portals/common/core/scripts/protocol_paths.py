"""Locate the paired Unity client and server without assuming a drive letter."""
import os
from pathlib import Path


def protocol_paths(root):
    base = Path(root)
    if (base / "Client" / "Assets").is_dir():
        client, server = base / "Client", base / "Server"
    elif base.name.lower() == "client" and (base.parent / "Server").is_dir():
        client, server = base, base.parent / "Server"
    else:
        client, server = base, base / "game-server"
    return (
        client / "Assets/Src/Protocols/protocols.json",
        server / "shared/Protocols/Generated/ProtocolDictionary.cs",
    )


def configured_protocol_paths():
    root = os.getenv("MACLIENT_ROOT") or Path(__file__).resolve().parents[5] / "maclient"
    return tuple(map(str, protocol_paths(root)))
