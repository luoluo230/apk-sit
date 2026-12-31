"""Dispatch requests through the service project binding."""
from services.baas.projects import bind

get_active_season = bind("guild_war", "get_active_season", 0)
register_guild = bind("guild_war", "register_guild", 0)
submit_battle_result = bind("guild_war", "submit_battle_result", 0)
cross_server_top = bind("guild_war", "cross_server_top", 0)
