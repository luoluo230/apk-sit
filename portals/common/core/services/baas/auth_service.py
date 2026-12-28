# -*- coding: utf-8 -*-
"""Player auth for casual BaaS."""

from __future__ import annotations

import json
import re
import hashlib
import hmac
from typing import Any, Dict, Optional, Tuple

from models.db import get_cursor, init_db
from services.baas.helpers import _json_dump, _json_load, _now_iso, new_id, new_player_token, token_expiry
from services.baas.service_crud import feature_enabled, get_feature_config


_PASSWORD_PBKDF2_ITERATIONS = 310_000
_PASSWORD_PBKDF2_PREFIX = "pbkdf2_sha256"


def _assert_not_banned(service_id: str, player_id: str) -> None:
    from services.baas.gm_service import is_player_banned

    if is_player_banned(service_id, player_id):
        raise ValueError("账号已被封禁")


def _player_row(row) -> Dict[str, Any]:
    if not row:
        return {}
    return {
        "player_id": row["player_id"],
        "service_id": row["service_id"],
        "auth_provider": row["auth_provider"],
        "external_id": row["external_id"],
        "display_name": row["display_name"],
        "profile": _json_load(row["profile_json"], {}),
        "token": row["token"],
        "token_expires_at": row["token_expires_at"],
    }


def _ensure_login_enabled(service_id: str) -> Dict[str, Any]:
    if not feature_enabled(service_id, "login"):
        raise ValueError("登录功能未启用")
    return get_feature_config(service_id, "login")


def guest_login(service_id: str, *, display_name: str = "", guest_id: str = "") -> Dict[str, Any]:
    cfg = _ensure_login_enabled(service_id)
    if not cfg.get("guest_login_enabled", True):
        raise ValueError("游客登录未启用")
    external_id = _guest_external_id(guest_id)
    init_db()
    with get_cursor() as cur:
        existing = cur.execute(
            "SELECT * FROM baas_players WHERE service_id=? AND auth_provider='guest' AND external_id=?",
            (service_id, external_id),
        ).fetchone()
        # A guest upgraded in place keeps its opaque installation identity in
        # a normalized, indexed alias table.  This avoids an O(player-count)
        # profile_json scan on normal application startup.
        if not existing and guest_id:
            existing = cur.execute(
                """
                SELECT p.* FROM baas_player_identity_aliases a
                JOIN baas_players p ON p.service_id=a.service_id AND p.player_id=a.player_id
                WHERE a.service_id=? AND a.alias_type='guest_installation' AND a.alias_value=?
                """,
                (service_id, external_id),
            ).fetchone()
        if existing:
            _assert_not_banned(service_id, existing["player_id"])
            return _refresh_token(cur, existing, cfg)
    return _create_session(service_id, "guest", external_id, display_name or f"游客{external_id[-6:]}", cfg)


def _guest_external_id(value: str) -> str:
    """Accept only an opaque, client-generated installation identifier.

    The identifier is deliberately not derived from a hardware ID.  It has no
    account-recovery value and is scoped by service_id when looked up above.
    """
    candidate = str(value or "").strip()
    if not candidate:
        return new_id("guest_")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{16,128}", candidate):
        raise ValueError("游客设备标识格式无效")
    return candidate


def password_login(service_id: str, *, username: str, password: str) -> Dict[str, Any]:
    cfg = _ensure_login_enabled(service_id)
    if not cfg.get("password_login_enabled", True):
        raise ValueError("账号密码登录未启用")
    uname = str(username or "").strip()
    pwd = str(password or "").strip()
    if not uname or not pwd:
        raise ValueError("用户名和密码必填")
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            """
            SELECT * FROM baas_players
            WHERE service_id=? AND auth_provider='password' AND external_id=?
            """,
            (service_id, uname),
        ).fetchone()
        if not row:
            # Do not reveal whether a password account has been registered.
            raise ValueError("账号或密码错误")
        profile = _json_load(row["profile_json"], {})
        if not _verify_password(pwd, profile.get("password_salt") or "", profile.get("password_hash") or ""):
            raise ValueError("账号或密码错误")
        # Upgrade historical single-round SHA-256 records only after a successful
        # login.  The old digest remains readable during a rolling deployment,
        # while every active account converges to the stronger representation.
        if not str(profile.get("password_hash") or "").startswith(_PASSWORD_PBKDF2_PREFIX + "$"):
            profile["password_hash"] = _hash_password(pwd, profile.get("password_salt") or "")
            cur.execute(
                "UPDATE baas_players SET profile_json=?, updated_at=? WHERE service_id=? AND player_id=?",
                (_json_dump(profile), _now_iso(), service_id, row["player_id"]),
            )
        _assert_not_banned(service_id, row["player_id"])
        return _refresh_token(cur, row, cfg)


