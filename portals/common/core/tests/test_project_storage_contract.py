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


def test_player_identity_and_rotation(registry):
    from repositories import baas_players as players

    _, sid = registry
    pid = "player-" + sid
    now = "2026-12-28T00:00:00"
    try:
        with players.transaction() as cur:
            players.insert(cur, sid, pid, "guest", "install", "访客", "{}", "one", "", now)
            assert not players.get(cur, sid + "-other", pid)
            assert players.by_identity(cur, sid, "guest", "install")["player_id"] == pid
            bound = players.bind(cur, sid, pid, "tester", "测试", "{}", "install", now)
            assert bound["auth_provider"] == "password"
            assert players.by_installation(cur, sid, "install")["player_id"] == pid
            assert not players.by_installation(cur, sid + "-other", "install")
            players.rotate_session(cur, bound, "two", "", now)
        with pytest.raises(ValueError, match="会话"):
            with players.transaction() as cur:
                players.rotate_session(cur, bound, "three", "", now)
        with players.transaction() as cur:
            assert not players.session(cur, sid, pid, "one")
            assert players.session(cur, sid, pid, "two")["display_name"] == "测试"
    finally:
        with players.transaction() as cur:
            for table in ("baas_player_identity_aliases", "baas_players"):
                cur.execute(f"DELETE FROM {table} WHERE service_id=? AND player_id=?", (sid, pid))


def test_wallet_races_and_rollback(registry):
    from models.db import get_cursor
    from repositories import baas_wallets as wallet
    from services.baas.wallet_helpers import credit_wallet, debit_wallet

    _, sid = registry
    pid = "player-" + sid
    now = "2026-12-28T00:00:00"

    def spend(index):
        try:
            with get_cursor() as cur:
                return debit_wallet(cur, sid, pid, "gold", 7)
        except ValueError as exc:
            assert "余额不足" in str(exc)
            return -1

    from services.baas.service_crud import create_service, delete_service, update_service
    from services.baas.resource_service import resources
    from services.baas.auth_service import guest_login
    project = sid
    sid = "qa_" + project[-12:]
    create_service({"service_id": sid, "project_id": project, "name": "race"})
    update_service(project, sid, {"feature_flags": {"economy": True}, "feature_configs": {
        "economy": {"currencies": [{"id": "gold"}, {"id": "receipt"}],
                    "actions": {"item": {"shop": "race", "cost": {"gold": 1}, "grant": {"receipt": 1}, "limit": 1}}}}})
    pid = guest_login(sid)["player_id"]

    def buy(index):
        try:
            resources(sid, pid, action="item", request_id=sid + str(index))
            return True
        except ValueError as exc:
            assert "上限" in str(exc)
            return False

    try:
        with get_cursor() as cur:
            assert credit_wallet(cur, sid, pid, "gold", 10) == 10
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(spend, range(2))) == [-1, 3]
            assert sum(pool.map(buy, range(2))) == 1
        with pytest.raises(RuntimeError):
            with get_cursor() as cur:
                assert credit_wallet(cur, sid, pid, "gold", 5) == 7
                raise RuntimeError("rollback")
        assert wallet.balances(sid, pid, [("gold", 99)], now) == {"gold": 2, "receipt": 1}
        with get_cursor() as cur:
            assert not wallet.get(cur, sid + "-other", pid, "gold")
            assert wallet.adjust(cur, sid, pid, "gold", -4, now) == 0
    finally:
        with get_cursor() as cur:
            for table in ("baas_resource_actions", "baas_wallets", "baas_players"):
                cur.execute(f"DELETE FROM {table} WHERE service_id=? AND player_id=?", (sid, pid))
        delete_service(project, sid)


