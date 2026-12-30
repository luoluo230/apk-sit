"""Serialize changes to existing portal JSON documents on both database engines."""

from contextlib import contextmanager
from datetime import datetime
import json
from threading import RLock

from config import Config
from utils import _document_store_module, _json_document_key, load_json, write_json_file

_file_lock = RLock()


def read(path, factory=list, *, empty_if_absent=False):
    db = _document_store_module()
    if db is None:
        return load_json(path, factory())
    key = _json_document_key(path)
    result = db.get_json_document(key, None)
    if result is None and empty_if_absent:
        if not db.has_json_document(key):
            return factory()
        # A writer may have initialized this document after our first read.
        result = db.get_json_document(key, None)
    if not isinstance(result, factory):
        raise ValueError("Missing or invalid administration document")
    return result


@contextmanager
def edit(*documents):
    """Lock before loading. Commit the changed documents together or roll back all."""
    db = _document_store_module()
    if db is None:
        with _file_lock:
            values = [read(path, factory) for path, factory in documents]
            yield values
            for (path, _), value in zip(documents, values):
                write_json_file(path, value)
        return

    db.init_db()
    keys = [_json_document_key(path) for path, _ in documents]
    originals = {}
    values = {}
    with db.get_cursor() as cur:
        for key, (_, factory) in sorted(zip(keys, documents)):
            # The INSERT also takes the SQLite writer lock before the first read.
            cur.execute("INSERT INTO json_documents (document_key, payload, updated_at) "
                        "VALUES (?, ?, ?) ON CONFLICT(document_key) DO NOTHING",
                        (key, json.dumps(factory()), datetime.now().isoformat()))
            lock = " FOR UPDATE" if db.__name__.endswith("db_postgres") else ""
            cur.execute("SELECT payload FROM json_documents WHERE document_key=?" + lock, (key,))
            originals[key] = cur.fetchone()["payload"]
            values[key] = json.loads(originals[key])
            if not isinstance(values[key], factory):
                raise ValueError("Invalid administration document")
        yield [values[key] for key in keys]
        for key, value in values.items():
            payload = json.dumps(value, ensure_ascii=False)
            if payload != originals[key]:
                cur.execute("UPDATE json_documents SET payload=?, updated_at=? WHERE document_key=?",
                            (payload, datetime.now().isoformat(), key))
    if getattr(Config, "SQLITE_MIRROR_JSON", False):
        with _file_lock:
            for path, factory in documents:
                write_json_file(path, read(path, factory))


@contextmanager
def serialize_edits(path):
    """Lock before reading a document that nested repository operations update."""
    db = _document_store_module()
    if db is None:
        with _file_lock:
            yield
        return
    db.init_db()
    key = _json_document_key(path)
    with db.get_cursor() as cur:
        cur.execute("INSERT INTO json_documents (document_key, payload, updated_at) "
                    "VALUES (?, ?, ?) ON CONFLICT(document_key) DO NOTHING",
                    (key, "{}", datetime.now().isoformat()))
        if db.__name__.endswith("db_postgres"):
            cur.execute("SELECT document_key FROM json_documents WHERE document_key=? FOR UPDATE", (key,))
            cur.fetchone()
        yield


def append(path, item):
    with edit((path, list)) as (rows,):
        rows.append(item)
    return rows
