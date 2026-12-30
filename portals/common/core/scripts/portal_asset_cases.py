"""Exercise assets actually loaded by the administrator's project search page."""
from urllib.parse import urlsplit


def check_admin_assets(page, base, out):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    network = page.context.new_cdp_session(page)
    network.send("Network.enable")
    network.send("Network.setCacheDisabled", {"cacheDisabled": True})
    page.goto(base + "/admin/search?q=canvasqa")
    assets = page.evaluate(r"""() => performance.getEntriesByType('resource')
        .filter(e=>new URL(e.name).pathname.startsWith('/static/') && /\.(js|css)$/.test(new URL(e.name).pathname))
        .map(e=>[e.name,e.encodedBodySize,e.decodedBodySize])""")
    network.detach()
    assert assets and not errors
    size = sum(e for url, e, d in assets)
    plain_size = sum(d for url, e, d in assets)
    print("Chrome JS/CSS", len(assets), "encoded", size, "decoded", plain_size, flush=True)
    for suffix in (".css", ".js"):
        url, encoded, decoded = max((r for r in assets if urlsplit(r[0]).path.endswith(suffix)), key=lambda r:r[2])
        print(urlsplit(url).path, encoded, decoded, flush=True)
        assert encoded < decoded

        def fetch(encoding, **headers):
            return page.request.get(url, headers={"Accept-Encoding": encoding, **headers})

        plain = fetch("identity")
        compressed = fetch("gzip")
        assert compressed.status == plain.status == 200
        assert compressed.headers["content-encoding"] == "gzip"
        assert "content-encoding" not in plain.headers
        assert compressed.body() == plain.body() and len(plain.body()) == decoded
        assert compressed.headers["etag"] != plain.headers["etag"]
        for encoding, first, other in (("identity", plain, compressed), ("gzip", compressed, plain)):
            assert "accept-encoding" in first.headers["vary"].lower()
            cached = fetch(encoding, **{"If-None-Match": first.headers["etag"]})
            assert cached.status == 304 and not cached.body() and "accept-encoding" in cached.headers["vary"].lower()
            changed = fetch(encoding, **{"If-None-Match": other.headers["etag"]})
            assert changed.status == 200 and changed.body() == plain.body()
            head = page.request.head(url, headers={"Accept-Encoding": encoding})
            assert head.headers["content-length"] == first.headers["content-length"] and not head.body()
        partial = fetch("gzip", Range="bytes=0-63")
        assert partial.status == 206 and partial.body() == plain.body()[:64]
        assert "content-encoding" not in fetch("gzip;q=0, *;q=1").headers
    assert page.request.get(base + "/static/missing-test-06a.js").status == 404
    page.screenshot(path=out / "search.png")
    print("Chrome decode, identity, gzip, HEAD, Range, variant ETag, 304 and missing asset PASS", flush=True)