def test_shop_atomic_grant(registry):
    from models.db import get_cursor
    from repositories import baas_wallets as wallet
    from services.baas.resource_service import resources
    from services.baas.service_crud import create_service, delete_service, update_service

    _, project = registry
    sid, player = "qa_" + project[-12:], "local"
    create_service({"service_id": sid, "project_id": project, "name": "shop"})
    actions = {key: {"shop": "test", "cost": {"credit": 3}, "grant": {item: qty}} for key, item, qty in
               [("broken", "missing", 1), ("valid", "custom", 1), ("overflow", "custom", 99)]}
    try:
        def configure():
            update_service(project, sid, {"feature_flags": {"inventory": True, "economy": True},
                "feature_configs": {"inventory": {"item_defs": [{"id": "custom", "stack_limit": 2}]},
                                    "economy": {"currencies": [{"id": "credit", "initial": 10}],
                                                "outputs": sorted({k for r in actions.values() for k in r["grant"]}),
                                                "actions": actions}}})
        with pytest.raises(ValueError, match="交付目标"):
            configure()
        del actions["broken"]
        configure()
        resources(sid, player)
        with pytest.raises(ValueError):
            resources(sid, player, action="overflow", request_id="request")
        with pytest.raises(ValueError, match="交付目标"):
            update_service(project, sid, {"feature_flags": {"inventory": False}})
        assert wallet.balances(sid, player, [], "2026-12-28") == {"credit": 10}
        order = resources(sid, player, action="valid", request_id="request")
        assert order["awarded"] == {"custom": 1}
        assert order["balances"] == {"credit": 7}
        assert resources(sid, player, action="valid", request_id="request")["replayed"]
        with get_cursor() as cur:
            rows = cur.execute("SELECT action FROM baas_resource_actions WHERE service_id=?", (sid,)).fetchall()
            assert [row["action"] for row in rows] == ["valid"]
            items = cur.execute("SELECT quantity FROM baas_player_inventory WHERE service_id=?", (sid,)).fetchall()
            assert [row["quantity"] for row in items] == [1]
    finally:
        with get_cursor() as cur:
            for table in ("baas_resource_actions", "baas_wallets", "baas_player_inventory"):
                cur.execute(f"DELETE FROM {table} WHERE service_id=?", (sid,))
        delete_service(project, sid)


def test_nested_savepoint_boundaries(registry):
    from models.db import get_cursor
    from repositories import baas_wallets as wallet

    _, sid = registry
    try:
        with pytest.raises(RuntimeError):
            with get_cursor():
                with get_cursor() as inner:
                    wallet.adjust(inner, sid, "test", "gold", 4, "now")
                raise RuntimeError("cancel outer")
        with get_cursor() as outer:
            assert wallet.get(outer, sid, "test", "gold") is None
            wallet.adjust(outer, sid, "test", "gold", 9, "now")
            with pytest.raises(ValueError):
                with get_cursor() as inner:
                    wallet.debit(inner, sid, "test", "gold", 7, "now")
                    raise ValueError("cancel inner")
            assert wallet.get(outer, sid, "test", "gold")["balance"] == 9
        assert wallet.balances(sid, "test", [], "now") == {"gold": 9}
    finally:
        with get_cursor() as cur:
            cur.execute("DELETE FROM baas_wallets WHERE service_id=?", (sid,))


