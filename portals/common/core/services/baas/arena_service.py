"""Dispatch requests through the service project binding."""
from services.baas.projects import bind

get_state = bind("arena", "get_state", 0)
update_defense = bind("arena", "update_defense", 0)
list_opponents = bind("arena", "list_opponents", 0)
get_defense = bind("arena", "get_defense", 0)
start_battle = bind("arena", "start_battle", 0)
settle_battle = bind("arena", "settle_battle", 0)
