"""Dispatch requests through the service project binding."""
from services.baas.projects import bind

get_status = bind("idle", "get_status", 0)
claim = bind("idle", "claim", 0)