def test_gray_rollout_transaction(registry, monkeypatch):
    import json
    from models.db import get_cursor
    from repositories import gray_rollout, release_orders
    from services.notify import outbound_webhook
    from services.release import order_publish_lifecycle as lifecycle
    from services.release.order_crud import get_release_order
    from services.release.storage import _upsert_bundle, upsert_scope

    _, pid = registry
    oid, bid, sid = "order-" + pid, "bundle-" + pid, "scope-" + pid
    now = "2026-12-28T13:30:00"
    plan = {"release_strategy": "gray", "gray_ratio": "10", "gray_success_action": "manual"}
    scope = dict(project_id=pid, scope_id=sid, env_key="testing", channel_id="qa", platform="android")
    monkeypatch.setattr(outbound_webhook, "notify_release_event", lambda *args: None)

    def bundle():
        with get_cursor() as cur:
            row = cur.execute("SELECT payload FROM release_bundles WHERE bundle_id=?", (bid,)).fetchone()
            return json.loads(row["payload"])

    def fail_audit(*args):
        raise RuntimeError("audit refused")

    try:
        upsert_scope({**scope, "active_bundle_id": bid})
        release_orders.insert(order_id=oid, project_id=pid, env_key="testing", channel_id="qa",
                              platform="android", version={"id": "v"}, scope=scope, binding={},
                              status="published", reason="test", record_payload=plan, actor="qa", now=now)
        with get_cursor() as cur:
            cur.execute("UPDATE release_orders SET bundle_id=? WHERE release_order_id=?", (bid, oid))
            _upsert_bundle(cur, {**scope, **plan, "release_order_id": oid, "bundle_id": bid,
                                 "publish_status": "published", "client": {"rollout_percentage": 10}})
        old = get_release_order(pid, oid, include_details=False)
        with monkeypatch.context() as patch:
            patch.setattr(gray_rollout, "append_event", fail_audit)
            with pytest.raises(RuntimeError, match="audit refused"):
                lifecycle.expand_gray_rollout(pid, oid, "qa", target_ratio=30)
        assert bundle()["client"]["rollout_percentage"] == 10
        assert get_release_order(pid, oid, include_details=False)["payload"] == plan
        fresh = lifecycle.expand_gray_rollout(pid, oid, "qa", target_ratio=30)
        assert fresh["payload"]["gray_ratio"] == "30"
        assert fresh["payload"]["gray_metrics_snapshots"][0]["rollout_percentage"] == 30
        assert bundle()["client"]["rollout_percentage"] == 30
        from services.release.bundle_service import resolve_gray_rollout_bundle
        from services.release.channel_journey_bff import _gray_rollout_view

        active = bundle()
        assert _gray_rollout_view(fresh, active)["rollout_percentage"] == 30
        assert resolve_gray_rollout_bundle(active, device_id="qa-device")["rollout_percentage"] == 30
        assert not lifecycle.pause_gray_rollout_for_order(pid, old, "ops")["ok"]
        assert not lifecycle.pause_gray_rollout_for_order(pid + "x", fresh, "ops")["ok"]
        for bad in (30, 10, 0, False, 45.5, "x", 101):
            with pytest.raises(ValueError):
                lifecycle.expand_gray_rollout(pid, oid, "qa", target_ratio=bad)
        upsert_scope({**scope, "active_bundle_id": "different"})
        with pytest.raises(ValueError, match="已变更"):
            lifecycle.expand_gray_rollout(pid, oid, "qa", target_ratio=80)
        upsert_scope({**scope, "active_bundle_id": bid})
        assert lifecycle.pause_gray_rollout_for_order(pid, fresh, "ops", reason="probe")["ok"]
        with pytest.raises(ValueError, match="保持当前比例"):
            lifecycle.expand_gray_rollout(pid, oid, "qa", target_ratio=100)
        assert bundle()["gray_success_action"] == "hold"
        after = get_release_order(pid, oid)
        assert [s["rollout_percentage"] for s in after["payload"]["gray_metrics_snapshots"]] == [30, 30]
        assert sorted(e["event_type"] for e in after["events"] if e["event_type"].startswith("gray_")) == [
            "gray_expanded", "gray_rollout_paused"]
    finally:
        with get_cursor() as cur:
            cur.execute("DELETE FROM release_order_events WHERE release_order_id=?", (oid,))
            for table in ("release_bundles", "release_orders", "release_scopes"):
                cur.execute(f"DELETE FROM {table} WHERE project_id=?", (pid,))


