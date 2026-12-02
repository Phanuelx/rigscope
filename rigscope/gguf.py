"""GGUF header reading: enough metadata to describe a model file. Stdlib only."""

import json
import re
import struct
from pathlib import Path

_GGUF_SCALARS = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i",
                 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}


def gguf_meta(path, max_bytes=8_000_000):
    """Read the metadata section of a GGUF header. Returns {} if unreadable."""
    try:
        with open(path, "rb") as fh:
            buf = fh.read(max_bytes)
    except OSError:
        return {}
    if buf[:4] != b"GGUF":
        return {}
    off = 4
    try:
        version = struct.unpack_from("<I", buf, off)[0]
        off += 4
        off += 8  # tensor count
        n_kv = struct.unpack_from("<Q", buf, off)[0]
        off += 8
    except struct.error:
        return {}

    def rd_str():
        nonlocal off
        n = struct.unpack_from("<Q", buf, off)[0]
        off += 8
        s = buf[off:off + n].decode("utf-8", "replace")
        off += n
        return s

    def rd_val(t, keep=True):
        nonlocal off
        if t == 8:
            return rd_str()
        if t == 9:
            et = struct.unpack_from("<I", buf, off)[0]
            off += 4
            n = struct.unpack_from("<Q", buf, off)[0]
            off += 8
            out = []
            for i in range(n):
                v = rd_val(et, keep and i < 8)
                if keep and i < 8:
                    out.append(v)
            return out
        fmt = _GGUF_SCALARS.get(t)
        if not fmt:
            raise ValueError(f"bad gguf type {t}")
        v = struct.unpack_from(fmt, buf, off)[0]
        off += struct.calcsize(fmt)
        return v

    meta = {}
    for _ in range(n_kv):
        try:
            key = rd_str()
            vtype = struct.unpack_from("<I", buf, off)[0]
            off += 4
            # Keep the header names we care about; skip the payload of the rest.
            meta[key] = rd_val(vtype, keep=key in ("general.architecture",) or
                               key.endswith((".block_count", ".context_length",
                                             ".expert_count", ".embedding_length",
                                             ".attention.head_count", ".name")))
        except (struct.error, ValueError, IndexError):
            break
    return {"version": version, **meta}


def model_info(path):
    path = Path(path)
    meta = gguf_meta(path)
    arch = meta.get("general.architecture") or ""
    n_layers = meta.get(f"{arch}.block_count")
    ctx = meta.get(f"{arch}.context_length")
    name = path.name
    is_mmproj = "mmproj" in name.lower()
    is_draft = bool(re.search(r"(dspark|draft|mtp)", name, re.I))
    mtp = bool(re.search(r"mtp", json.dumps(meta), re.I))
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return {
        "name": name,
        "path": str(path),
        "size": size,
        "arch": arch,
        "layers": int(n_layers) if isinstance(n_layers, int) else None,
        "ctx_train": int(ctx) if isinstance(ctx, int) else None,
        "mmproj": is_mmproj,
        "draft": is_draft,
        "mtp": mtp,
    }
