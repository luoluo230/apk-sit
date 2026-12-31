"""Project progress. Server events and verified reports share the same state transition."""
from datetime import datetime, timezone, timedelta
from services.baas.helpers import _now_iso


def period(kind, cfg):
    day = datetime.now(timezone.utc) + timedelta(minutes=cfg.get("offset_minutes", 0))
    if kind == "weekly":
        day -= timedelta(days=day.weekday())
    return kind + ":" + day.date().isoformat()


def tasks(cfg):
    result = {}
    for kind in ("daily", "weekly"):
        prefix = period(kind, cfg)
        for item in cfg.get(kind + "_tasks", []):
            key = item["id"]
            if key in result:
                raise ValueError("任务 ID 重复")
            result[key] = (kind, prefix + ":" + key, item)
    return result


def advance(cur, service, player, key, value, target, kind=None, *, delta=False):
    task = kind is not None
    table, column = ("baas_periodic_tasks", "task_id") if task else ("baas_player_achievements", "achievement_id")
    if type(value) is not int or value < 0:
        raise ValueError("无效进度")
    # Serialize increments and claims on the player row on both DB backends.
    cur.execute("UPDATE baas_players SET player_id=player_id WHERE service_id=? AND player_id=?", (service, player))
    where = f"service_id=? AND player_id=? AND {column}=?"
    identity = (service, player, key)
    row = cur.execute(f"SELECT status,progress FROM {table} WHERE {where}", identity).fetchone()
    if row and row["status"] in ("claimed", "completed"):
        return dict(status=row["status"], progress=row["progress"])
    previous = row["progress"] if row else 0
    value = min(target, previous + value if delta else max(value, previous))
    status = "completed" if value >= target else ("active" if task else "in_progress")
    extra = ",task_type" if task else ""
    params = (*identity, value, status, _now_iso(), "") + ((kind,) if task else ())
    cur.execute(f"INSERT INTO {table}(service_id,player_id,{column},progress,status,updated_at,claimed_at{extra}) "
                f"VALUES({','.join('?' for _ in params)}) ON CONFLICT(service_id,player_id,{column}) DO UPDATE SET "
                "progress=excluded.progress,status=excluded.status,updated_at=excluded.updated_at "
                f"WHERE {table}.status NOT IN ('claimed','completed')", params)
    return dict(status=status, progress=value)


def claim(cur, service, player, key, definition, *, task):
    table, column = ("baas_periodic_tasks", "task_id") if task else ("baas_player_achievements", "achievement_id")
    now = _now_iso()
    row = cur.execute(f"UPDATE {table} SET status='claimed',claimed_at=?,updated_at=? "
                      f"WHERE service_id=? AND player_id=? AND {column}=? AND status='completed' RETURNING status",
                      (now, now, service, player, key)).fetchone()
    if not row:
        raise ValueError("任务未完成" if task else "成就未完成")
    if definition.get("rewards"):
        from services.baas.resource_service import grant_rewards
        grant_rewards(cur, service, player, definition["rewards"])
    return now
