"""Negotiate text assets on the developer portal without transforming downloads."""
from functools import lru_cache
import gzip

from flask import current_app, request, send_from_directory


@lru_cache(maxsize=48)
def _gzip(data):
    return gzip.compress(data, compresslevel=5, mtime=0)


def admin_static(filename):
    if not filename.lower().endswith((".css", ".js")):
        return current_app.send_static_file(filename)
    encoding = request.accept_encodings.best_match(["gzip", "identity"])
    if encoding != "gzip" or request.range is not None or current_app.config.get("USE_X_SENDFILE"):
        response = current_app.send_static_file(filename)
    else:
        # Apply conditions after choosing the representation so a plain ETag
        # cannot turn a gzip request into a false 304.
        response = send_from_directory(current_app.static_folder, filename, conditional=False)
        if 1024 <= (response.content_length or 0) <= 512 * 1024:
            response.direct_passthrough = False
            data = response.get_data()
            packed = _gzip(data)
            if len(packed) < len(data):
                response.set_data(packed)
                response.headers["Content-Encoding"] = "gzip"
                response.add_etag(overwrite=True)
        response.make_conditional(request)
    response.vary.add("Accept-Encoding")
    return response
