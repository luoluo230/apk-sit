# -*- coding: utf-8 -*-
"""Realm capacity: registration/online limits, auto status, runtime probe."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.request import urlopen

from models.db import get_cursor, init_db

ONLINE_WINDOW_SEC = int(os.environ.get("BAAS_REALM_ONLINE_WINDOW_SEC") or 300)
PROBE_TIMEOUT = float(os.environ.get("BAAS_REALM_PROBE_TIMEOUT") or 1.5)

_STATUS_ZH = {
    "new": "新区",
    "open": "开放",
    "full": "已满",
    "closed": "关闭",
    "merging": "合服中",
    "offline": "离线",
    "busy": "繁忙",
}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _now_iso() -> str:
    return _now().isoformat().replace("+00:00", "Z")


def _as_int(v: Any, default: int = 0) -> int:
    try:
        return int(v if v is not None else default)
    except (TypeError, ValueError):
        return default


def registered_count(service_id: str, realm_id: str) -> int:
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT COUNT(1) AS c FROM baas_player_realm WHERE service_id=? AND realm_id=?",
            (str(service_id), str(realm_id)),
        ).fetchone()
    return int((row["c"] if row else 0) or 0)


def online_count(service_id: str, realm_id: str, *, window_sec: Optional[int] = None) -> int:
    """Players with presence heartbeat inside the online window."""
    init_db()
    win = int(window_sec if window_sec is not None else ONLINE_WINDOW_SEC)
    cutoff = (_now() - timedelta(seconds=max(30, win))).isoformat().replace("+00:00", "Z")
    with get_cursor() as cur:
        try:
            row = cur.execute(
                "SELECT COUNT(1) AS c FROM baas_player_presence "
                "WHERE service_id=? AND realm_id=? AND last_seen>=?",
                (str(service_id), str(realm_id), cutoff),
            ).fetchone()
        except Exception:
            return 0
    return int((row["c"] if row else 0) or 0)


def check_online_slot(cur, service_id, player_id, realm_id, realm):
    limit = int(realm.get("max_online") or 0)
    if limit <= 0:
        return
    cutoff = (_now() - timedelta(seconds=max(30, ONLINE_WINDOW_SEC))).isoformat().replace("+00:00", "Z")
    row = cur.execute(
        "SELECT COUNT(*) AS c FROM baas_player_presence "
        "WHERE service_id=? AND realm_id=? AND player_id<>? AND last_seen>=?",
        (service_id, realm_id, player_id, cutoff),
    ).fetchone()
    if int(row["c"]) >= limit:
        raise ValueError("区服在线已满，请重新选择")


def touch_presence(service_id: str, player_id: str, realm_id: str = "") -> None:
    """Best-effort online heartbeat; never raises to callers."""
    sid = str(service_id or "").strip()
    pid = str(player_id or "").strip()
    if not sid or not pid:
        return
    rid = str(realm_id or "").strip()
    now = _now_iso()
    try:
        init_db()
        with get_cursor() as cur:
            if not rid:
                row = cur.execute(
                    "SELECT realm_id FROM baas_player_realm WHERE service_id=? AND player_id=?",
                    (sid, pid),
                ).fetchone()
                rid = str((row["realm_id"] if row else "") or "")
            if not rid:
                return
            cur.execute(
                """
                INSERT INTO baas_player_presence (service_id, player_id, realm_id, last_seen)
                VALUES (?,?,?,?)
                ON CONFLICT(service_id, player_id) DO UPDATE SET
                    realm_id=excluded.realm_id,
                    last_seen=excluded.last_seen
                """,
                (sid, pid, rid, now),
            )
    except Exception:
        return


def probe_entry(host: str, port: int, fallback_listen: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    h = str(host or "").strip()
    p = _as_int(port, 0)
    if (not h or p <= 0) and fallback_listen:
        h = str(fallback_listen.get("host") or h or "127.0.0.1").strip()
        p = _as_int(fallback_listen.get("port"), p)
    if not h or p <= 0:
        return {"ok": False, "error": "未配置入口", "url": ""}
    url = f"http://{h}:{p}/health"
    try:
        with urlopen(url, timeout=PROBE_TIMEOUT) as resp:
            ok = int(resp.status) == 200
            return {"ok": ok, "status": int(resp.status), "url": url}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:160], "url": url}


def compute_capacity_status(
    *,
    stored_status: str,
    registered: int,
    online: int,
    max_registrations: int,
    max_online: int,
    runtime_ok: Optional[bool] = None,
) -> Dict[str, Any]:
    st = str(stored_status or "new").strip().lower() or "new"
    max_reg = max(0, _as_int(max_registrations))
    max_on = max(0, _as_int(max_online))
    reg_full = max_reg > 0 and registered >= max_reg
    on_full = max_on > 0 and online >= max_on

    auto = st
    if st not in ("closed", "merging"):
        if reg_full or on_full:
            auto = "full"
        elif st == "full":
            auto = "open"
        # new/open stay as-is when not full
    # 在线顶满但注册未满：展示繁忙，库内仍可记 full（不可再进）
    busy = on_full and not reg_full and auto == "full"

    display = "busy" if busy else auto
    if runtime_ok is False:
        display = "offline"

    reason = []
    if runtime_ok is False:
        reason.append("入口探测失败")
    if reg_full:
        reason.append("注册已满")
    if on_full:
        reason.append("在线已满")

    return {
        "auto_status": auto,
        "display_status": display,
        "display_status_zh": _STATUS_ZH.get(display, display),
        "registered_full": reg_full,
        "online_full": on_full,
        # 绑区/注册只看容量与业务状态；运行探测仅影响展示与在线心跳
        "accepts_register": (not reg_full) and auto not in ("closed", "merging", "full"),
        "accepts_online": (
            (not on_full)
            and auto not in ("closed", "merging", "full")
            and runtime_ok is not False
        ),
        "reason": "；".join(reason),
    }


def sync_realm_auto_status(service_id: str, realm_id: str, *, registered: Optional[int] = None) -> Dict[str, Any]:
    """Persist open↔full based on capacity; leave closed/merging/new alone until full."""
    from services.baas import realm_service

    row = realm_service.get_realm(service_id, realm_id) or {}
    if not row:
        return {}
    st = str(row.get("status") or "")
    if st in ("closed", "merging"):
        return row
    reg = registered if registered is not None else registered_count(service_id, realm_id)
    on = online_count(service_id, realm_id)
    max_reg = _as_int(row.get("max_registrations"))
    max_on = _as_int(row.get("max_online"))
    computed = compute_capacity_status(
        stored_status=st,
        registered=reg,
        online=on,
        max_registrations=max_reg,
        max_online=max_on,
    )
    auto = computed["auto_status"]
    if auto != st and auto in ("open", "full") and st in ("open", "full", "new"):
        # new → full when capped; full → open when relieved
        if st == "new" and auto == "open":
            return row
        try:
            return realm_service.update_realm(service_id, realm_id, status=auto)
        except Exception:
            return row
    return row


def enrich_realm(
    realm: Dict[str, Any],
    *,
    fallback_listen: Optional[Dict[str, Any]] = None,
    probe: bool = True,
    sync: bool = True,
) -> Dict[str, Any]:
    out = dict(realm or {})
    sid = str(out.get("service_id") or "")
    rid = str(out.get("realm_id") or "")
    if not sid or not rid:
        return out
    reg = registered_count(sid, rid)
    on = online_count(sid, rid)
    max_reg = _as_int(out.get("max_registrations"))
    max_on = _as_int(out.get("max_online"))
    runtime = (
        probe_entry(str(out.get("entry_host") or ""), _as_int(out.get("entry_port")), fallback_listen)
        if probe
        else {"ok": None}
    )
    if sync:
        synced = sync_realm_auto_status(sid, rid, registered=reg)
        if synced:
            out.update(synced)
    computed = compute_capacity_status(
        stored_status=str(out.get("status") or ""),
        registered=reg,
        online=on,
        max_registrations=max_reg,
        max_online=max_on,
        runtime_ok=runtime.get("ok") if isinstance(runtime.get("ok"), bool) else None,
    )
    out["registered_count"] = reg
    out["online_count"] = on
    out["max_registrations"] = max_reg
    out["max_online"] = max_on
    out["runtime"] = runtime
    out.update(computed)
    return out


def enrich_realms(
    items: List[Dict[str, Any]],
    *,
    fallback_listen: Optional[Dict[str, Any]] = None,
    probe: bool = True,
) -> List[Dict[str, Any]]:
    return [enrich_realm(r, fallback_listen=fallback_listen, probe=probe, sync=True) for r in (items or [])]


def assert_can_register(service_id: str, realm_id: str) -> Dict[str, Any]:
    snap = enrich_realm(
        {"service_id": service_id, "realm_id": realm_id, **(_load_limits(service_id, realm_id))},
        probe=False,
        sync=True,
    )
    if not snap.get("accepts_register"):
        zh = snap.get("display_status_zh") or snap.get("display_status") or "不可用"
        raise ValueError(f"区服不可注册（{zh}）")
    return snap


def assert_can_online(service_id: str, realm_id: str) -> Dict[str, Any]:
    snap = enrich_realm(
        {"service_id": service_id, "realm_id": realm_id, **(_load_limits(service_id, realm_id))},
        probe=False,
        sync=True,
    )
    if not snap.get("accepts_online"):
        zh = snap.get("display_status_zh") or snap.get("display_status") or "不可用"
        raise ValueError(f"区服在线已满或不可进入（{zh}）")
    return snap


def _load_limits(service_id: str, realm_id: str) -> Dict[str, Any]:
    from services.baas import realm_service

    row = realm_service.get_realm(service_id, realm_id) or {}
    return {
        "status": row.get("status"),
        "entry_host": row.get("entry_host"),
        "entry_port": row.get("entry_port"),
        "max_registrations": row.get("max_registrations"),
        "max_online": row.get("max_online"),
        "name": row.get("name"),
    }


def default_listen() -> Dict[str, Any]:
    return {
        "host": str(os.environ.get("BAAS_HOST") or "127.0.0.1"),
        "port": _as_int(os.environ.get("BAAS_PORT") or os.environ.get("PORT") or 5004),
    }
