"""Run project entry, access and release contract tests without site data."""
import os
from pathlib import Path
import sys
import tempfile

CORE = Path(__file__).resolve().parents[1]
SUITES = (
    "project_onboarding", "project_landing", "p4_01_baas_nav_realms", "shell_nav",
    "order_state_machine", "release_env_registry", "release_build_identity",
    "release_policy_service", "scope_resolver", "p7_01b_project_routes",
    "production_startup_gates", "p7_ci_inputs", "p7_brand_profile", "p7_app_factory", "p7_archive",
    "project_registry", "baas_scale_profiles", "project_storage_contract", "version_create", "field_ownership",
    "release_journey_flow", "channel_journey", "release_publish_integration", "environment_runtime_overview",
    "build_trigger_unified", "deferred_backlog_items", "devstack_client_sync", "verify_hotupdate_config_checksum",
)


def main() -> int:
    sys.path.insert(0, str(CORE))
    os.environ.update(DATABASE_URL="sqlite://", USE_SQLITE="true", APP_PORTAL_MODE="admin",
                      BAAS_STANDALONE="0", PORTAL_SERVER_FRAMEWORKS="all", APK_DEBUG="false",
                      ENABLE_DOWNLOAD_FILE_SERVICE="false", ENABLE_BACKGROUND_SCHEDULER="false")
    os.environ.pop("P7_TEST_POSTGRES", None)
    import config
    import pytest

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        config.DATA_DIR = root
        config.load_dotenv = lambda *args, **kwargs: None
        paths = [str(CORE / "tests" / f"test_{name}.py") for name in SUITES]
        return pytest.main(["-q", "--tb=short", "-p", "no:cacheprovider", *paths])


if __name__ == "__main__":
    sys.exit(main())
