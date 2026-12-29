"""Verify the same registry contract on SQLite and a dedicated test PostgreSQL."""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.fixture
def registry(tmp_path, monkeypatch):
    import config
    from repositories.registry import _db
    from repositories.registry.project_repo import ProjectRepository

    use_pg = os.getenv("P7_TEST_POSTGRES") == "1"
    if not use_pg:
        monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(_db, "_db_mod", None)
    db = _db.db_module()
    assert db.__file__.endswith("db_postgres.py" if use_pg else "db_sqlite.py")
    db.init_db()
    repo = ProjectRepository()
    pid = "contract-" + uuid.uuid4().hex
    try:
        yield repo, pid
    finally:
        repo.delete(pid)
        db.reset_db_connection(close_all=True)


def test_project_registry_roundtrip(registry):
    repo, pid = registry
    original = {"name": "双库测试", "server_mode": "topology"}
    assert repo.insert_once(pid, original)
    assert not repo.insert_once(pid, {"name": "不可覆盖"})
    assert repo.get(pid) == original
    repo.save(pid, {**original, "name": "更新"})
    assert repo.get(pid)["name"] == "更新"
    repo.delete(pid)
    assert repo.get(pid) is None


def test_project_id_has_one_creator(registry):
    repo, pid = registry
    with ThreadPoolExecutor(max_workers=2) as pool:
        won = list(pool.map(lambda i: repo.insert_once(pid, {"index": i}), range(2)))
    assert won.count(True) == 1
    assert repo.get(pid) == {"index": won.index(True)}


def test_version_patch_is_scoped_and_rejects_stale_snapshots(registry):
    from repositories.registry.version_row_repo import VersionRowRepository

    projects, pid = registry
    assert projects.insert_once(pid, {"name": "并发验收"})
    versions = VersionRowRepository()
    vid = pid + "::v1"
    try:
        versions.save(vid, pid, {"version_name": "1.0.0", "version_code": "1"})
        snapshot = versions.get(vid)
        assert not versions.update_if_unchanged(pid + "-other", snapshot, {"notes": "wrong scope"})
        assert versions.update_if_unchanged(pid, snapshot, {"notes": "已验收"})
        assert not versions.update_if_unchanged(pid, snapshot, {"notes": "stale"})
        assert versions.get(vid)["notes"] == "已验收"
        versions.delete(vid)
        assert not versions.update_if_unchanged(pid, snapshot, {"notes": "resurrected"})
        assert versions.get(vid) is None
    finally:
        versions.delete_project(pid)


def test_channel_single_creator_and_delete(registry):
    from repositories.registry.channel_repo import ChannelRepository

    repo = ChannelRepository()
    _, cid = registry
    payload = {"id": cid, "name": "渠道"}
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: repo.create(cid, payload), range(2)))
        assert results.count(True) == 1
        assert repo.get(cid) == payload
        assert repo.update(cid, {**payload, "name": "新名称"})
        assert repo.get(cid)["name"] == "新名称"
        assert repo.delete(cid)
        assert not repo.delete(cid)
        assert not repo.update(cid, payload)
        assert repo.get(cid) is None
    finally:
        repo.delete(cid)
