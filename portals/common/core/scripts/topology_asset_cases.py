"""Read the real asset, then test invalidation using only temporary script parts."""
from unittest.mock import patch


def check_workbench_asset(page, base, root):
    from services.ops import workbench_script as script

    url = base + "/ops-assets/workbench.js"

    def get(encoding, etag=None):
        headers = {"Accept-Encoding": encoding}
        if etag:
            headers["If-None-Match"] = etag
        return page.request.get(url, headers=headers)

    plain = get("identity")
    zipped = get("gzip")
    assert plain.status == zipped.status == 200
    assert "content-encoding" not in plain.headers and zipped.headers["content-encoding"] == "gzip"
    assert "accept-encoding" in zipped.headers["vary"].lower()
    assert "no-cache" in zipped.headers["cache-control"]
    assert plain.body() == zipped.body() == script.workbench_javascript().encode("utf8")
    assert int(zipped.headers["content-length"]) < len(plain.body())
    assert plain.headers["etag"] != zipped.headers["etag"]
    for encoding, original in (("identity", plain), ("gzip", zipped)):
        same = get(encoding, original.headers["etag"])
        assert same.status == 304 and not same.body()
    switch = get("gzip;q=0, *;q=1", zipped.headers["etag"])
    assert switch.status == 200 and "content-encoding" not in switch.headers and switch.body() == plain.body()
    print("Identity and gzip bytes", len(plain.body()), zipped.headers["content-length"], "304 and encoding switch PASS")

    folder = root / "temporary-parts"
    folder.mkdir()
    with patch.object(script, "_PARTS", folder):
        first = folder / "part_01.js"
        second = folder / "part_02.js"
        second.write_text("const b = 1;", encoding="utf8")
        old = get("gzip")
        first.write_text("const a = 2;", encoding="utf8")
        added = get("gzip", old.headers["etag"])
        assert added.status == 200 and "const a = 2;\nconst b = 1;" in added.text()
        first.write_text("const a = 3;", encoding="utf8")
        changed = get("gzip", added.headers["etag"])
        assert changed.status == 200 and "const a = 3;" in changed.text()
        second.unlink()
        removed = get("gzip", changed.headers["etag"])
        assert removed.status == 200 and "const b" not in removed.text()
    assert get("gzip").body() == plain.body()
    print("Add, order, same-size edit, remove and restore PASS")
