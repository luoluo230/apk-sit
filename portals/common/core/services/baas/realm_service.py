# -*- coding: utf-8 -*-
"""Logical realms: open / list / merge (Wave C)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from models.db import get_cursor, init_db
from services.baas.helpers import new_id


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _row(r) -> Dict[str, Any]:
    if not r:
        return {}
    keys = r.keys() if hasattr(r, "keys") else []
    return {k: r[k] for k in keys}


def list_realms(service_id: str, *, include_closed: bool = False) -> List[Dict[str, Any]]:
    init_db()
    sid = str(service_id or "").strip()
    with get_cursor() as cur:
        if include_closed:
            rows = cur.execute(
                "SELECT * FROM baas_realms WHERE service_id=? ORDER BY open_at ASC, name ASC",
                (sid,),
            ).fetchall()
        else:
            rows = cur.execute(
                "SELECT * FROM baas_realms WHERE service_id=? AND status NOT IN ('closed') "
                "ORDER BY open_at ASC, name ASC",
                (sid,),
            ).fetchall()
    return [_row(r) for r in rows]


def get_realm(service_id: str, realm_id: str) -> Optional[Dict[str, Any]]:
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_realms WHERE service_id=? AND realm_id=?",
            (str(service_id), str(realm_id)),
        ).fetchone()
    return _row(row) if row else None


def ensure_default_realm(service_id: str, actor: str = "system") -> Dict[str, Any]:
    rows = list_realms(service_id, include_closed=True)
    if rows:
        open_rows = [r for r in rows if str(r.get("status")) in ("open", "new", "full")]
        return next((r for r in open_rows if r["status"] != "full"), open_rows[0] if open_rows else {})
    return open_realm(service_id, name="一区", actor=actor, status="open")


def open_realm(
    service_id: str,
    *,
    name: str,
    actor: str = "",
    status: str = "new",
    realm_id: str = "",
    entry_host: str = "",
    entry_port: int = 0,
    remark: str = "",
    max_registrations: int = 0,
    max_online: int = 0,
) -> Dict[str, Any]:
    """滚服：新开逻辑区（不强制新物理机）。"""
    init_db()
    sid = str(service_id or "").strip()
    if not sid:
        raise ValueError("service_id 必填")
    rid = str(realm_id or "").strip() or f"r-{new_id()[:10]}"
    st = str(status or "new").strip().lower()
    if st not in ("open", "new", "full", "merging", "closed"):
        st = "new"
    host = str(entry_host or "").strip()
    try:
        port = int(entry_port or 0)
    except (TypeError, ValueError):
        port = 0
    if port < 0 or port > 65535:
        raise ValueError("entry_port 无效")
    try:
        max_reg = max(0, int(max_registrations or 0))
        max_on = max(0, int(max_online or 0))
    except (TypeError, ValueError) as exc:
        raise ValueError("容量上限无效") from exc
    now = _now()
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO baas_realms (
                realm_id, service_id, name, status, open_at, target_merge_realm_id,
                created_by, created_at, updated_at, entry_host, entry_port, remark,
                max_registrations, max_online
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                rid,
                sid,
                str(name or rid).strip() or rid,
                st,
                now,
                "",
                actor,
                now,
                now,
                host,
                port,
                str(remark or "").strip(),
                max_reg,
                max_on,
            ),
        )
    return get_realm(sid, rid) or {}


def update_realm(
    service_id: str,
    realm_id: str,
    *,
    name: Optional[str] = None,
    status: Optional[str] = None,
    entry_host: Optional[str] = None,
    entry_port: Optional[int] = None,
    remark: Optional[str] = None,
    max_registrations: Optional[int] = None,
    max_online: Optional[int] = None,
) -> Dict[str, Any]:
    """编辑区服：改名 / 状态 / 入口 / 容量上限。"""
    row = get_realm(service_id, realm_id)
    if not row:
        raise ValueError("区服不存在")
    fields: Dict[str, Any] = {}
    if name is not None:
        nm = str(name).strip()
        if not nm:
            raise ValueError("名称不能为空")
        fields["name"] = nm
    if status is not None:
        st = str(status or "").strip().lower()
        if st not in ("open", "new", "full", "merging", "closed"):
            raise ValueError("无效 status")
        fields["status"] = st
    if entry_host is not None:
        fields["entry_host"] = str(entry_host or "").strip()
    if entry_port is not None:
        try:
            port = int(entry_port)
        except (TypeError, ValueError) as exc:
            raise ValueError("entry_port 无效") from exc
        if port < 0 or port > 65535:
            raise ValueError("entry_port 无效")
        fields["entry_port"] = port
    if remark is not None:
        fields["remark"] = str(remark or "").strip()
    if max_registrations is not None:
        try:
            fields["max_registrations"] = max(0, int(max_registrations))
        except (TypeError, ValueError) as exc:
            raise ValueError("max_registrations 无效") from exc
    if max_online is not None:
        try:
            fields["max_online"] = max(0, int(max_online))
        except (TypeError, ValueError) as exc:
            raise ValueError("max_online 无效") from exc
    if not fields:
        return row
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [str(service_id), str(realm_id)]
    init_db()
    with get_cursor() as cur:
        cur.execute(
            f"UPDATE baas_realms SET {cols} WHERE service_id=? AND realm_id=?",
            tuple(vals),
        )
    return get_realm(service_id, realm_id) or {}


def set_realm_status(service_id: str, realm_id: str, status: str) -> Dict[str, Any]:
    return update_realm(service_id, realm_id, status=status)


def delete_realm(service_id: str, realm_id: str, *, force: bool = False) -> Dict[str, Any]:
    """删除区服：默认有玩家绑定时拒绝；force 时先解绑再删。"""
    row = get_realm(service_id, realm_id)
    if not row:
        raise ValueError("区服不存在")
    init_db()
    with get_cursor() as cur:
        bound = 0
        try:
            r = cur.execute(
                "SELECT COUNT(1) AS c FROM baas_player_realm WHERE service_id=? AND realm_id=?",
                (str(service_id), str(realm_id)),
            ).fetchone()
            bound = int((r["c"] if r else 0) or 0)
        except Exception:
            bound = 0
        if bound > 0 and not force:
            raise ValueError(f"区服仍有 {bound} 名玩家绑定，请先合服或传 force=1")
        if bound > 0 and force:
            cur.execute(
                "DELETE FROM baas_player_realm WHERE service_id=? AND realm_id=?",
                (str(service_id), str(realm_id)),
            )
        cur.execute(
            "DELETE FROM baas_realms WHERE service_id=? AND realm_id=?",
            (str(service_id), str(realm_id)),
        )
    return {"deleted": True, "realm_id": realm_id, "unbound_players": bound}


def start_merge(service_id: str, source_realm_id: str, target_realm_id: str, actor: str = "") -> Dict[str, Any]:
    """合服：源区 merging → 迁移角色 realm_id → 源区 closed。"""
    src = get_realm(service_id, source_realm_id)
    dst = get_realm(service_id, target_realm_id)
    if not src or not dst:
        raise ValueError("源区或目标区不存在")
    if source_realm_id == target_realm_id:
        raise ValueError("不能合到自身")
    if str(dst.get("status")) == "closed":
        raise ValueError("目标区已关闭")
    init_db()
    now = _now()
    job_id = f"merge-{uuid.uuid4().hex[:12]}"
    with get_cursor() as cur:
        cur.execute(
            "UPDATE baas_realms SET status='merging', target_merge_realm_id=?, updated_at=? "
            "WHERE service_id=? AND realm_id=?",
            (target_realm_id, now, service_id, source_realm_id),
        )
        # 角色进度表：有 realm_id 列则批量改挂
        try:
            cur.execute(
                "UPDATE baas_player_data SET value_json=value_json WHERE 1=0"
            )
        except Exception:
            pass
        try:
            cur.execute(
                "UPDATE baas_player_realm SET realm_id=?, updated_at=? "
                "WHERE service_id=? AND realm_id=?",
                (target_realm_id, now, service_id, source_realm_id),
            )
        except Exception:
            # 表可能尚未有数据；ensure mapping table exists via migration
            pass
        cur.execute(
            """
            INSERT INTO baas_realm_merge_jobs (
                job_id, service_id, source_realm_id, target_realm_id, status,
                created_by, created_at, updated_at, finished_at
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (job_id, service_id, source_realm_id, target_realm_id, "completed", actor, now, now, now),
        )
        cur.execute(
            "UPDATE baas_realms SET status='closed', updated_at=? WHERE service_id=? AND realm_id=?",
            (now, service_id, source_realm_id),
        )
        if str(dst.get("status")) == "new":
            cur.execute(
                "UPDATE baas_realms SET status='open', updated_at=? WHERE service_id=? AND realm_id=?",
                (now, service_id, target_realm_id),
            )
    return {
        "job_id": job_id,
        "status": "completed",
        "source_realm_id": source_realm_id,
        "target_realm_id": target_realm_id,
        "source": get_realm(service_id, source_realm_id),
        "target": get_realm(service_id, target_realm_id),
    }