def test_restore_matching_active_order_only(registry, monkeypatch):
    from models.db import get_cursor
    from repositories import release_orders, release_rollback
    from services.release.order_crud import get_release_order
    from services.release.order_publish_lifecycle import rollback_release_order
    from services.release.storage import _upsert_bundle, find_scope, upsert_scope

    monkeypatch.setenv("RELEASE_FEISHU_NOTIFY", "0")
    _, pid = registry
    sid, old, live = "scope-" + pid, "old-" + pid, "new-" + pid
    scope = dict(project_id=pid, scope_id=sid, env_key="testing", channel_id="qa", platform="android")
    now = "2026-12-28T13:30:00"

    def fail_second_event(cur, oid, *args):
        if oid == old:
            raise RuntimeError("audit failed")
        release_orders.append_event(cur, oid, *args)

    def check_active(oid):
        assert find_scope(sid)["active_bundle_id"] == "pkg-" + oid
        with get_cursor() as cur:
            active = cur.execute("SELECT release_order_id FROM release_bundles "
                                 "WHERE scope_id=? AND publish_status='published'", (sid,)).fetchall()
        assert [row["release_order_id"] for row in active] == [oid]

    try:
        upsert_scope({**scope, "active_bundle_id": "pkg-" + live})
        for oid, status, state in [(old, "verified", "superseded"), (live, "verify_failed", "published")]:
            release_orders.insert(order_id=oid, project_id=pid, env_key="testing", channel_id="qa",
                                  platform="android", version={"id": "v"}, scope=scope, binding={},
                                  status=status, reason="test", record_payload={}, actor="qa", now=now)
            with get_cursor() as cur:
                cur.execute("UPDATE release_orders SET bundle_id=? WHERE release_order_id=?", ("pkg-" + oid, oid))
                _upsert_bundle(cur, {**scope, "release_order_id": oid, "bundle_id": "pkg-" + oid,
                                     "publish_status": state, "published_at": now, "published_by": "qa"})
        with pytest.raises(ValueError, match="已更换"):
            rollback_release_order(pid, old, "qa", expected_order_id="out-of-date")
        with pytest.raises(ValueError):
            rollback_release_order(pid + "-other", old, "qa")
        with monkeypatch.context() as patch:
            patch.setattr(release_rollback, "append_event", fail_second_event)
            with pytest.raises(RuntimeError, match="audit failed"):
                rollback_release_order(pid, old, "qa", expected_order_id=live)
        check_active(live)
        assert get_release_order(pid, live)["status"] == "verify_failed"
        assert [e["event_type"] for e in get_release_order(pid, live)["events"]] == ["created"]
        assert get_release_order(pid, old)["status"] == "verified"
        restored = rollback_release_order(pid, old, "qa", expected_order_id=live)
        assert restored["status"] == "published" and restored["events"][0]["event_type"] == "rollback_restored"
        replaced = get_release_order(pid, live)
        assert replaced["status"] == "rolled_back" and replaced["events"][0]["event_type"] == "rolled_back"
        with pytest.raises(ValueError, match="已经"):
            rollback_release_order(pid, old, "qa")
        check_active(old)
    finally:
        with get_cursor() as cur:
            cur.execute("DELETE FROM release_order_events WHERE release_order_id IN (?,?)", (old, live))
            for table in ("release_bundles", "release_orders", "release_scopes"):
                cur.execute(f"DELETE FROM {table} WHERE project_id=?", (pid,))


def test_one_publication_per_confirmed_bundle(registry, monkeypatch):
    from models.db import get_cursor
    from repositories import release_orders, release_publication
    from services.release.order_crud import get_release_order
    from services.release.storage import find_scope, upsert_scope

    _, pid = registry
    sid = "scope-" + pid
    scope = dict(project_id=pid, scope_id=sid, env_key="testing", channel_id="qa", platform="android")
    now = "2026-12-29T13:30:00"
    ids = ["order" + str(i) + pid for i in range(3)]

    def save(order):
        oid = order["release_order_id"]
        bundle = {**scope, "bundle_id": "pkg-" + oid, "publish_status": "published", "release_order_id": oid,
                  "server": {"topology_id": "test", "runtime_run_id": "test-run"},
                  "client": {"platform": "android", "version_name": "1.0", "version_code": "1"}}
        release_publication.publish(order, bundle, "qa", now)

    def race(order):
        try:
            save(order)
            return True
        except ValueError as exc:
            assert "已变更" in str(exc)
            return False

    def audit_error(*args):
        raise RuntimeError("audit failed")

    try:
        upsert_scope({**scope, "active_bundle_id": ""})
        for oid in ids:
            release_orders.insert(order_id=oid, project_id=pid, env_key="testing", channel_id="qa",
                                  platform="android", version={"id": "v", "version_code": "1", "version_name": "1.0"},
                                  scope=scope, binding={}, status="publishing", reason="test", record_payload={},
                                  actor="qa", now=now)
        save(get_release_order(pid, ids[0]))
        orders = [get_release_order(pid, oid) for oid in ids[1:]]
        with monkeypatch.context() as patch:
            patch.setattr(release_publication, "append_event", audit_error)
            with pytest.raises(RuntimeError, match="audit failed"):
                save(orders[0])
        assert find_scope(sid)["active_bundle_id"] == "pkg-" + ids[0]
        assert get_release_order(pid, ids[1])["status"] == "publishing"
        with ThreadPoolExecutor(max_workers=2) as pool:
            winners = list(pool.map(race, orders))
        assert sum(winners) == 1
        winner = orders[winners.index(True)]["release_order_id"]
        assert find_scope(sid)["active_bundle_id"] == "pkg-" + winner
        assert get_release_order(pid, winner)["events"][0]["from_status"] == "publishing"
        with get_cursor() as cur:
            rows = cur.execute("SELECT release_order_id, publish_status FROM release_bundles WHERE scope_id=?",
                               (sid,)).fetchall()
        assert {r["release_order_id"]: r["publish_status"] for r in rows} == {ids[0]: "superseded", winner: "published"}
    finally:
        with get_cursor() as cur:
            cur.execute("DELETE FROM release_order_events WHERE release_order_id IN (?,?,?)", tuple(ids))
            for table in ("release_bundles", "release_orders", "release_scopes"):
                cur.execute(f"DELETE FROM {table} WHERE project_id=?", (pid,))


