"""Frontend asset fingerprint and the inline SVG icon set."""

import functools
import hashlib

from markupsafe import Markup

from ..config import STATIC_DIR, WEB_DIR


@functools.lru_cache(maxsize=1)
def build_id():
    """Short fingerprint of the frontend assets, used for cache busting.

    Computed once per process: open pages reload when a restarted panel
    reports a different value.
    """
    digest = hashlib.sha1()
    for path in sorted(WEB_DIR.rglob("*")):
        if path.suffix in {".html", ".css", ".js"} and path.is_file():
            stat = path.stat()
            rel = path.relative_to(WEB_DIR).as_posix()
            digest.update(f"{rel}:{stat.st_mtime_ns}:{stat.st_size}".encode())
    return digest.hexdigest()[:10]


@functools.lru_cache(maxsize=1)
def icons():
    return tuple(sorted(p.stem for p in (STATIC_DIR / "icons").glob("*.svg")))


@functools.lru_cache(maxsize=None)
def icon(name):
    """Inline an SVG from web/static/icons (trusted, shipped files)."""
    if name not in icons():
        return ""
    try:
        return Markup((STATIC_DIR / "icons" / f"{name}.svg").read_text().strip())
    except OSError:
        return ""
