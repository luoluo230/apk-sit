"""Client runtime response shared by public delivery and verification."""

from urllib.parse import urljoin


def bootstrap_response(
    project_id: str,
    channel_name: str,
    bundle: dict,
    rollout_meta: dict,
    *,
    env_key: str = "",
    channel_id: str = "",
    channel_key: str = "",
    platform: str = "",
):
    client = bundle.get("client") if isinstance(bundle.get("client"), dict) else {}
    server = bundle.get("server") if isinstance(bundle.get("server"), dict) else {}
    bootstrap = dict(client)
    catalog = str(bootstrap.get("catalog_url") or "").strip()
    if catalog:
        bootstrap["release_index_url"] = urljoin(catalog, "release.json")
    if not str(bootstrap.get("max_client_version") or "").strip():
        bootstrap["max_client_version"] = str(
            bootstrap.get("min_client_version") or bootstrap.get("version_name") or ""
        ).strip()
    bootstrap["rollout_percentage"] = int(rollout_meta.get("rollout_percentage") or 100)
    bootstrap["rollout_bucket"] = int(rollout_meta.get("rollout_bucket") or 0)
    payload = {
        "ok": True,
        "project_id": project_id,
        "channel": channel_name,
        "channel_id": str(channel_id or "").strip(),
        "channel_key": str(channel_key or channel_name or "").strip(),
        "env_key": str(env_key or "").strip(),
        "platform": str(platform or bootstrap.get("platform") or "").strip().lower(),
        "scope_id": bundle.get("scope_id"),
        "active_bundle_id": bundle.get("bundle_id"),
        "release_order_id": bundle.get("release_order_id"),
        "profile_source": "published_bundle",
        "topology_id": server.get("topology_id"),
        "runtime_run_id": server.get("runtime_run_id"),
        "network_profile": server.get("network_profile_snapshot") or {},
        "server_snapshot": server,
        "bootstrap": bootstrap,
        "rollout_percentage": bootstrap["rollout_percentage"],
        "rollout_bucket": bootstrap["rollout_bucket"],
    }
    if rollout_meta.get("gray_miss"):
        payload["gray_rollout_miss"] = True
        payload["superseded_bundle_id"] = str(rollout_meta.get("superseded_bundle_id") or "")
        if rollout_meta.get("target_bundle_id"):
            payload["gray_target_bundle_id"] = str(rollout_meta.get("target_bundle_id") or "")
    return payload
