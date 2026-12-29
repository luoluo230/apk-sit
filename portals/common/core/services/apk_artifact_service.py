# -*- coding: utf-8 -*-
"""APK 本地备份 + 本地/OSS 双份下载二维码 + 版本/下载中心元数据。"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import qrcode

from config import Config
from models.data import get_channel_by_id, parse_apk_metadata, save_project_versions, project_versions_db
from services.startup import get_canonical_base_url


def _safe_segment(value: str, default: str = "common") -> str:
    seg = re.sub(r"[^A-Za-z0-9_.-]+", "_", (value or "").strip()) or default
    return seg


def _qr_png_dataurl(text: str) -> str:
    import base64

    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=8, border=3)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _save_qr_png(text: str, out_path: Path) -> str:
    import base64

    dataurl = _qr_png_dataurl(text)
    raw = base64.b64decode(dataurl.split(",", 1)[1])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(raw)
    return str(out_path)


def _meta_path_for_apk(apk_full_path: str | Path) -> Path:
    return Path(str(apk_full_path) + ".meta.json")


def write_apk_meta(apk_full_path: str | Path, meta: dict[str, Any]) -> str:
    path = _meta_path_for_apk(apk_full_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def read_apk_meta(apk_full_path: str | Path) -> dict[str, Any]:
    path = _meta_path_for_apk(apk_full_path)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _channel_apk_subdir(channel_id: str) -> str:
    ch = get_channel_by_id(channel_id)
    return ((ch or {}).get("apk_subdir") or "").strip()


def default_version_apk_rel_path(project_id: str, version: dict[str, Any]) -> str:
    """新建/未填 apk_path 时，按渠道子目录 + stage + 约定文件名生成相对路径。"""
    if not isinstance(version, dict):
        return ""
    stage = (version.get("stage") or "dev").strip() or "dev"
    subdir = _channel_apk_subdir((version.get("channel") or "").strip())
    fname = _expected_archive_filename(version, project_id)
    if subdir:
        return f"{subdir}/{stage}/{fname}"
    return f"{stage}/{fname}"


def resolve_version_id(
    project_id: str,
    *,
    version_id: str = "",
    version_code: str = "",
    version_name: str = "",
    channel: str = "",
    stage: str = "",
) -> str:
    """按 version_id 或 project + version_code 等字段解析版本 id。"""
    vid = (version_id or "").strip()
    if vid:
        return vid
    pid = (project_id or "").strip()
    vc = str(version_code or "").strip()
    if not pid or not vc:
        return ""
    vn = str(version_name or "").strip()
    ch = str(channel or "").strip()
    st = str(stage or "").strip()
    versions = project_versions_db.get(pid) or []
    if not isinstance(versions, list):
        return ""
    for row in versions:
        if not isinstance(row, dict):
            continue
        if str(row.get("version_code") or "").strip() != vc:
            continue
        if vn and (row.get("version_name") or "").strip() != vn:
            continue
        if ch and (row.get("channel") or "").strip() != ch:
            continue
        if st and (row.get("stage") or "dev").strip() != st:
            continue
        return (row.get("id") or "").strip()
    return ""


def _apk_archive_extension(platform: str, package_format: str = "") -> str:
    plat = str(platform or "android").strip().lower()
    if plat == "ios":
        return ".ipa"
    fmt = str(package_format or "apk").strip().lower()
    if fmt in ("aab", "iaa", "google", "google-play"):
        return ".aab"
    return ".apk"


def _expected_archive_filename(version: dict[str, Any], project_id: str = "") -> str:
    vn = (version.get("version_name") or "1.0.0").strip()
    vc = str(version.get("version_code") or "").strip()
    pipeline = version.get("pipeline") if isinstance(version.get("pipeline"), dict) else {}
    apk_build = pipeline.get("apk_build") if isinstance(pipeline.get("apk_build"), dict) else {}
    app = (apk_build.get("app_name") or version.get("app_name") or project_id or "GameKu").strip()
    if not app:
        app = "GameKu"
    platform = str(version.get("platform") or "android").strip().lower()
    package_format = str(apk_build.get("package_format") or "apk").strip()
    ext = _apk_archive_extension(platform, package_format)
    return f"{_safe_segment(app, 'GameKu')}_{vn}_vc{vc}{ext}"


def resolve_version_apk_rel_path(project_id: str, version: dict[str, Any]) -> str:
    """解析版本对应的本地 APK 相对路径（优先 apk_path / apk_download / 约定文件名）。"""
    if not isinstance(version, dict):
        return ""
    stored = (version.get("apk_path") or "").strip().replace("\\", "/")
    if stored:
        full = stored if stored.startswith("/") else os.path.join(Config.APK_DIR, stored.replace("/", os.sep))
        if os.path.isfile(full):
            return stored if not stored.startswith("/") else os.path.relpath(full, Config.APK_DIR).replace("\\", "/")

    apk_dl = version.get("apk_download") if isinstance(version.get("apk_download"), dict) else {}
    pub = (apk_dl.get("pub_download_path") or apk_dl.get("local_rel_path") or "").strip().replace("\\", "/")
    if pub:
        full = os.path.join(Config.APK_DIR, pub.replace("/", os.sep))
        if os.path.isfile(full):
            return pub

    channel_id = (version.get("channel") or "").strip()
    stage = (version.get("stage") or "dev").strip() or "dev"
    subdir = _channel_apk_subdir(channel_id)
    fname = _expected_archive_filename(version, project_id)
    candidates = []
    if subdir:
        candidates.append(f"{subdir}/{stage}/{fname}")
    candidates.append(f"{stage}/{fname}")
    if stored and "/" not in stored:
        if subdir:
            candidates.append(f"{subdir}/{stage}/{stored}")
        candidates.append(f"{stage}/{stored}")
    for rel in candidates:
        full = os.path.join(Config.APK_DIR, rel.replace("/", os.sep))
        if os.path.isfile(full):
            return rel
    return ""


def version_apk_build_enabled(version: dict[str, Any]) -> bool:
    if not isinstance(version, dict):
        return False
    pipeline = version.get("pipeline") if isinstance(version.get("pipeline"), dict) else {}
    apk_build = pipeline.get("apk_build") if isinstance(pipeline.get("apk_build"), dict) else {}
    if apk_build.get("enabled"):
        return True
    apk_dl = version.get("apk_download") if isinstance(version.get("apk_download"), dict) else {}
    return bool(apk_dl.get("local_download_url") or apk_dl.get("pub_download_path"))


def _format_size(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "0 B"
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes} B"


def _canonical_site_base_url(site_base_url: str | None = None) -> str:
    return (site_base_url or Config.get_public_base_url() or get_canonical_base_url() or "").strip().rstrip("/")


def _is_internal_base_url(url: str) -> bool:
    from urllib.parse import urlparse

    host = (urlparse((url or "").strip()).hostname or "").lower()
    if not host:
        return True
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    if host.startswith("10.") or host.startswith("192.168.") or host.startswith("172.16.") or host.startswith("26.26."):
        return True
    return False


def _public_share_base_url() -> str:
    for candidate in (
        Config.get_public_base_url(),
        getattr(Config, "ADMIN_PUBLIC_URL", "") or "",
    ):
        base = (candidate or "").strip().rstrip("/")
        if base and not _is_internal_base_url(base):
            return base
    return ""


def _oss_custom_domain_url(oss_remote_key: str) -> str:
    key = (oss_remote_key or "").strip().lstrip("/")
    if not key:
        return ""
    unity = _unity_project_path()
    if not unity:
        return ""
    try:
        from services.oss_client_helper import _custom_domain, is_oss_apk_forbidden_url, load_oss_config

        custom = _custom_domain(load_oss_config(unity))
        if not custom:
            return ""
        url = f"{custom.rstrip('/')}/{key}"
        return url if not is_oss_apk_forbidden_url(url) else ""
    except Exception:
        return ""


def _unity_project_path() -> str:
    return (os.environ.get("UNITY_PROJECT_PATH") or os.environ.get("MACLIENT_ROOT") or "").strip()


def _oss_key_from_url(url: str) -> str:
    from urllib.parse import urlparse

    u = (url or "").strip()
    if not u:
        return ""
    if ".aliyuncs.com/" in u:
        return u.split(".aliyuncs.com/", 1)[1].split("?", 1)[0].lstrip("/")
    parsed = urlparse(u)
    path = (parsed.path or "").lstrip("/")
    if path.startswith("pub/oss-download/"):
        return path[len("pub/oss-download/"):].split("?", 1)[0].lstrip("/")
    return path


def resolve_oss_apk_download_url(oss_remote_key: str, site_base_url: str | None = None) -> str:
    key = (oss_remote_key or "").strip().lstrip("/")
    if not key:
        return ""
    custom_url = _oss_custom_domain_url(key)
    if custom_url:
        return custom_url
    base = _canonical_site_base_url(site_base_url)
    unity = _unity_project_path()
    if unity:
        try:
            from services.oss_client_helper import apk_download_url, load_oss_config

            return apk_download_url(load_oss_config(unity), key, site_base_url=base)
        except Exception:
            pass
    if not base:
        return ""
    return f"{base}/pub/oss-download/{key}?source=qr"


def normalize_apk_download_urls(
    rel_path: str,
    merged: dict[str, Any],
    local_base_url: str | None = None,
) -> dict[str, Any]:
    """生成外网分享与内网测试下载地址（二维码随链接同步生成）。"""
    rel = (rel_path or "").strip().replace("\\", "/").lstrip("/")
    public_base = _public_share_base_url()

    oss_remote_key = (merged.get("oss_remote_key") or "").strip().lstrip("/")
    oss_url = (merged.get("oss_download_url") or "").strip()
    if not oss_remote_key and oss_url:
        oss_remote_key = _oss_key_from_url(oss_url)

    from services.oss_client_helper import is_oss_apk_forbidden_url

    custom_oss_url = _oss_custom_domain_url(oss_remote_key)
    public_url = ""
    public_hint = ""
    public_reachable = False

    if custom_oss_url:
        public_url = custom_oss_url
        public_reachable = True
        public_hint = "OSS 自定义域名直链，外网可直接扫码安装"
    elif public_base:
        if oss_remote_key:
            public_url = f"{public_base}/pub/oss-download/{oss_remote_key}?source=qr"
        elif rel:
            public_url = f"{public_base}/pub/download/{rel}?source=qr"
        if public_url:
            public_reachable = True
            public_hint = "通过 apk-site 公网地址下载，外网可访问"
    elif oss_remote_key and is_oss_apk_forbidden_url(oss_url):
        public_hint = "阿里云禁止默认 OSS 域名直链 APK；请配置 OSS_CUSTOM_DOMAIN（桶 CNAME）或 ADMIN_PUBLIC_URL"
    else:
        public_hint = "外网暂不可达：请在 .env 配置 ADMIN_PUBLIC_URL，或为 OSS 桶绑定 CNAME 并设置 OSS_CUSTOM_DOMAIN"

    local_base = _canonical_site_base_url(local_base_url)
    local_url = f"{local_base}/pub/download/{rel}?source=qr" if rel and local_base else ""
    oss_proxy_url = ""
    if oss_remote_key and not custom_oss_url:
        oss_proxy_url = resolve_oss_apk_download_url(oss_remote_key, site_base_url=local_base or public_base)

    public_qr = _qr_png_dataurl(public_url) if public_url else ""
    local_qr = _qr_png_dataurl(local_url) if local_url and local_url != public_url else ""
    oss_qr = _qr_png_dataurl(oss_proxy_url) if oss_proxy_url and oss_proxy_url != public_url else ""

    return {
        "public_download_url": public_url,
        "public_qr_dataurl": public_qr,
        "public_download_reachable": public_reachable,
        "public_download_hint": public_hint,
        "local_download_url": local_url,
        "local_qr_dataurl": local_qr,
        "oss_download_url": public_url or oss_proxy_url,
        "oss_qr_dataurl": public_qr or oss_qr,
        "oss_remote_key": oss_remote_key,
    }


def build_download_info(
    project_id: str,
    version: dict[str, Any],
    local_base_url: str | None = None,
) -> dict[str, Any] | None:
    """构建版本 APK 下载详情（供弹窗/下载中心复用）。"""
    if not isinstance(version, dict):
        return None
    rel_path = resolve_version_apk_rel_path(project_id, version)
    if not rel_path:
        return None
    full_path = os.path.join(Config.APK_DIR, rel_path.replace("/", os.sep))
    if not os.path.isfile(full_path):
        return None

    sidecar = read_apk_meta(full_path)
    apk_dl = version.get("apk_download") if isinstance(version.get("apk_download"), dict) else {}
    merged = {**sidecar, **apk_dl}

    try:
        stat = os.stat(full_path)
        size_bytes = int(stat.st_size)
        mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        size_bytes = int(merged.get("size_bytes") or 0)
        mtime = str(merged.get("build_time") or merged.get("archived_at") or "")

    parsed = parse_apk_metadata(full_path) or {}
    package_name = (
        merged.get("package_name")
        or parsed.get("package")
        or version.get("package_name")
        or ""
    )
    app_name = merged.get("app_name") or parsed.get("app_name") or ""
    urls = normalize_apk_download_urls(rel_path, merged, local_base_url=local_base_url)
    local_url = urls.get("local_download_url") or ""
    oss_url = urls.get("oss_download_url") or ""
    local_qr = urls.get("local_qr_dataurl") or ""
    oss_qr = urls.get("oss_qr_dataurl") or ""
    oss_remote_key = urls.get("oss_remote_key") or ""

    channel_id = (version.get("channel") or "").strip()
    stage = (version.get("stage") or "dev").strip() or "dev"
    ch = get_channel_by_id(channel_id) or {}
    channel_label = (ch.get("name") or channel_id or "-").strip()
    channel_subdir = (ch.get("apk_subdir") or "").strip()
    stage_labels = {"dev": "开发", "test": "测试", "production": "线上"}
    return {
        "available": True,
        "project_id": project_id,
        "version_id": (version.get("id") or "").strip(),
        "version_name": (version.get("version_name") or "").strip(),
        "version_code": str(version.get("version_code") or "").strip(),
        "channel": channel_id,
        "channel_label": channel_label,
        "channel_subdir": channel_subdir,
        "stage": stage,
        "stage_label": stage_labels.get(stage, stage),
        "platform": (version.get("platform") or "android").strip(),
        "build_time": str(merged.get("build_time") or merged.get("archived_at") or mtime),
        "build_number": merged.get("build_number"),
        "package_name": package_name,
        "app_name": app_name,
        "file_name": os.path.basename(rel_path),
        "pub_download_path": rel_path,
        "size_bytes": size_bytes,
        "size_label": _format_size(size_bytes),
        "local_download_url": local_url,
        "local_qr_dataurl": local_qr,
        "oss_download_url": oss_url,
        "oss_qr_dataurl": oss_qr,
        "oss_remote_key": oss_remote_key,
        "public_download_url": urls.get("public_download_url") or "",
        "public_qr_dataurl": urls.get("public_qr_dataurl") or "",
        "public_download_reachable": bool(urls.get("public_download_reachable")),
        "public_download_hint": urls.get("public_download_hint") or "",
    }


def persist_archive_to_version(
    project_id: str,
    version_id: str,
    archive_result: dict[str, Any],
    *,
    build_time: str = "",
    build_number: int | None = None,
    package_name: str = "",
    app_name: str = "",
) -> bool:
    """将归档结果写入版本记录与 sidecar 元数据。"""
    pid = (project_id or "").strip()
    vid = (version_id or "").strip()
    if not pid or not vid or not isinstance(archive_result, dict):
        return False
    versions = project_versions_db.get(pid) or []
    if not isinstance(versions, list):
        return False
    idx = next((i for i, row in enumerate(versions) if (row.get("id") or "") == vid), None)
    if idx is None:
        return False
    row = versions[idx]
    rel_path = (archive_result.get("pub_download_path") or "").strip().replace("\\", "/")
    full_path = archive_result.get("local_apk_path") or os.path.join(Config.APK_DIR, rel_path.replace("/", os.sep))
    try:
        size_bytes = os.path.getsize(full_path)
    except OSError:
        size_bytes = 0
    archived_at = build_time.strip() or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    meta = {
        "project_id": pid,
        "version_id": vid,
        "version_name": row.get("version_name"),
        "version_code": row.get("version_code"),
        "channel": row.get("channel"),
        "stage": row.get("stage"),
        "build_time": archived_at,
        "build_number": build_number,
        "archived_at": archived_at,
        "package_name": package_name or row.get("package_name") or "",
        "app_name": app_name,
        "size_bytes": size_bytes,
        "pub_download_path": rel_path,
        "local_download_url": archive_result.get("local_download_url") or "",
        "local_qr_dataurl": archive_result.get("local_qr_dataurl") or "",
        "oss_download_url": archive_result.get("oss_download_url") or "",
        "oss_qr_dataurl": archive_result.get("oss_qr_dataurl") or "",
        "oss_remote_key": archive_result.get("oss_remote_key") or "",
    }
    if full_path:
        write_apk_meta(full_path, meta)

    row["apk_path"] = rel_path
    row["apk_download"] = {
        "pub_download_path": rel_path,
        "local_download_url": archive_result.get("local_download_url") or "",
        "local_qr_dataurl": archive_result.get("local_qr_dataurl") or "",
        "oss_download_url": archive_result.get("oss_download_url") or "",
        "oss_qr_dataurl": archive_result.get("oss_qr_dataurl") or "",
        "oss_remote_key": archive_result.get("oss_remote_key") or "",
        "build_time": archived_at,
        "build_number": build_number,
        "package_name": meta["package_name"],
        "size_bytes": size_bytes,
        "updated_at": datetime.now().isoformat(),
    }
    row["updated_at"] = datetime.now().isoformat()
    versions[idx] = row
    project_versions_db[pid] = versions
    save_project_versions()
    return True


def archive_apk(
    *,
    apk_file: str,
    app_name: str,
    release_version: str,
    version_code: str,
    release_channel: str,
    release_environment: str,
    stage: str = "dev",
    oss_remote_key: str = "",
    unity_project_path: str = "",
    project_id: str = "",
    version_id: str = "",
    build_time: str = "",
    build_number: int | None = None,
    package_name: str = "",
    infer_remote: bool = True,
) -> dict[str, Any]:
    src = Path(apk_file).expanduser()
    if not src.is_file():
        raise FileNotFoundError(f"APK 不存在: {src}")

    channel_dir = _safe_segment(release_channel)
    stage_dir = _safe_segment(stage or release_environment.lower(), "dev")
    fname = f"{_safe_segment(app_name, 'GameKu')}_{release_version}_vc{version_code}.apk"
    rel_path = f"{channel_dir}/{stage_dir}/{fname}"
    dest = Path(Config.APK_DIR) / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)

    base_url = _public_share_base_url() or _canonical_site_base_url()
    local_download_url = f"{base_url.rstrip('/')}/pub/download/{rel_path}?source=qr"

    if infer_remote and not oss_remote_key:
        oss_remote_key = (
            f"MyGame1/{release_environment}/{release_channel}/android/"
            f"Version_{release_version}/{version_code}/apk/"
            f"{app_name}_{release_version}_{src.name}"
        )
    oss_remote_key = oss_remote_key.lstrip("/")

    oss_download_url = ""
    if unity_project_path and oss_remote_key:
        try:
            from services.oss_client_helper import apk_download_url, load_oss_config

            cfg = load_oss_config(unity_project_path)
            oss_download_url = apk_download_url(cfg, oss_remote_key, site_base_url=base_url)
        except Exception:
            oss_download_url = f"{base_url.rstrip('/')}/pub/oss-download/{oss_remote_key}?source=qr"
    elif oss_remote_key:
        oss_download_url = f"{base_url.rstrip('/')}/pub/oss-download/{oss_remote_key}?source=qr"

    qr_dir = dest.parent / "qr"
    local_qr_file = qr_dir / f"{fname}.local.png"
    oss_qr_file = qr_dir / f"{fname}.oss.png"
    _save_qr_png(local_download_url, local_qr_file)
    if oss_download_url:
        _save_qr_png(oss_download_url, oss_qr_file)

    result = {
        "ok": True,
        "local_apk_path": str(dest),
        "local_download_url": local_download_url,
        "local_qr_file": str(local_qr_file),
        "local_qr_dataurl": _qr_png_dataurl(local_download_url),
        "oss_remote_key": oss_remote_key,
        "oss_download_url": oss_download_url,
        "oss_qr_file": str(oss_qr_file) if oss_download_url else "",
        "oss_qr_dataurl": _qr_png_dataurl(oss_download_url) if oss_download_url else "",
        "pub_download_path": rel_path,
    }

    sidecar = {
        "project_id": project_id,
        "version_id": version_id,
        "version_name": release_version,
        "version_code": version_code,
        "channel_subdir": channel_dir,
        "stage": stage_dir,
        "build_time": build_time or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "build_number": build_number,
        "app_name": app_name,
        "package_name": package_name,
        "pub_download_path": rel_path,
        "local_download_url": local_download_url,
        "local_qr_dataurl": result["local_qr_dataurl"],
        "oss_download_url": oss_download_url,
        "oss_qr_dataurl": result["oss_qr_dataurl"],
        "oss_remote_key": oss_remote_key,
    }
    try:
        sidecar["size_bytes"] = dest.stat().st_size
    except OSError:
        pass
    write_apk_meta(dest, sidecar)

    if project_id and version_id:
        persist_archive_to_version(
            project_id,
            version_id,
            result,
            build_time=build_time,
            build_number=build_number,
            package_name=package_name,
            app_name=app_name,
        )

    return result


def finalize_apk_from_jenkins_build(instance_id: str, build_number: int, *, job_name="Android",
                                    expected_project="", expected_version="") -> dict[str, Any]:
    """Jenkins 构建 SUCCESS 后：从日志/产物定位 APK，写入本地落盘与版本下载信息。"""
    from models.data import BUILD_VERSION_RECORDS_FILE, load_json, project_versions_db
    from services import jenkins as jenkins_svc
    from services import jenkins_manager as jm
    from services.commercial_release_plan import normalize_release_channel, normalize_release_environment

    iid = (instance_id or "").strip()
    bn = int(build_number or 0)
    if not iid or bn <= 0:
        return {"ok": False, "error": "缺少 instance_id 或 build_number"}

    from config import Config

    if not job_name or job_name in {".", ".."} or any(c in job_name for c in "/\\:"):
        return {"ok": False, "error": "无效的构建任务"}
    records = load_json(BUILD_VERSION_RECORDS_FILE, [])
    rec = None
    if isinstance(records, list):
        for row in reversed(records):
            if not isinstance(row, dict):
                continue
            if (row.get("jenkins_job") or Config.JENKINS_JOB_NAME or "Android") != job_name:
                continue
            if (row.get("instance_id") or "").strip() == iid and int(row.get("build_number") or 0) == bn:
                rec = row
                break
    if not rec:
        return {"ok": False, "error": "未找到构建与版本的关联记录（build_version_records）"}

    project_id = (rec.get("project_id") or "").strip()
    version_id = (rec.get("version_id") or "").strip()
    if ((expected_project and expected_project != project_id) or
            (expected_version and expected_version != version_id)):
        return {"ok": False, "error": "构建记录与本次项目或版本不匹配"}
    versions = project_versions_db.get(project_id) or []
    version = next((v for v in versions if isinstance(v, dict) and (v.get("id") or "") == version_id), None)
    if not version:
        return {"ok": False, "error": f"版本不存在: {version_id}"}

    inst = jm.get_instance_by_id(iid) or {}
    jenkins_home = jm.resolve_jenkins_home(inst) or ""
    base_url = jm.get_jenkins_url_for_instance(instance_id=iid)
    if not jenkins_home or not base_url:
        return {"ok": False, "error": "构建实例不可用"}
    log_text = ""
    if jenkins_home:
        log_file = os.path.join(jenkins_home, "jobs", job_name, "builds", str(bn), "log")
        if os.path.isfile(log_file):
            try:
                log_text = Path(log_file).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                log_text = ""
    if not log_text.strip():
        builds_dir = os.path.join(jenkins_home, "jobs", job_name, "builds") if jenkins_home else None
        log_text = jenkins_svc.get_build_log_content(bn, instance_id=iid, builds_dir=builds_dir, base_url=base_url, job_name=job_name) or ""
    apk_file = ""
    m_apk = re.findall(r"APK 文件:\s*(\S+\.apk)", log_text)
    if m_apk:
        apk_file = m_apk[-1].strip()
    if not expected_version and (not apk_file or not os.path.isfile(apk_file)):
        jp = (version.get("jenkins_params") or {}) if isinstance(version.get("jenkins_params"), dict) else {}
        unity_root = (jp.get("UNITY_PROJECT_PATH") or os.environ.get("UNITY_PROJECT_PATH") or "").strip()
        if not unity_root and project_id:
            try:
                from services.admin.project_build_config_service import get_project_build_config

                unity_root = (get_project_build_config(project_id).get("unity_project_path") or "").strip()
            except Exception:
                unity_root = unity_root or ""
        if unity_root:
            cand = os.path.join(unity_root, "BuildOutput", "GomeKu_1.0.0.apk")
            if os.path.isfile(cand):
                apk_file = cand
    if not apk_file or not os.path.isfile(apk_file):
        return {"ok": False, "error": "未在构建日志或 BuildOutput 中找到 APK 文件"}

    oss_matches = re.findall(r"remote=([^\s]+/apk/[^\s]+\.apk)", log_text)
    oss_remote = oss_matches[-1].strip() if oss_matches else ""

    jp = version.get("jenkins_params") if isinstance(version.get("jenkins_params"), dict) else {}
    version_code = str(version.get("version_code") or jp.get("VERSION_CODE") or "").strip()
    version_name = str(version.get("version_name") or jp.get("VERSION_NAME") or "1.0.0").strip()
    pipeline = version.get("pipeline") or {}
    apk_options = pipeline.get("apk_build") or {}
    app_name = str(jp.get("APP_NAME") or apk_options.get("app_name") or project_id).strip()
    if not _safe_segment(app_name).strip("._-"):
        app_name = project_id
    stage = str(version.get("stage") or "dev").strip() or "dev"
    channel_id = str(version.get("channel") or "").strip()
    release_channel = normalize_release_channel(channel_id or jp.get("CHANNEL") or "wechat")
    release_env = normalize_release_environment(
        jp.get("RELEASE_ENVIRONMENT") or "",
        stage,
    )

    if not expected_version and not oss_remote and version_code:
        oss_remote = (
            f"MyGame1/{release_env}/{release_channel}/android/apk/"
            f"{app_name}_{version_name}_vc{version_code}.apk"
        )

    result = archive_apk(
        apk_file=apk_file,
        app_name=app_name,
        release_version=version_name,
        version_code=version_code or "0",
        release_channel=release_channel,
        release_environment=release_env,
        stage=stage,
        oss_remote_key=oss_remote,
        unity_project_path=(jp.get("UNITY_PROJECT_PATH") or "").strip(),
        project_id=project_id,
        version_id=version_id,
        build_number=bn,
        infer_remote=not expected_version,
    )
    return {"ok": True, "build_number": bn, "version_id": version_id, **result}
