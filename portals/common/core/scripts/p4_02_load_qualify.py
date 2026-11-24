#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI: BaaS business load qualify → docs/evidence/p4_02_load_*.json"""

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
    parser = argparse.ArgumentParser(description="P4-02 load qualify")
    parser.add_argument("--base-url", default=os.environ.get("BAAS_BASE_URL", "http://127.0.0.1:5003"))
    parser.add_argument("--service-id", required=True)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--tier", default="S", choices=["S", "M", "L"])
    parser.add_argument("--smoke", action="store_true", help="use load_smoke targets (lab evidence)")
    parser.add_argument("--full", action="store_true", help="use full production targets")
    parser.add_argument("--game-id", default="")
    parser.add_argument("--game-key", default="")
    parser.add_argument("--use-local-app", action="store_true")
    parser.add_argument("--duration", type=int, default=0)
    args = parser.parse_args()

    smoke = True
    if args.full:
        smoke = False
    elif args.smoke:
        smoke = True

    from services.baas.qualify.load_runner import run_load

    flask_client = None
    base = args.base_url
    if args.use_local_app:
        os.environ.setdefault("APK_DEBUG", "false")
        from app_new import app

        flask_client = app.test_client()
        base = "http://local.test"

    report = run_load(
        base_url=base,
        service_id=args.service_id,
        api_key=args.api_key,
        tier=args.tier,
        game_id=args.game_id,
        game_key=args.game_key,
        smoke=smoke,
        duration_override=args.duration or None,
        flask_client=flask_client,
    )
    out_dir = ROOT / "docs" / "evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"p4_02_load_{args.tier}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"evidence": str(path), "ok": report.get("ok"), "status": report.get("status")}, ensure_ascii=False))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
