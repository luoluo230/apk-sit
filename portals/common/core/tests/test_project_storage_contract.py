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
    from models import db
    # Worker threads must see the same isolated database as the main thread,
    # including when an earlier test already opened a thread-local connection.
    db.reset_db_connection(close_all=True)
    if not use_pg:
        monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "contract.db"))
        monkeypatch.setattr(db, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(_db, "_db_mod", db)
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


def test_release_order_snapshot_and_transaction(registry):
    from models.db import get_cursor
    from repositories import release_orders as orders

    _, pid = registry
    oid = "ro-" + pid
    try:
        orders.insert(
            order_id=oid, project_id=pid, env_key="testing", channel_id="qa", platform="android",
            version={"id": "v", "version_name": "1.0", "version_code": "1"}, scope={}, binding={},
            status="draft", reason="initial", record_payload={}, actor="editor", now="2026-12-28T01:02:03",
            artifacts=[("apk", "", "")],
        )
        assert not orders.get_row(pid + "_other", oid)
        assert not orders.list_rows(pid, {"env_key": "production"})
        initial = orders.list_rows(pid, {"channel_id": "qa"}, 1)[0]
        orders.edit_plan(pid, oid, initial, "new", {}, "2026-12-28T01:02:04", "editor", ["reason"])
        with pytest.raises(ValueError, match="已变更"):
            orders.transition(pid, oid, initial, "building", "requested", "editor", {}, {})
        latest = orders.get_row(pid, oid)
        assert latest["reason"] == "new"
        events, artifacts, precheck, approvals = orders.details(oid)
        assert len(events) == 2 and len(artifacts) == 1 and not approvals and not precheck
        # Serialization fails after the order UPDATE but before the audit INSERT.
        with pytest.raises(TypeError):
            orders.transition(pid, oid, latest, "building", "requested", "editor", {"x": object()}, {})
        assert orders.get_row(pid, oid)["status"] == "draft"
        orders.transition(pid, oid, latest, "building", "requested", "editor", {}, {})
        with pytest.raises(ValueError, match="已变更"):
            orders.edit_plan(pid, oid, latest, "old", {}, "2026-12-28T01:02:05", "editor", [])
        assert orders.get_row(pid, oid)["status"] == "building"
        with get_cursor() as cur:
            count = cur.execute("SELECT count(*) FROM release_order_events WHERE release_order_id=?", (oid,))
            assert count.fetchone()[0] == 3
    finally:
        with get_cursor() as cur:
            for table in ("release_order_events", "release_order_artifacts", "release_orders"):
                cur.execute(f"DELETE FROM {table} WHERE release_order_id=?", (oid,))


def test_overdue_approval_claim_and_exact_tier(registry, monkeypatch):
    from models.db import get_cursor
    from repositories import release_orders as orders
    from services.notify import outbound_webhook
    from services.release.order_approval_notifications import scan_approval_sla_timeouts
    from services.release.order_publish_flow import approve_release_order

    _, pid = registry
    oid = "ro-" + pid
    now = "2000-01-01T00:00:00"
    sent = []
    monkeypatch.setenv("RELEASE_APPROVAL_SLA_HOURS", "24")
    monkeypatch.setattr(outbound_webhook, "notify_release_event", lambda event, fields: sent.append((event, fields)))
    try:
        orders.insert(
            order_id=oid, project_id=pid, env_key="testing", channel_id="qa", platform="android",
            version={"id": "v", "version_name": "1.0", "version_code": "1"}, scope={}, binding={},
            status="awaiting_approval", reason="initial", record_payload={}, actor="editor", now=now,
        )
        with get_cursor() as cur:
            for tier in ("qa", "ops"):
                cur.execute(
                    "INSERT INTO release_approvals (approval_id, release_order_id, status, note, created_at, updated_at) "
                    "VALUES (?, ?, 'pending', ?, ?, ?)", (oid + tier, oid, "tier:" + tier, now, now),
                )
        assert scan_approval_sla_timeouts(project_id=pid + "-other") == 0
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = list(pool.map(lambda _: scan_approval_sla_timeouts(project_id=pid), range(2)))
        assert sum(calls) == 2
        assert scan_approval_sla_timeouts(project_id=pid) == 0
        assert len(sent) == 2 and {fields["approval_id"] for _, fields in sent} == {oid + "qa", oid + "ops"}
        with pytest.raises(ValueError, match="层级"):
            approve_release_order(pid, oid, "ops", "tier:other")
        from routes.approval_webhooks import handle_external_approval

        callback = {"approval_id": oid + "ops", "release_order_id": oid, "project_id": pid, "note": "tier:qa"}
        for bad in ({"approval_id": "missing"}, {"project_id": "other"}, {"release_order_id": "wrong"},
                    {"approval_id": ""}):
            with pytest.raises(ValueError):
                handle_external_approval("generic", {**callback, **bad})
        first = handle_external_approval("generic", callback, actor="ops")["order"]
        assert handle_external_approval("generic", callback)["status"] == "already_processed"
        assert first["status"] == "awaiting_approval"
        assert [a["approval_id"] for a in first["approvals"] if a["status"] == "approved"] == [oid + "ops"]
        with pytest.raises(ValueError, match="层级"):
            approve_release_order(pid, oid, "ops", "tier:ops")
        final = approve_release_order(pid, oid, "qa", "tier:qa")
        assert final["status"] == "approved"
        assert [event["event_type"] for event in final["events"]].count("approval_sla_timeout") == 2
    finally:
        with get_cursor() as cur:
            for table in ("release_order_events", "release_approvals", "release_orders"):
                cur.execute(f"DELETE FROM {table} WHERE release_order_id=?", (oid,))