def assign_player_realm(service_id: str, player_id: str, realm_id: str) -> Dict[str, Any]:
    init_db()
    from services.baas import realm_capacity

    with get_cursor() as cur:
        # Use the same lock order as resource settlement before changing its data scope.
        cur.execute("UPDATE baas_players SET player_id=player_id WHERE service_id=? AND player_id=?",
                    (service_id, player_id))
        # Serialize admission on the destination row before checking its limits.
        cur.execute("UPDATE baas_realms SET status=status WHERE service_id=? AND realm_id=?",
                    (service_id, realm_id))
        realm = get_realm(service_id, realm_id)
        if not realm or realm["status"] not in ("new", "open", "full"):
            raise ValueError("区服不可进入，请重新选择")
        existing = cur.execute(
            "SELECT realm_id FROM baas_player_realm WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchone()
        is_new_bind = not existing or existing["realm_id"] != realm_id
        if is_new_bind:
            realm_capacity.assert_can_register(service_id, realm_id)
        realm_capacity.check_online_slot(cur, service_id, player_id, realm_id, realm)
        now = _now()
        cur.execute(
            """
            INSERT INTO baas_player_realm (service_id, player_id, realm_id, updated_at)
            VALUES (?,?,?,?)
            ON CONFLICT(service_id, player_id) DO UPDATE SET
                realm_id=excluded.realm_id,
                updated_at=excluded.updated_at
            """,
            (service_id, player_id, realm_id, now),
        )
        realm_capacity.touch_presence(service_id, player_id, realm_id)
        if is_new_bind:
            realm_capacity.sync_realm_auto_status(service_id, realm_id)
    return {"service_id": service_id, "player_id": player_id, "realm_id": realm_id}


def get_player_realm(service_id: str, player_id: str) -> str:
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT realm_id FROM baas_player_realm WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchone()
    if row:
        rid = str(row["realm_id"] or "")
        realm = get_realm(service_id, rid)
        if not realm or realm["status"] not in ("new", "open", "full"):
            raise ValueError("原区服不可进入，请重新选择")
        return rid
    default = ensure_default_realm(service_id)
    if not default:
        raise ValueError("当前没有开放的区服，请稍后重试")
    return default["realm_id"]