@pytest.mark.parametrize("mixed", [False, True])
def test_scope_switch_and_withdrawal(registry, monkeypatch, mixed):
    from models.db import get_cursor
    from repositories import release_orders, release_publication
    from services.release.order_crud import get_release_order
    from services.release.storage import find_scope, upsert_scope
    from services.release.bundle_service import find_active_bundle
    from services.release.order_publish_lifecycle import activate_bundle_on_scope, unpublish_scope

    repo, pid = registry
    repo.save(pid, {"name": "qa", "created_by": "qa"})
    sid = "s-" + pid
    scope = dict(project_id=pid, scope_id=sid, env_key="development", channel_id="qa", platform="android")
    ids = [str(i) + pid for i in range(3)]
    bids = ["b-" + oid for oid in ids]
    now = "2026-12-29T15:00:00"

    def switch(index, expected, order=None):
        return activate_bundle_on_scope(pid, sid, bids[index], "qa", release_order_id=order or ids[index],
                                        expected_active_bundle_id=expected, reason="test")

    def revoke(expected):
        return unpublish_scope(pid, sid, "qa", expected_active_bundle_id=expected, reason="test")

    def state():
        with get_cursor() as cur:
            rows = cur.execute("SELECT bundle_id, publish_status FROM release_bundles WHERE scope_id=?", (sid,)).fetchall()
            events = cur.execute("SELECT event_type, actor FROM release_order_events WHERE release_order_id IN (?,?,?)",
                                 tuple(ids)).fetchall()
        return (find_scope(sid)["active_bundle_id"], {r["bundle_id"]: r["publish_status"] for r in rows},
                sorted((r["event_type"], r["actor"]) for r in events))

    def race(index):
        try:
            return (revoke(bids[2]) if mixed and index == 1 else switch(index, bids[2]))["status"]
        except ValueError:
            return "stale"

    def fail(*args, **kwargs):
        raise RuntimeError("injected")

    try:
        upsert_scope({**scope, "active_bundle_id": ""})
        for oid, bid in zip(ids, bids):
            release_orders.insert(order_id=oid, project_id=pid, env_key="development", channel_id="qa",
                                  platform="android", version={"id": "v", "version_code": "1", "version_name": "1.0"},
                                  scope=scope, binding={}, status="publishing", reason="test", record_payload={},
                                  actor="qa", now=now)
            bundle = {**scope, "bundle_id": bid, "publish_status": "published", "release_order_id": oid,
                      "server": {"topology_id": "qa", "runtime_run_id": "run"},
                      "client": {"platform": "android", "version_name": "1.0", "version_code": "1"}}
            release_publication.publish(get_release_order(pid, oid), bundle, "qa", now)

        before = state()
        assert switch(2, bids[2])["status"] == "already_active"
        with pytest.raises(ValueError):
            switch(0, bids[2], ids[1])
        with pytest.raises(ValueError):
            unpublish_scope(pid + "other", sid, "qa", expected_active_bundle_id=bids[2])
        with pytest.raises(ValueError):
            revoke(bids[0])
        assert state() == before
        from repositories import release_scope_changes as changes
        for operation, hook in ((switch, "_write_bundle"), (switch, "append_event"), (revoke, "append_event")):
            with monkeypatch.context() as patch:
                patch.setattr(changes, hook, fail)
                with pytest.raises(RuntimeError, match="injected"):
                    operation(*([0, bids[2]] if operation == switch else [bids[2]]))
            assert state() == before
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(race, [0, 1]))
        assert results.count("stale") == 1
        current, statuses, events = state()
        assert len(events) == len(before[2]) + 1
        assert {bid for bid, status in statuses.items() if status == "published"} == ({current} if current else set())
        with pytest.raises(ValueError):
            revoke(bids[2])
        if current:
            assert current in bids[:2]
            assert revoke(current)["revoked_bundle_id"] == current
        assert state()[0] == "" and not find_active_bundle(sid, platform="android")
        assert ("scope_revoked", "qa") in state()[2]
        with pytest.raises(ValueError):
            revoke("")
    finally:
        with get_cursor() as cur:
            cur.execute("DELETE FROM release_order_events WHERE release_order_id IN (?,?,?)", tuple(ids))
            for table in ("release_bundles", "release_orders", "release_scopes"):
                cur.execute(f"DELETE FROM {table} WHERE project_id=?", (pid,))


