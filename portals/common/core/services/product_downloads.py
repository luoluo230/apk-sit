"""P7-03: player download choices come exclusively from the product's store links."""

import hashlib
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from config import Config
from data.channels import get_channel_by_id
from services.apk_artifact_service import read_apk_meta
from services.company_profile import COMPANY_PROFILE_FILE, get_company_profile
from services.portal_content import get_player_portal_content
from services.release.env_registry import stage_to_env_key
from utils import load_json


def product_brand() -> str:
    # The legacy profile merger replaces configured strings with defaults.
    profile = load_json(COMPANY_PROFILE_FILE, {})
    name = profile.get("company_name") if isinstance(profile, dict) else ""
    return (str(name or "").strip() or get_player_portal_content().get("site_name")
            or get_company_profile().get("company_name") or "APK Portal")


def _store_rows(links):
    yield "官方渠道", links.get("android_direct"), "Android"
    yield "App Store", links.get("ios_store"), "iOS"
    for item in links.get("android_channels") or []:
        if isinstance(item, dict):
            yield item.get("name") or "Android 渠道", item.get("url"), "Android"


def _public_package(path):
    root = Path(Config.APK_DIR).resolve()
    name = unquote(path.removeprefix("/pub/download/"))
    if ".." in name or "\\" in name or name.startswith("/") or ":" in name:
        return None
    try:
        file = (root / name).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            return None
        size = file.stat().st_size
    except (ValueError, OSError):
        return None
    if not size or file.suffix.lower() not in {".apk", ".ipa"}:
        return None
    meta = read_apk_meta(file)
    match = re.search(r"(?<!\d)\d+\.\d+\.\d+(?!\d)", file.stem)
    version = meta.get("version_name") or (match.group() if match else "")
    channel = meta.get("channel_name") or meta.get("channel") or ""
    if channel:
        channel = (get_channel_by_id(channel) or {}).get("name") or channel
    stage = meta.get("stage") or meta.get("env_key")
    try:
        date = datetime.fromisoformat(str(meta.get("released_at") or meta.get("build_time"))[:10])
        updated = f"{date.month} 月 {date.day} 日"
    except ValueError:
        updated = ""
    return {
        "channel": channel, "version": version, "updated": updated,
        "size": f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{size / 1024:.1f} KB",
        "requirements": meta.get("system_requirements"),
        "notes": meta.get("release_notes"),
        "badge": "正式版" if stage_to_env_key(stage) == "production" else "",
    }


def product_downloads(product: dict, local_origin: str, download_base: str) -> list[dict]:
    links = product.get("store_links")
    if not isinstance(links, dict):
        return []
    rows = []
    for label, raw, platform in _store_rows(links):
        url = str(raw or "").strip()
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if not url or "\\" in url or any(ord(c) < 32 for c in url):
            continue
        if not (parsed.scheme in ("https", "http") and parsed.hostname
                or url.startswith("/") and not url.startswith("//")):
            continue
        path = parsed.path
        local = not parsed.netloc or f"{parsed.scheme}://{parsed.netloc}" == local_origin
        info = {}
        if local and path.startswith("/pub/download/"):
            info = _public_package(path)
            if info is None and not download_base:
                continue
            info = info or {}
        if not parsed.netloc and path.startswith(("/pub/", "/download/")):
            url = download_base + url
        if path.lower().endswith((".apk", ".ipa")):
            platform = "iOS" if path.lower().endswith(".ipa") else "Android"
        store = platform == "iOS" and not path.lower().endswith(".ipa")
        identity = f"{platform}:{label}:{url}".encode()
        rows.append({
            **info, "url": url, "platform": platform, "store": store,
            "channel": info.get("channel") if label == "官方渠道" and info.get("channel") else label,
            "key": hashlib.sha256(identity).hexdigest()[:20],
        })
    return rows
