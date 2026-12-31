"""Dispatch requests through the service project binding."""
from services.baas.projects import bind

get_roster = bind("hero", "get_roster", 0)
grant_hero = bind("hero", "grant_hero", 1)
bootstrap_new_player = bind("hero", "bootstrap_new_player", 1)
level_up = bind("hero", "level_up", 0)
equip = bind("hero", "equip", 0)
team_json_from_roster = bind("hero", "team_json_from_roster", 0)
