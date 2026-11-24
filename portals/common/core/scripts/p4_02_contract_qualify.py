#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI: BaaS contract qualify → docs/evidence/p4_02_contract_*.json"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CORE = ROOT / "portals" / "common" / "core"
sys.path.insert(0, str(CORE))


def main() -> int:
    parser = argparse.ArgumentParser(description="P4-02 contract qualify")
    parser.add_argument("--base-url", default=os.environ.get("BAAS_BASE_URL", "http://127.0.0.1:5003"))
    parser.add_argument("--service-id", required=True)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--game-id", default="")
    parser.add_argument("--game-key", default="")
    parser.add_argument("--use-local-app", action="store_true")
    args = parser.parse_args()

    from services.baas.qualify.contract_runner import FlaskClientAdapter, run_contract

    http = None
    base = args.base_url
    if args.use_local_app:
        os.environ.setdefault("APK_DEBUG", "false")
        from app_new import app

        http = FlaskClientAdapter(app.test_client())
        base = "http://local.test"

    report = run_contract(
        base_url=base,
        service_id=args.service_id,
        api_key=args.api_key,
        game_id=args.game_id,
        game_key=args.game_key,
        http=http,
    )
    out_dir = ROOT / "docs" / "evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"p4_02_contract_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"evidence": str(path), "ok": report.get("ok")}, ensure_ascii=False))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
