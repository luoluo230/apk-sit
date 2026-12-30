"""Verify the real backup commands in temporary directories."""
from contextlib import closing
import sqlite3
import zipfile

import pytest


def test_online_sqlite_backup_and_staged_restore(tmp_path, monkeypatch):
    import config
    from scripts import backup_data, restore_backup

    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(config, "DATA_DIR", str(source))
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "backups"))
    (source / "projects.json").write_text('{"site":"工作室"}', encoding="utf8")
    (source / "product_media").mkdir()
    (source / "product_media/cover.png").write_bytes(b"image fixture")
    (source / "jenkins_instances").mkdir()
    (source / "jenkins_instances/private.json").write_text("{}")
    with closing(sqlite3.connect(source / "apk_site.db")) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE projects(name TEXT)")
        db.commit()
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.execute("INSERT INTO projects VALUES ('云岬')")
        db.commit()
        db.execute("INSERT INTO projects VALUES ('尚未提交')")
        archive, count = backup_data.run_backup()
        assert count == 3
        db.rollback()
    dest = tmp_path / "new"
    args = [archive, "--destination", str(dest)]
    assert restore_backup.main(args) == 0
    assert (dest / "product_media/cover.png").read_bytes() == b"image fixture"
    assert not (dest / "jenkins_instances").exists()
    with closing(sqlite3.connect(dest / "apk_site.db")) as restored:
        assert restored.execute("SELECT name FROM projects").fetchall() == [("云岬",)]
    (dest / "projects.json").write_text("existing")
    assert restore_backup.main(args) == 1
    assert (dest / "projects.json").read_text() == "existing"


@pytest.mark.parametrize("member", [
    "data/../other.json", "data/file.db", "data/workspaces/../../a", "data/f:bad",
    "data/CON.json", "data/workspaces/com1.txt", "data/workspaces/invalid?.txt",
    "data/workspaces/file. ", "data/doc_attachments/dir./attachment",
])
def test_bad_archive_never_publishes_partial_files(tmp_path, member):
    from scripts.restore_backup import main

    archive = tmp_path / "invalid.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("data/projects.json", "{}")
        zf.writestr(member, "invalid")
    dest = tmp_path / "recovery"
    assert main([str(archive), "--destination", str(dest)]) == 1
    assert not dest.exists()
    assert not (tmp_path / "other.json").exists()
