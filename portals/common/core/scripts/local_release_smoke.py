"""Run opt-in release HTTP tests against a private, disposable Flask instance."""
import logging
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from werkzeug.serving import make_server

from workstation_browser_gate import CORE, isolated_site


def seed(base, key):
    from models.db import get_cursor
    from repositories.admin.projects_repo import upsert_project
    from services.release.scope_ids import build_scope_id, project_slug
    from services.release.storage import _upsert_bundle, upsert_scope

    pid = "gatecheck"
    upsert_project(pid, {"name": "回归项目", "created_by": "林遥", "server_mode": "topology",
                         "game_id": pid, "game_key": key, "status": "active"})
    scope = build_scope_id(project_slug(pid), "development", "1001", "android")
    data = dict(project_id=pid, scope_id=scope, env_key="development", channel_id="1001", platform="android")
    upsert_scope({**data, "active_bundle_id": "local-bundle"})
    client = dict(version_name="1.0.0", version_code="10", platform="android", min_client_version="1.0.0",
                  max_client_version="1.0.0", catalog_url=base + "/local-catalog.json",
                  resource_relative_path="Development/official/android", catalog_file_name="local-catalog.json",
                  is_revoked=False, force_update=False, rollout_percentage=100)
    with get_cursor() as cur:
        _upsert_bundle(cur, {**data, "bundle_id": "local-bundle", "publish_status": "published",
                             "client": client, "server": {"network_profile_snapshot": {
                                 "gateway_ws": "ws://127.0.0.1:15050"}}})
    return pid, scope


def main():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    password, key = secrets.token_urlsafe(), secrets.token_urlsafe()
    with TemporaryDirectory(ignore_cleanup_errors=True) as root:
        app, db = isolated_site(Path(root), password)
        app.add_url_rule("/local-catalog.json", "test_catalog", lambda: {"entries": []})
        server = make_server("127.0.0.1", 0, app, threaded=True)
        base = f"http://127.0.0.1:{server.server_port}"
        pid, scope = seed(base, key)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            env = dict(os.environ, RUN_RELEASE_HUB_LIVE_E2E="1", RUN_RELEASE_JOURNEY_SMOKE="1",
                       RELEASE_GATE_BASE_URL=base, RELEASE_GATE_PROJECT_ID=pid, RELEASE_GATE_USERNAME="林遥",
                       RELEASE_GATE_PASSWORD=password, RELEASE_GATE_GAME_ID=pid, RELEASE_GATE_GAME_KEY=key,
                       RELEASE_GATE_SCOPE_ID=scope, RELEASE_GATE_PLATFORM="android", RELEASE_GATE_CHANNEL="1001",
                       RELEASE_GATE_VERSION_NAME="1.0.0", ISOLATED_RELEASE_SMOKE="1", PYTHONUTF8="1",
                       NO_PROXY="127.0.0.1", REQUIRE_FORCE_UPDATE="0")
            return subprocess.call([sys.executable, "-m", "pytest", "-q", "--tb=short",
                                    "tests/e2e/test_release_hub_e2e.py::ReleaseHubLiveServerE2ETests",
                                    "tests/e2e/test_release_journey_smoke.py"], cwd=CORE, env=env)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            db.reset_db_connection(close_all=True)


if __name__ == "__main__":
    sys.exit(main())
