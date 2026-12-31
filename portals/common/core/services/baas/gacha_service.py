"""Select the project's draw policy or the configured pool adapter."""
from services.baas.projects import bind

list_pools = bind("gacha", "list_pools")
get_pity_state = bind("gacha", "get_pity_state")
pull = bind("gacha", "pull")
