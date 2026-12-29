"""Flask application factory. Creating an instance never starts worker threads."""
import os
from pathlib import Path

from flask import Flask

from config import Config, load_dotenv


def create_app(settings=None):
    load_dotenv()
    from services.portal import normalize_portal_mode
    from .extensions import configure_extensions
    from .http import register_http
    from .routing import register_routes

    app = Flask("app_new", root_path=str(Path(__file__).resolve().parents[2]))
    app.config.from_mapping(
        APP_PORTAL_MODE=os.getenv("APP_PORTAL_MODE") or Config.PORTAL_MODE,
        PORTAL_SERVER_FRAMEWORKS=os.getenv("PORTAL_SERVER_FRAMEWORKS", "all"),
        BAAS_STANDALONE=False,
        MAX_CONTENT_LENGTH=100 * 1024 * 1024,
        WTF_CSRF_ENABLED=True,
        WTF_CSRF_CHECK_DEFAULT=True,
        WTF_CSRF_SSL_STRICT=False,
        WTF_CSRF_TIME_LIMIT=None,
        SESSION_TYPE=os.getenv("SESSION_TYPE", ""),
        REDIS_URL=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
        SESSION_KEY_PREFIX=os.getenv("SESSION_KEY_PREFIX", "apk_site:sess:"),
        RUNTIME_ENTRYPOINT=os.getenv("RUNTIME_ENTRYPOINT", ""),
        RUNTIME_ENTRY_VERSION=os.getenv("RUNTIME_ENTRY_VERSION", ""),
        APK_PORT=os.getenv("APK_PORT", str(Config.PORT)),
    )
    if settings:
        app.config.update(settings)
    app.config["APP_PORTAL_MODE"] = normalize_portal_mode(app.config["APP_PORTAL_MODE"])
    if not app.secret_key:
        app.secret_key = Config.get_secret_key()
    csrf = configure_extensions(app)
    with app.app_context():
        register_http(app)
        register_routes(app, csrf)
    return app