def register_password(service_id: str, *, username: str, password: str, display_name: str = "") -> Dict[str, Any]:
    cfg = _ensure_login_enabled(service_id)
    if not cfg.get("password_login_enabled", True):
        raise ValueError("账号密码登录未启用")
    uname = str(username or "").strip()
    pwd = str(password or "").strip()
    if len(uname) < 3:
        raise ValueError("用户名至少 3 个字符")
    if len(pwd) < 6:
        raise ValueError("密码至少 6 个字符")
    init_db()
    with get_cursor() as cur:
        exists = cur.execute(
            "SELECT 1 FROM baas_players WHERE service_id=? AND auth_provider='password' AND external_id=?",
            (service_id, uname),
        ).fetchone()
        if exists:
            raise ValueError("账号已存在")
        salt = new_id("s_")
        profile = {"password_salt": salt, "password_hash": _hash_password(pwd, salt)}
        return _create_session(
            service_id,
            "password",
            uname,
            display_name or uname,
            cfg,
            profile=profile,
            cur=cur,
        )


def bind_password(
    service_id: str,
    *,
    player_id: str,
    username: str,
    password: str,
    display_name: str = "",
) -> Dict[str, Any]:
    """Upgrade an authenticated guest in place without moving game state.

    The player row is the parent of AFK inventory/progression records, so changing
    its identity provider preserves every server-owned child record atomically.
    """
    cfg = _ensure_login_enabled(service_id)
    if not cfg.get("password_login_enabled", True):
        raise ValueError("账号密码登录未启用")
    uname = str(username or "").strip()
    pwd = str(password or "").strip()
    if len(uname) < 3:
        raise ValueError("用户名至少 3 个字符")
    if len(pwd) < 6:
        raise ValueError("密码至少 6 个字符")

    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_players WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchone()
        if not row:
            raise ValueError("玩家不存在")
        _assert_not_banned(service_id, player_id)
        existing = cur.execute(
            "SELECT player_id FROM baas_players WHERE service_id=? AND auth_provider='password' AND external_id=?",
            (service_id, uname),
        ).fetchone()
        if existing and str(existing["player_id"]) != str(player_id):
            raise ValueError("账号已存在")

        profile = _json_load(row["profile_json"], {})
        guest_external_id = ""
        if str(row["auth_provider"] or "") == "guest":
            guest_external_id = str(row["external_id"] or "")
            profile["guest_installation_id"] = guest_external_id
        salt = new_id("s_")
        profile["password_salt"] = salt
        profile["password_hash"] = _hash_password(pwd, salt)
        name = str(display_name or "").strip() or str(row["display_name"] or uname)
        cur.execute(
            """
            UPDATE baas_players
            SET auth_provider='password', external_id=?, display_name=?, profile_json=?, updated_at=?
            WHERE service_id=? AND player_id=?
            """,
            (uname, name, _json_dump(profile), _now_iso(), service_id, player_id),
        )
        if guest_external_id:
            now = _now_iso()
            cur.execute(
                """
                INSERT INTO baas_player_identity_aliases (
                    service_id, alias_type, alias_value, player_id, created_at, updated_at
                ) VALUES (?, 'guest_installation', ?, ?, ?, ?)
                ON CONFLICT(service_id, alias_type, alias_value) DO UPDATE SET
                    player_id=excluded.player_id, updated_at=excluded.updated_at
                """,
                (service_id, guest_external_id, player_id, now, now),
            )
        bound = cur.execute(
            "SELECT * FROM baas_players WHERE service_id=? AND player_id=?",
            (service_id, player_id),
        ).fetchone()
        return _refresh_token(cur, bound, cfg)


def refresh_token(service_id: str, player_id: str, token: str) -> Dict[str, Any]:
    cfg = _ensure_login_enabled(service_id)
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_players WHERE service_id=? AND player_id=? AND token=?",
            (service_id, player_id, token),
        ).fetchone()
        if not row:
            raise ValueError("会话无效")
        return _refresh_token(cur, row, cfg)


def resolve_player(service_id: str, player_id: str, token: str) -> Dict[str, Any]:
    init_db()
    with get_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM baas_players WHERE service_id=? AND player_id=? AND token=?",
            (service_id, player_id, token),
        ).fetchone()
        if not row:
            raise ValueError("未授权")
        expires = str(row["token_expires_at"] or "")
        if expires and expires < _now_iso():
            raise ValueError("登录已过期")
        _assert_not_banned(service_id, player_id)
        return _player_row(row)