def test_runtime_run_roundtrip_and_final_state(registry):
    from models.db import get_cursor
    from repositories import runtime_runs

    _, pid = registry
    run = dict(run_id=pid, project_id=pid, env_key="testing", topology_id="qa", op="start",
               status="running", managed=True, topology_name="测试", nodes=["a"],
               items=[dict(node_id="a", status="PENDING")], logs=[dict(message="正在启动")],
               result={"attempt": 1})
    try:
        runtime_runs.save([run])
        runtime_runs.save([dict(run, project_id="wrong", status="failed")])
        assert not runtime_runs.recent(pid, "production", "qa")
        saved, = runtime_runs.recent(pid, "testing", "qa")
        assert all(saved[k] == v for k, v in run.items())
        final = dict(run, status="success", items=[dict(node_id="a", status="SUCCESS")])
        runtime_runs.save([final, run, dict(run, status="failed")])
        saved = runtime_runs.find(pid)
        assert all(saved[k] == v for k, v in final.items())
    finally:
        with get_cursor() as cur:
            cur.execute("DELETE FROM ops_runtime_runs WHERE project_id=?", (pid,))


def test_node_deployment_history_isolated_across_queue_pages(registry, monkeypatch):
    from config import Config
    from services.ops import storage
    from services.ops.server_deploy_dispatch import node_deployments

    _, pid = registry
    # Exercise the SQL-backed job queue with each backend in storage_rehearsal.
    monkeypatch.setattr(Config, "USE_SQLITE", True)
    deployment = {"node_id": "game", "target": "game", "status": "FAILED",
                  "action_type": "deploy_server_artifact", "created_at": "2026-12-01T01:02:03Z"}
    payload = {"project_id": pid, "env_key": "testing", "service_id": "game",
               "topology_id": "alpha", "server_release_id": "release", "version_label": "v1"}
    jobs = [dict(deployment, job_id=pid + "-000", payload=payload)]
    for i in range(1, 53):
        jobs.append(dict(deployment, job_id=f"{pid}-{i:03d}", payload=dict(payload, topology_id="beta")))
    storage._save_agent_jobs(jobs)
    assert node_deployments(pid, "testing", "alpha", "game") == [
        dict(status="FAILED", created_at=deployment["created_at"], release_id="release", version="v1")]
    assert len(node_deployments(pid, "testing", "beta", "game")) == 20
    assert not node_deployments(pid, "production", "beta", "game")
    assert not node_deployments(pid + "-foreign", "testing", "alpha", "game")
