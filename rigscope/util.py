"""Small shared helpers."""

from pathlib import Path


def read(path, default=""):
    """Read a text file, returning default if it is missing or unreadable."""
    try:
        return Path(path).read_text()
    except OSError:
        return default
