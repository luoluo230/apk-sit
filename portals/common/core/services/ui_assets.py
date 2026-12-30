"""Shared workstation assets and their page adapters."""
from base64 import b64encode
from functools import lru_cache
from pathlib import Path
import re

PLATFORM_ASSET_VERSION = "20261230-p7.20"

ICON_COLORS = {"nav": b"#374c6d", "active": b"#2059d3", "text": b"#17243d", "search": b"#637592", "field": b"#324767",
               "success": b"#087157", "warning": b"#915300", "white": b"#ffffff"}
PLATFORM_ICONS = {"global_menu", "global_help", "global_bell", "global_search", "global_chevron_down", "action_next",
                  "action_add", "action_export", "action_favorite", "global_user", "kpi_change"}


@lru_cache(maxsize=80)
def platform_icon_src(icon, tone=""):
    """Inline only the packaged platform glyphs, without changing the image element."""
    if icon not in PLATFORM_ICONS and not re.fullmatch(r"nav_[a-z0-9_]+", icon):
        return ""
    path = Path(__file__).resolve().parents[1] / "static" / "project_ui" / "svg" / (icon + ".svg")
    try:
        with path.open("rb") as stream:
            data = stream.read(2049)
    except OSError:
        return ""
    if not data or len(data) > 2048:
        return ""
    if tone in ICON_COLORS:
        data = re.sub(rb'stroke="#[a-fA-F0-9]+"', b'stroke="' + ICON_COLORS[tone] + b'"', data)
    return "data:image/svg+xml;base64," + b64encode(data).decode("ascii")
