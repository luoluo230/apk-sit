"""Optional AFK delivery rules, selected only by the project pack."""


def deliver_reward(cur, service, player, key, amount):
    if key.startswith("hero."):
        from services.baas.hero_service import grant_hero
        if amount != 1:
            raise ValueError("角色奖励数量无效")
        return grant_hero(cur, service, player, int(key[5:]))
    from services.baas.afk.afk_reward_grants import grant_rewards
    return grant_rewards(cur, service, player, {key: amount}, strict=True)


def authorized(cur, service, player, guard):
    from services.baas.afk.afk_guild_service import _member_guild
    from services.baas.service_crud import feature_enabled
    if guard.startswith("cleared.") and guard[8:].isdigit():
        from services.baas.afk.afk_growth_service import _max_cleared_stage
        from services.baas.pve_service import get_progress
        return _max_cleared_stage(get_progress(service, player)) >= int(guard[8:])
    return guard == "guild_member" and feature_enabled(service, "guild") and bool(_member_guild(cur, service, player))
