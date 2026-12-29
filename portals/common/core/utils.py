# -*- coding: utf-8 -*-
"""APK 下载中心 - 通用工具"""

import os
import sys
import json
import logging
from datetime import datetime
from markupsafe import escape

from config import Config, DATA_DIR


def _json_document_key(filepath):
    root = os.path.dirname(DATA_DIR) or os.getcwd()
    try:
        rel = os.path.relpath(filepath, root)
    except ValueError:
        rel = os.path.basename(filepath)
    return rel.replace('\\', '/')


_sqlite_json_store = None
_document_store_cache = None


def _database_url_is_postgres() -> bool:
    url = (os.getenv("DATABASE_URL") or getattr(Config, "DATABASE_URL", "") or "").strip().lower()
    return url.startswith("postgresql://") or url.startswith("postgres://")


def _sqlite_json_module():
    """Load SQLite JSON helpers without importing models package __init__."""
    global _sqlite_json_store
    if _sqlite_json_store is not None:
        return _sqlite_json_store
    import importlib.util
    db_path = os.path.join(os.path.dirname(__file__), 'models', 'db_sqlite.py')
    spec = importlib.util.spec_from_file_location('_apk_site_sqlite_json', db_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _sqlite_json_store = mod
    return mod


def _document_store_module():
    """JSON document backend: Postgres when DATABASE_URL is set, else SQLite if enabled.

    Preferring Postgres even when USE_SQLITE=true avoids the dual-brain trap where
    typed tables live in PG but login/users documents silently hit apk_site.db.
    """
    global _document_store_cache
    if _document_store_cache is not None:
        return _document_store_cache
    if _database_url_is_postgres():
        # Reuse the process backend selected by models.db (already postgres).
        existing = sys.modules.get("models.db")
        if existing is not None and hasattr(existing, "get_json_document"):
            _document_store_cache = existing
            return existing
        import models.db as dbmod  # noqa: WPS433 — lazy to avoid import cycles at module load

        _document_store_cache = dbmod
        return dbmod
    use_sqlite = getattr(Config, "USE_SQLITE", False) or str(os.getenv("USE_SQLITE") or "").lower() in (
        "true",
        "1",
        "yes",
    )
    if use_sqlite:
        _document_store_cache = _sqlite_json_module()
        return _document_store_cache
    return None


def html_escape(text):
    """安全地转义 HTML 特殊字符"""
    return str(escape(text))


def load_json(filepath, default=None):
    if default is None:
        default = {}
    import_on_miss = getattr(Config, 'SQLITE_IMPORT_JSON_ON_MISS', False) or str(
        os.getenv('SQLITE_IMPORT_JSON_ON_MISS') or ''
    ).lower() in ('true', '1', 'yes')
    db = _document_store_module()
    if db is not None:
        try:
            get_json_document = db.get_json_document
            has_json_document = db.has_json_document
            set_json_document = db.set_json_document
            key = _json_document_key(filepath)
            if has_json_document(key):
                data = get_json_document(key, default)
                if data is not None:
                    return data
            if import_on_miss and os.path.exists(filepath):
                data = None
                last_error = None
                for encoding in ('utf-8', 'utf-8-sig', 'gbk'):
                    try:
                        with open(filepath, 'r', encoding=encoding, errors='strict') as f:
                            data = json.load(f)
                        break
                    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                        last_error = exc
                        continue
                if data is None:
                    raise last_error or ValueError('unable to decode json')
                set_json_document(key, data)
                return data
            # DB document store is the runtime source of truth for this process.
            set_json_document(key, default)
            return default
        except Exception:
            return default
    if os.path.exists(filepath):
        try:
            data = None
            last_error = None
            for encoding in ('utf-8', 'utf-8-sig', 'gbk'):
                try:
                    with open(filepath, 'r', encoding=encoding, errors='strict') as f:
                        data = json.load(f)
                    break
                except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                    last_error = exc
                    continue
            if data is None:
                raise last_error or ValueError('unable to decode json')
            return data
        except (json.JSONDecodeError, IOError, OSError, UnicodeDecodeError, ValueError):
            return default
    return default


def save_json(filepath, data):
    db = _document_store_module()
    if db is not None:
        try:
            db.set_json_document(_json_document_key(filepath), data)
        except Exception:
            logging.getLogger(__name__).exception('save_json document write failed: %s', filepath)
        # Document DB is SSOT; filesystem mirror only when SQLITE_MIRROR_JSON=true.
        if not getattr(Config, 'SQLITE_MIRROR_JSON', False):
            return
    write_json_file(filepath, data)


def write_json_file(filepath, data):
    import tempfile
    target_dir = os.path.dirname(filepath)
    os.makedirs(target_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=target_dir, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, filepath)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def setup_logging():
    """商业级：结构化日志格式（时间、级别、模块、消息）"""
    os.makedirs(Config.LOG_DIR, exist_ok=True)
    log_file = os.path.join(Config.LOG_DIR, f'app_{datetime.now().strftime("%Y%m%d")}.log')
    # 结构化格式：时间 | 级别 | 模块 | 消息
    fmt = '[%(asctime)s] %(levelname)s [%(name)s]: %(message)s'
    datefmt = '%Y-%m-%d %H:%M:%S'
    handlers = [logging.FileHandler(log_file, encoding='utf-8')]
    if getattr(sys, 'stdout', None) is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format=fmt,
        datefmt=datefmt,
        handlers=handlers
    )
    return logging.getLogger(__name__)
