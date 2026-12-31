"""Dispatch requests through the service project binding."""
from services.baas.projects import bind

get_progress = bind("tower", "get_progress", 0)
claim_daily_rewards = bind("tower", "claim_daily_rewards", 0)
start_battle_with_assist = bind("tower", "start_battle_with_assist", 0)
start_battle = bind("tower", "start_battle", 0)
settle_battle = bind("tower", "settle_battle", 0)
