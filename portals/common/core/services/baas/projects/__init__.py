"""Trusted project adapters are installed by server startup code, never by a client."""
from importlib import import_module

_PACKS = {"afk": {}}
_MODULES = frozenset(("pve", "arena", "hero", "tower", "idle", "guild_war", "gacha"))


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
    return {"pack": name}


def bind(module, method, service_index=0):
    def invoke(*args, **kwargs):
        from services.baas.service_crud import feature_enabled
        sid = args[service_index] if len(args) > service_index else kwargs["service_id"]
        name = pack(sid)
        if module == "gacha" and (name == "afk" or not supports(name, module)):
            from services.baas.projects import configured_pool
            return getattr(configured_pool, method)(*args, **kwargs)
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
