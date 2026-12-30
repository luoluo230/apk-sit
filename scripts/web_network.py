"""Private listener selection and TLS checks shared by the installer and workers."""
from http.client import HTTPConnection, HTTPException
import ipaddress
import json
import re
import socket
import ssl

HOST = "127.0.0.1"
APPS = {"admin": ("intranet", "/login"), "player": ("extranet", "/"), "forum": ("forum", "/forum")}
PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
VPN = ipaddress.ip_network("100.64.0.0/10")


def allowed(address, access):
    try:
        ip = ipaddress.IPv4Address(address)
    except ipaddress.AddressValueError:
        return False
    return any(ip in net for net in PRIVATE) or (access == "remote" and ip in VPN)


def lan_ip():
    # UDP connect selects a route without sending application data.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1", 9))
            ip = sock.getsockname()[0]
            if allowed(ip, "lan"):
                return ip
        except OSError:
            pass
    try:
        ips = {addr[4][0] for addr in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
               if allowed(addr[4][0], "lan")}
    except OSError:
        ips = set()
    if len(ips) == 1:
        return ips.pop()
    raise ValueError("未识别唯一的局域网地址，请用 --ip 指定本机内网 IPv4")


def configure(args, previous):
    access = args.access or previous.get("access", "local")
    ip = args.ip or (previous.get("ip") if access == previous.get("access") else None)
    if access == "local" and ip:
        raise ValueError("本机模式不接受其他网卡地址")
    if access == "remote" and not ip:
        raise ValueError("远程模式需要 --ip 指定本机 VPN 内网地址")
    host = HOST if access == "local" else ip or lan_ip()
    if access != "local" and not allowed(host, access):
        raise ValueError("仅允许本机私网 IPv4，远程模式也允许 100.64.0.0/10")
    with socket.socket() as sock:
        try:
            sock.bind((host, 0))
        except OSError as exc:
            raise ValueError(f"本机没有可用的 {host} 地址，请检查网卡或 VPN") from exc
    domain = args.domain if args.domain is not None else previous.get("domain", "")
    domain = domain.rstrip(".").lower()
    if domain and (len(domain) > 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
            for part in domain.split("."))):
        raise ValueError("域名仅填写主机名，不包含协议、端口或路径")
    cert = str(args.cert.expanduser().resolve()) if args.cert else previous.get("cert")
    key = str(args.key.expanduser().resolve()) if args.key else previous.get("key")
    if bool(args.cert) != bool(args.key) or (args.http and args.cert):
        raise ValueError("--cert 与 --key 必须一起提供，且不能与 --http 一起使用")
    if args.http:
        cert = key = None
    config = dict(access=access, ip=ip, host=host, domain=domain, cert=cert, key=key)
    if cert:
        validate_certificate(config)
    return config


def tls_client(config):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile=config["cert"])
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return ctx


def validate_certificate(config):
    # Complete a local TLS handshake before stopping a working deployment.
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(config["cert"], config["key"], password="")
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    client = tls_client(config).wrap_bio(incoming, outgoing, server_hostname=config["domain"] or config["host"])
    source, result = ssl.MemoryBIO(), ssl.MemoryBIO()
    peer = server.wrap_bio(source, result, server_side=True)
    for _ in range(10):
        try:
            client.do_handshake()
            return
        except ssl.SSLWantReadError:
            source.write(outgoing.read())
        try:
            peer.do_handshake()
        except ssl.SSLWantReadError:
            pass
        incoming.write(result.read())
    raise ValueError("HTTPS 证书握手失败")


def origin(config, port):
    name = config.get("domain") or config.get("host", HOST)
    return f"{'https' if config.get('cert') else 'http'}://{name}:{port}"


def http_get(port, path, config):
    address = config.get("host", HOST)
    name = config.get("domain") or address
    conn = HTTPConnection(address, port, timeout=3)
    try:
        conn.connect()
        if config.get("cert"):
            conn.sock = tls_client(config).wrap_socket(conn.sock, server_hostname=name)
        conn.request("GET", path, headers={"Host": f"{name}:{port}"})
        resp = conn.getresponse()
        return resp.status, resp.read(65536)
    finally:
        conn.close()


def healthy(mode, port, config=None):
    try:
        status, data = http_get(port, "/health", config or {})
        if status != 200 or json.loads(data) != {"status": "ok", "service": "apk-site"}:
            return False
        status, body = http_get(port, APPS[mode][1], config or {})
        return status == 200 and b"<html" in body.lower()
    except (OSError, HTTPException, ValueError):
        return False


def private_app(app, config):
    """Use the actual peer address. Never trust client-supplied proxy headers."""
    expected = config.get("domain") or config["host"]

    def portal(environ, start_response):
        name = environ.get("HTTP_HOST", "").partition(":")[0].lower()
        peer = environ.get("REMOTE_ADDR", "")
        if name != expected or not allowed(peer, config["access"]):
            start_response("403 Forbidden", [("Content-Type", "text/plain")])
            return [b"Private portal"]
        return app(environ, start_response)
    return portal
