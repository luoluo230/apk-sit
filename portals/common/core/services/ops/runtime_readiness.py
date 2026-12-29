"""Read the exact configured topology and sample its services without editing it."""
from concurrent.futures import ThreadPoolExecutor

from services.ops.topology_service import _load_topology_contents, _load_topology_registry, _normalize_env_key


def topology_nodes(project, env, topology):
    if not project or not topology:
        return []
    matches = [row for row in _load_topology_registry() if row.get("topology_id") == topology]
    if len(matches) != 1:
        return []
    row = matches[0]
    if row.get("project_id") != project or _normalize_env_key(row.get("env_key")) != env:
        return []
    graph = _load_topology_contents().get(topology) or {}
    nodes = graph.get("nodes") or []
    if not isinstance(nodes, list) or any(
        not isinstance(node, dict) or (node.get("project_id") or project) != project
        or _normalize_env_key(node.get("env_key") or node.get("env") or env) != env for node in nodes
    ):
        return []
    return nodes


def _node_check(ops, node, agent):
    contract = ops._resolve_node_contract_for_topology_node(node)
    role = str(node.get("role") or contract.get("role") or "").lower()
    host = ops._resolve_runtime_probe_host(agent, None, node)
    port = ops._resolve_topology_probe_port(node, contract, None, None)
    protocol = str(contract.get("probe_strategy") or "tcp")
    if ops._is_embedded_topology_node(node, contract):
        cluster = ops._cluster_type_for_contract(contract, role)
        port = ops._cluster_relay_port_for_type(cluster, role)
        protocol = "tcp"
    if role in ("gateway", "edge"):
        from services.business_test_catalog import resolve_gateway_endpoint
        gateway = resolve_gateway_endpoint({"nodes": [node]})
        host, port = gateway["host"], gateway["port"]
    if not 0 < port <= 65535:
        return False
    if role in ("gateway", "edge") or protocol in ("ws", "websocket"):
        return ops._ws_handshake_probe(host, port, timeout_sec=1.2)[0]
    return bool(ops._probe_by_protocol(host, port, protocol, timeout=0.65).get("ok"))


def sample(project, env, topology, run):
    from services.ops import helpers as ops

    nodes = topology_nodes(project, env, topology)
    ids = {node["id"] for node in nodes if isinstance(node, dict) and node.get("id")}
    total = len(nodes)
    counts = {"live_count": 0, "live_total": total}
    if not total or total != len(ids):
        return counts
    items = run.get("items") or []
    succeeded = {item.get("node_id") for item in items if str(item.get("status")).upper() == "SUCCESS"}
    if succeeded != ids or len(items) != total:
        return counts
    bindings = ops._load_scope_agent_bindings(topology)
    registry = ops._load_agent_registry_v2() if bindings else {}

    def check(node):
        agent_id = bindings.get(node["id"])
        agent = registry.get(agent_id) if agent_id else {}
        if agent_id and (not agent or agent.get("project_id") not in (None, "", project) or agent.get("stale")):
            return False
        return _node_check(ops, node, agent)

    with ThreadPoolExecutor(max_workers=min(8, total)) as pool:
        counts["live_count"] = sum(pool.map(check, nodes))
    return counts
