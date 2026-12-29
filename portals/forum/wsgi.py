#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""论坛态（forum）唯一运行入口。"""

import argparse
import os
import sys
from datetime import datetime

CORE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'common', 'core'))
if CORE_DIR not in sys.path:
    sys.path.insert(0, CORE_DIR)

from services.application import create_app
from utils import setup_logging

logger = setup_logging()
app = create_app({
    "APP_PORTAL_MODE": "forum",
    "APK_PORT": os.getenv("FORUM_PORT") or os.getenv("APK_PORT") or "5005",
    "RUNTIME_ENTRYPOINT": "portals/forum/wsgi.py",
    "RUNTIME_ENTRY_VERSION": "2026-05-23-3folder-contract-v1",
})
logger.info("ENTRYPOINT_SIGNATURE portal=%s port=%s entry=%s version=%s ts=%s",
            app.config["APP_PORTAL_MODE"], app.config["APK_PORT"],
            app.config["RUNTIME_ENTRYPOINT"], app.config["RUNTIME_ENTRY_VERSION"],
            datetime.utcnow().isoformat())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=int(app.config["APK_PORT"]))
    args = parser.parse_args()
    app.config["APK_PORT"] = str(args.port)
    app.run(host=os.getenv('APK_HOST', '0.0.0.0'), port=args.port, debug=False)


if __name__ == '__main__':
    main()
