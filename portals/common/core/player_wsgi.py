"""Standalone player portal WSGI entry."""
from services.application import create_app
from utils import setup_logging

setup_logging()
app = create_app({"APP_PORTAL_MODE": "player"})
