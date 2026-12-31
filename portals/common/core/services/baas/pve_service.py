"""Dispatch requests through the service project binding."""
from services.baas.projects import bind

get_stamina = bind("pve", "get_stamina", 0)
get_progress = bind("pve", "get_progress", 0)
start_battle = bind("pve", "start_battle", 0)
settle_battle = bind("pve", "settle_battle", 0)
