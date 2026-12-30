"""Consistent SQLite snapshots and staged, non-overwriting data recovery."""
from contextlib import closing
from pathlib import Path, PurePosixPath, PureWindowsPath
import ntpath
import os
import shutil
import sqlite3
import stat
import tempfile
import zipfile

SUBDIRS = {"workspaces", "project_icons", "task_uploads", "product_media", "doc_attachments"}


def check_database(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError(f"SQLite integrity check failed for {path.name}")


def snapshot(source, target):
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
    check_database(target)


def inputs(root):
    for file in root.iterdir():
        if file.is_symlink():
            continue
        if file.is_file() and file.suffix in {".json", ".db"}:
            yield file
        if file.name in SUBDIRS and file.is_dir():
            for path in file.rglob("*"):
                if path.is_file() and not path.name.startswith(".") and not path.is_symlink():
                    if not path.resolve().is_relative_to(root):
                        raise ValueError("Backup path leaves the data directory")
                    yield path


def create_archive(source, destination):
    root = Path(source).resolve(strict=True)
    output = Path(destination).absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    if any(output.parent.resolve().is_relative_to(root / name) for name in SUBDIRS):
        raise ValueError("Backup output cannot be inside archived content")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        archive = Path(temp) / "snapshot.zip"
        count = 0
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as zf:
            for path in inputs(root):
                member = "data/" + path.relative_to(root).as_posix()
                validate_member(zipfile.ZipInfo(member))
                if path.parent == root and path.suffix == ".db":
                    db_copy = Path(temp) / path.name
                    snapshot(path, db_copy)
                    path = db_copy
                zf.write(path, member)
                count += 1
        if not count:
            raise ValueError("No data to back up")
        os.replace(archive, output)
    return count


def invalid_component(part):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(part)
    # CI runs Python 3.11, including Linux restores of Windows archives.
    return (part.rstrip(". ") != part or PureWindowsPath(part).is_reserved()
            or any(ord(char) < 32 or char in '<>"|?*' for char in part))


def validate_member(info):
    name = info.filename
    path = PurePosixPath(name)
    if (len(path.parts) < 2 or path.parts[0] != "data" or ".." in path.parts or
            "\\" in name or ":" in name or stat.S_ISLNK(info.external_attr >> 16)):
        raise ValueError(f"Unexpected backup member {name!r}")
    for part in path.parts:
        if invalid_component(part):
            raise ValueError(f"Invalid path component in {name!r}")
    relative = path.relative_to("data")
    if len(relative.parts) == 1:
        if relative.suffix not in {".json", ".db"}:
            raise ValueError("Unexpected data file")
    elif relative.parts[0] not in SUBDIRS:
        raise ValueError("Unexpected data directory")
    return relative


def restore_archive(archive, destination):
    target = Path(destination).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Recovery destination must be new: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp) / "data"
        count = 0
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                relative = validate_member(info)
                file = stage / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, file.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                if file.parent == stage and file.suffix == ".db":
                    check_database(file)
                count += 1
        if not count:
            raise ValueError("No data files in backup")
        stage.rename(target)
    return count
