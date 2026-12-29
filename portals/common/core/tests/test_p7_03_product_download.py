"""Run player cases with fresh config, Flask routes and import-time stores."""
import subprocess
import sys
from pathlib import Path


def test_isolated_player_downloads():
    cases = Path(__file__).with_name("player_download_cases.py")
    subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "-q", str(cases)], check=True)
