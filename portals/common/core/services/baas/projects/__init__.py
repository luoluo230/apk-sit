"""Trusted project adapters are installed by server startup code, never by a client."""
from importlib import import_module

_PACKS = {"afk": {}}
_MODULES = frozenset(("pve", "arena", "hero", "tower", "idle", "guild_war", "delivery", "authorize", "progress"))


def register(name, **modules):
    if not name or name in _PACKS or not modules or not modules.keys() <= _MODULES:
        raise ValueError("Invalid or duplicate project pack")
    _PACKS[name] = dict(modules)


def pack(service_id):
    from services.baas.service_crud import get_service
    svc = get_service(service_id) or {}
    return (svc.get("feature_configs", {}).get("project") or {}).get("pack", "")


def require_afk(service_id):
    if pack(service_id) != "afk":
        raise ValueError("项目未启用该扩展")


def supports(name, module):
    return module in _MODULES if name == "afk" else module in _PACKS.get(name, {})


def has_player_bootstrap(name):
    if name == "afk":
        return True
    adapter = _PACKS.get(name, {}).get("hero")
    return callable(getattr(adapter, "bootstrap_new_player", None))


def validate(cfg):
    name = cfg.get("pack", "")
    if not isinstance(name, str) or (name and name not in _PACKS):
        raise ValueError("Unknown server project pack")
    scope = cfg.get("scope", "account")
    if scope not in ("account", "realm"):
        raise ValueError("Invalid project data scope")
    return {"pack": name, "scope": scope}


def storage_player(service, player):
    from services.baas.service_crud import get_service
    project = (get_service(service) or {}).get("feature_configs", {}).get("project") or {}
    if project.get("scope") != "realm":
        return player
    from services.baas.realm_service import get_player_realm
    return f"{player}:{get_player_realm(service, player)}"


def bind(module, method, service_index=0):
    def invoke(*args, **kwargs):
        from services.baas.service_crud import feature_enabled
        sid = args[service_index] if len(args) > service_index else kwargs["service_id"]
        name = pack(sid)
        if not supports(name, module) or not feature_enabled(sid, "guild" if module == "guild_war" else module):
            raise ValueError("项目未启用该玩法")
        policy = (import_module("services.baas.projects.afk." + module + "_service")
                  if name == "afk" else _PACKS[name][module])
        handler = getattr(policy, method, None)
        if not callable(handler):
            raise ValueError("项目未提供此操作")
        return handler(*args, **kwargs)

    invoke.__name__ = method
    return invoke


def deliver(cur, service, player, key, amount):
    """Fulfill non-wallet outputs inside the resource transaction."""
    name = pack(service)
    if name == "afk":
        from services.baas.projects.afk import deliver_reward
        return deliver_reward(cur, service, player, key, amount)
    handler = _PACKS.get(name, {}).get("delivery")
    if handler is None:
        from services.baas.resource_service import grant_rewards
        return grant_rewards(cur, service, player, {key: amount})
    if handler(cur, service, player, key, amount) is not True:
        raise ValueError("项目未确认发放")


def authorize(cur, service, player, guard):
    name = pack(service)
    if name == "afk":
        from services.baas.projects.afk import authorized
        handler = authorized
    else:
        handler = _PACKS.get(name, {}).get("authorize")
    if not callable(handler) or handler(cur, service, player, guard) is not True:
        raise ValueError("不满足项目操作条件")


def verified_progress(service, player, category, key, body):
    verifier = _PACKS.get(pack(service), {}).get("progress")
    if not callable(verifier):
        raise ValueError("该进度仅支持服务端事件")
    value = verifier(service, player, category, key, body)
    if type(value) is not int or value < 0:
        raise ValueError("项目未确认进度")
    return value
