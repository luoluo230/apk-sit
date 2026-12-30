"""Per-account files and transactional workspace collections."""
import hashlib
from pathlib import Path
import re

from config import Config, DATA_DIR
from repositories.admin import shared_documents
from utils import _document_store_module

COLLECTIONS = {"notes.json", "credentials.json", "bookmarks.json"}


def directory(username):
    if not isinstance(username, str) or not username.strip():
        raise ValueError("Missing workspace owner")
    root = Path(getattr(Config, "WORKSPACE_BASE_DIR", None) or Path(DATA_DIR) / "workspaces")
    if not root.is_absolute():
        root = Path(__file__).resolve().parents[2] / root
    # Keep existing ASCII directories. A separate namespace cannot collide with a legacy account.
    if (re.fullmatch(r"[a-zA-Z0-9_.-]+", username) and not username.endswith(".")
            and not reserved(username)):
        target = root / username
    else:
        target = root / "@accounts-v2" / hashlib.sha256(username.encode("utf8")).hexdigest()
    if not target.resolve().is_relative_to(root.resolve()) or target.is_symlink():
        raise ValueError("Invalid workspace directory")
    return target


def reserved(name):
    return bool(re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]", name.split(".")[0].rstrip(), re.I))


def file_allowed(name):
    return (bool(name) and name == name.strip() and not name.endswith(".")
            and not name.startswith(".") and len(name.encode("utf8")) <= 240
            and not re.search(r'[<>:"/\\|?*\x00-\x1f]', name) and not reserved(name)
            and name.casefold() not in COLLECTIONS)


def collection(username, kind):
    filename = kind + ".json"
    if filename not in COLLECTIONS:
        raise ValueError("Unknown workspace collection")
    owner = directory(username)
    # Relative DB keys cannot span Windows volumes. Never fall back to a bare filename.
    if _document_store_module() is not None and owner.drive.lower() != Path(DATA_DIR).drive.lower():
        owner = Path(DATA_DIR) / "workspace-documents" / hashlib.sha256(username.encode("utf8")).hexdigest()
    return str(owner / filename)


def read(username, kind):
    return shared_documents.read(collection(username, kind), empty_if_absent=True)


def edit(username, kind):
    return shared_documents.edit((collection(username, kind), list))


def append(username, kind, item):
    shared_documents.append(collection(username, kind), item)


def remove(username, kind, item_id, version=None):
    with edit(username, kind) as (items,):
        for index, item in enumerate(items):
            if item.get("id") == item_id:
                if version is not None and version != item.get("updated_at", ""):
                    return 409
                del items[index]
                return 200
    return 404