def _hash_password(password: str, salt: str) -> str:
    """Return a self-describing PBKDF2 digest for password-account storage."""
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        str(password).encode("utf-8"),
        str(salt).encode("utf-8"),
        _PASSWORD_PBKDF2_ITERATIONS,
    ).hex()
    return f"{_PASSWORD_PBKDF2_PREFIX}${_PASSWORD_PBKDF2_ITERATIONS}${digest}"


def _verify_password(password: str, salt: str, stored: str) -> bool:
    """Verify PBKDF2 records and the prior digest during the rolling upgrade."""
    value = str(stored or "")
    if value.startswith(_PASSWORD_PBKDF2_PREFIX + "$"):
        parts = value.split("$", 2)
        if len(parts) != 3:
            return False
        try:
            iterations = int(parts[1])
        except ValueError:
            return False
        if iterations < 100_000 or iterations > 2_000_000:
            return False
        expected = hashlib.pbkdf2_hmac(
            "sha256", str(password).encode("utf-8"), str(salt).encode("utf-8"), iterations
        ).hex()
        return hmac.compare_digest(parts[2], expected)
    legacy = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(value, legacy)


def _create_session(
    service_id: str,
    provider: str,
    external_id: str,
    display_name: str,
    cfg: Dict[str, Any],
    *,
    profile: Optional[Dict[str, Any]] = None,
    cur=None,
) -> Dict[str, Any]:
    player_id = new_id("p_")
    token = new_player_token()
    ttl = int(cfg.get("token_ttl_hours") or 168)
    now = _now_iso()
    expires = token_expiry(ttl)
    prof = dict(profile or {})
    init_db()
    if cur is None:
        with get_cursor() as inner:
            inner.execute(
                """
                INSERT INTO baas_players (
                    player_id, service_id, auth_provider, external_id, display_name,
                    profile_json, token, token_expires_at, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    player_id,
                    service_id,
                    provider,
                    external_id,
                    display_name,
                    _json_dump(prof),
                    token,
                    expires,
                    now,
                    now,
                ),
            )
            from services.baas.hero_service import bootstrap_new_player

            bootstrap_new_player(inner, service_id, player_id)
            try:
                from services.baas.afk.afk_player_bootstrap import bootstrap_new_player as afk_bootstrap
                afk_bootstrap(inner, service_id, player_id)
            except Exception:
                pass
    else:
        cur.execute(
            """
            INSERT INTO baas_players (
                player_id, service_id, auth_provider, external_id, display_name,
                profile_json, token, token_expires_at, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                player_id,
                service_id,
                provider,
                external_id,
                display_name,
                _json_dump(prof),
                token,
                expires,
                now,
                now,
            ),
        )
        from services.baas.hero_service import bootstrap_new_player

        bootstrap_new_player(cur, service_id, player_id)
        try:
            from services.baas.afk.afk_player_bootstrap import bootstrap_new_player as afk_bootstrap
            afk_bootstrap(cur, service_id, player_id)
        except Exception:
            pass
    try:
        from services.baas.afk.afk_retention_hooks import on_player_login
        on_player_login(service_id, player_id)
    except Exception:
        pass
    from services.baas.telemetry.emit import emit_safe

    emit_safe(service_id, "login_success", player_id=player_id, props={"auth_provider": provider, "new_player": True})
    emit_safe(service_id, "session_start", player_id=player_id)
    return {
        "player_id": player_id,
        "token": token,
        "token_expires_at": expires,
        "display_name": display_name,
        "auth_provider": provider,
    }


def _refresh_token(cur, row, cfg: Dict[str, Any]) -> Dict[str, Any]:
    token = new_player_token()
    ttl = int(cfg.get("token_ttl_hours") or 168)
    expires = token_expiry(ttl)
    now = _now_iso()
    cur.execute(
        "UPDATE baas_players SET token=?, token_expires_at=?, updated_at=? WHERE player_id=?",
        (token, expires, now, row["player_id"]),
    )
    data = _player_row(row)
    data["token"] = token
    data["token_expires_at"] = expires
    try:
        from services.baas.afk.afk_retention_hooks import on_player_login
        on_player_login(str(row["service_id"]), str(row["player_id"]))
    except Exception:
        pass
    from services.baas.telemetry.emit import emit_safe

    emit_safe(
        str(row["service_id"]),
        "login_success",
        player_id=str(row["player_id"]),
        props={"auth_provider": data["auth_provider"], "new_player": False},
    )
    emit_safe(str(row["service_id"]), "session_start", player_id=str(row["player_id"]))
    return {
        "player_id": data["player_id"],
        "token": token,
        "token_expires_at": expires,
        "display_name": data["display_name"],
        "auth_provider": data["auth_provider"],
    }
