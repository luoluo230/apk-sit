#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compare HotUpdateConfig.asset fields with Portal project manifest (P2-02 Step 3)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import load_dotenv

load_dotenv()

TRACKED_FIELDS = (
    "Profile",
    "Channel",
    "ProjectId",
    "CurrentClientVersion",
    "RuntimeBootstrapUrl",
    "VersionResolveUrl",
    "ResourceServerUrl",
    "RuntimeChannel",
    "ExpectedUploadEnvironment",
    "PreferWebVersionResolve",
    "AllowOssMetadataFallback",
    "PreferUnifiedBootstrap",
)


def _read_yaml_scalars(path: str) -> Dict[str, str]:
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    with open(path, encoding='utf-8-sig') as stream:
        text = stream.read()
    out: Dict[str, str] = {}
    for field in TRACKED_FIELDS:
        matches = re.findall(rf"(?m)^(?:  )?{re.escape(field)}:[ \t]*([^\r\n]*)", text)
        if len(matches) > 1:
            raise ValueError(f"Duplicate Unity field: {field}")
        if matches:
            out[field] = matches[0].strip()
    return out


def _normalize_manifest(raw: Dict[str, Any]) -> Dict[str, str]:
    portal = str(raw.get("portal_base_url") or raw.get("runtime_bootstrap_url") or "").strip().rstrip("/")
    profile = str(raw.get("profile") or raw.get("release_environment") or "Development").strip().lower()
    env = {"dev": "Development", "development": "Development", "test": "Testing", "testing": "Testing",
           "stage": "Staging", "staging": "Staging", "prod": "Production", "production": "Production"}[profile]
    channel = str(raw.get("channel") or raw.get("release_channel") or "common").strip()
    channel = {"1001": "wechat", "1002": "douyin"}.get(channel, channel)
    return {
        "Profile": env,
        "Channel": channel,
        "ProjectId": str(raw.get("project_id") or ""),
        "CurrentClientVersion": str(raw.get("version_name") or raw.get("current_client_version") or ""),
        "RuntimeBootstrapUrl": portal,
        "VersionResolveUrl": portal,
        "ResourceServerUrl": str(raw.get("resource_server_url") or "").strip().rstrip("/"),
        "RuntimeChannel": str(raw.get("runtime_channel") or channel),
        "ExpectedUploadEnvironment": str(raw.get("expected_upload_environment") or env),
        "PreferWebVersionResolve": "0",
        "AllowOssMetadataFallback": "0",
        "PreferUnifiedBootstrap": "1",
    }


def _checksum(fields: Dict[str, str]) -> str:
    ordered = {k: fields.get(k, "") for k in TRACKED_FIELDS}
    blob = json.dumps(ordered, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def compare(asset_path: str, expected: Dict[str, Any]) -> Tuple[bool, List[str], str, str]:
    actual_raw = _read_yaml_scalars(asset_path)
    expected_raw = _normalize_manifest(expected)
    mismatches: List[str] = []
    for key in TRACKED_FIELDS:
        act = str(actual_raw.get(key) or "").strip()
        exp = str(expected_raw.get(key) or "").strip()
        if key not in actual_raw or act != exp:
            mismatches.append(f"{key}: asset={act!r} expected={exp!r}")
    return len(mismatches) == 0, mismatches, _checksum(actual_raw), _checksum(expected_raw)


def load_portal_manifest(project_id: str) -> Dict[str, Any]:
    from repositories.admin.projects_repo import get_project

    project = get_project(project_id)
    if not project:
        raise ValueError("Unknown Portal project. Re-select the project.")
    base = os.environ.get("PORTAL_BASE_URL", "http://127.0.0.1:5003").strip().rstrip("/")
    return {
        "project_id": project_id,
        "portal_base_url": base,
        "profile": project.get("default_env") or "Development",
        "channel": project.get("default_channel") or "wechat",
        "version_name": project.get("default_version") or "",
        "resource_server_url": project.get("resource_server_url") or "",
        "runtime_channel": project.get("runtime_channel") or "",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify HotUpdateConfig.asset matches Portal manifest checksum")
    parser.add_argument("--asset", default=os.environ.get("HOTUPDATE_CONFIG_ASSET", ""))
    parser.add_argument("--manifest", default="", help="JSON file with expected fields")
    parser.add_argument("--project-id", default=os.environ.get("PROJECT_ID", "GomeKu"))
    parser.add_argument(
        "--maclient-root",
        default=os.environ.get("MACLIENT_ROOT", "E:/maclient/Client"),
        help="Unity project root (…/Client) or framework repo root containing Client/",
    )
    parser.add_argument(
        "--contract-v2",
        action="store_true",
        help="Only verify bootstrap contract v2 flags (C-P1-2); skip Portal manifest field parity",
    )
    args = parser.parse_args()

    unity_root = str(args.maclient_root or "").strip().rstrip("/\\")
    if unity_root:
        client = os.path.join(unity_root, "Client")
        if os.path.isfile(os.path.join(client, "Assets", "Content", "Resources", "HotUpdateConfig.asset")):
            unity_root = client
    asset = args.asset.strip() or os.path.join(
        unity_root,
        "Assets",
        "Content",
        "Resources",
        "HotUpdateConfig.asset",
    )
    if args.contract_v2:
        actual_raw = _read_yaml_scalars(asset)
        contract = {
            "PreferWebVersionResolve": "0",
            "AllowOssMetadataFallback": "0",
            "PreferUnifiedBootstrap": "1",
        }
        mismatches = [
            f"{k}: asset={actual_raw.get(k)!r} expected={v!r}"
            for k, v in contract.items()
            if str(actual_raw.get(k) or "").strip() != v
        ]
        ok = not mismatches
        print(
            json.dumps(
                {"ok": ok, "mode": "contract-v2", "asset": asset, "fields": actual_raw},
                ensure_ascii=False,
                indent=2,
            )
        )
        if mismatches:
            for line in mismatches:
                print("MISMATCH:", line)
            return 1
        print("PASS: HotUpdateConfig.asset matches bootstrap contract v2")
        return 0

    if args.manifest.strip():
        expected = json.load(open(args.manifest.strip(), encoding="utf-8"))
    else:
        expected = load_portal_manifest(args.project_id)

    ok, mismatches, asset_sum, expected_sum = compare(asset, expected)
    print(json.dumps({"ok": ok, "asset": asset, "asset_checksum": asset_sum, "expected_checksum": expected_sum}, ensure_ascii=False, indent=2))
    if mismatches:
        for line in mismatches:
            print("MISMATCH:", line)
        return 1
    if asset_sum != expected_sum:
        print("FAIL: checksum mismatch")
        return 1
    print("PASS: HotUpdateConfig.asset aligned with Portal manifest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
