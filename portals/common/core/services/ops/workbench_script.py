# -*- coding: utf-8 -*-
"""Assemble the topology workbench script from ordered parts."""

from functools import lru_cache
import gzip
from pathlib import Path

_PARTS = Path(__file__).resolve().parents[2] / "static" / "ops_workbench"


def _revision():
    parts = []
    for path in sorted(_PARTS.glob("part_*.js")):
        stat = path.stat()
        parts.append((path, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino))
    return tuple(parts)


@lru_cache(maxsize=2)
def _assemble(revision):
    chunks = [part[0].read_text(encoding="utf-8").rstrip() for part in revision]
    return "(function () {\n" + "\n".join(chunks) + "\n})();\n"


def workbench_javascript() -> str:
    return _assemble(_revision())


@lru_cache(maxsize=2)
def _compress(script):
    return gzip.compress(script.encode("utf-8"), compresslevel=5, mtime=0)


def workbench_bytes(compressed):
    script = workbench_javascript()
    return _compress(script) if compressed else script.encode("utf-8")
