"""Per-application CSRF, cookies and session backend."""
from flask import Flask

from services.security import configure_session_cookies


def configure_extensions(app):
    configure_session_cookies(app)
    _configure_redis_session(app)
    try:
        from flask_wtf.csrf import CSRFProtect
    except ImportError:
        if app.config["WTF_CSRF_ENABLED"]:
            raise
        return None
    return CSRFProtect(app)


def _configure_redis_session(flask_app: Flask) -> None:
    session_type = (flask_app.config["SESSION_TYPE"] or "").strip().lower()
    if session_type != "redis":
        return
    try:
        import redis
        from flask_session import Session
    except ImportError as exc:
        raise RuntimeError(
            "SESSION_TYPE=redis requires flask-session and redis packages"
        ) from exc
    flask_app.config["SESSION_TYPE"] = "redis"
    flask_app.config["SESSION_REDIS"] = redis.from_url(flask_app.config["REDIS_URL"])
    flask_app.config["SESSION_PERMANENT"] = False
    flask_app.config["SESSION_USE_SIGNER"] = True
    Session(flask_app)
    flask_app.logger.info("Flask session backend: redis")
