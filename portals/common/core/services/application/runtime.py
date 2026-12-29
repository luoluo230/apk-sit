"""Explicit process startup, separate from Flask application construction."""
import logging
import os
import threading

from config import Config
from services.portal import current_portal_mode

logger = logging.getLogger(__name__)
_start_lock = threading.Lock()
_started_pid = None


def start_services():
    global _started_pid
    with _start_lock:
        if _started_pid == os.getpid():
            return False
        _start_services()
        _started_pid = os.getpid()
        return True


def _startup_checks():
    from config import DATA_DIR

    log_dir = Config.LOG_DIR
    if not os.path.isdir(DATA_DIR):
        os.makedirs(DATA_DIR, exist_ok=True)
        logger.info("created data dir: %s", DATA_DIR)
    if not os.path.isdir(log_dir):
        os.makedirs(log_dir, exist_ok=True)
        logger.info("created log dir: %s", log_dir)
    test_file = os.path.join(log_dir, ".write_test")
    try:
        with open(test_file, "w", encoding="utf-8") as fp:
            fp.write("1")
        os.remove(test_file)
    except OSError as exc:
        logger.warning("log dir is not writable %s: %s", log_dir, exc)


def _start_services():
    from config import require_production_database, require_production_secrets
    from services import startup

    require_production_secrets()
    require_production_database()

    try:
        from models.db import init_db

        init_db()
    except Exception:
        if Config.is_production():
            raise
        logger.warning("database init failed", exc_info=True)

    _startup_checks()
    startup.purge_design_demo_topology_seeds()
    base_url = startup.write_base_url_file()
    startup.write_jenkins_clone_env()
    startup.apply_jenkins_clone_overlay()

    enable_download_service = str(os.getenv("ENABLE_DOWNLOAD_FILE_SERVICE", "true")).lower() in ("true", "1", "yes")
    enable_scheduler = str(os.getenv("ENABLE_BACKGROUND_SCHEDULER", "true")).lower() in ("true", "1", "yes")

    if enable_download_service:
        startup.start_download_service()
    try:
        if enable_scheduler:
            t = threading.Thread(target=startup.run_background_scheduler, daemon=True)
            t.start()
    except Exception:
        logger.exception("background scheduler not started")
        raise

    local_ip = startup.get_lan_ip()
    pub_url = f"{base_url}/pub/download/xxx.apk"
    public_base = Config.get_public_base_url()
    https_hint = ""
    if public_base and public_base.lower().startswith("https://"):
        https_hint = "\n[HTTPS enabled] Make sure Nginx/Caddy reverse proxy is configured."
    startup_banner = (
        "\n"
        "========================================\n"
        " APK Download Center started\n"
        f" Mode:    {current_portal_mode()}\n"
        f" Local:   http://localhost:{Config.PORT}\n"
        f" LAN:     http://{local_ip}:{Config.PORT}\n"
        f" Public:  {public_base or 'PUBLIC_URL not configured'}\n"
        f" Sample:  {pub_url}\n"
        f" APK dir: {Config.APK_DIR}\n"
        f" Jenkins: {Config.JENKINS_URL}\n"
        f" Health:  /health\n"
        "========================================"
    )
    try:
        print(startup_banner + https_hint)
    except Exception:
        pass
    logger.info("APK site started")
