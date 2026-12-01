#!/usr/bin/env python3
"""Model discovery, presets and llama.cpp argument building.

Shared by dashboard.py (configuration UI) and run_preset.py (actual launch) so
the argument list is produced in exactly one place. Stdlib only.
"""

import json
import os
import re
import struct
from pathlib import Path

from . import config

LLM = config.RIGSCOPE_HOME
MODEL_DIRS = [config.MODELS_DIR]
PRESET_DIR = config.PRESETS_DIR
LLAMA_SERVER = config.LLAMA_SERVER
CUDART = config.CUDART

SPEC_TYPES = ["none", "draft-mtp", "draft-dflash", "draft-dflash2", "draft-dspark",
              "draft-eagle3", "draft-simple", "draft-lilicorr",
              "ngram-simple", "ngram-mod", "ngram-cache"]
MODES = ["layer", "tensor"]
CACHE_TYPES = ["f16", "q8_0", "q4_0", "q4_1", "q5_0", "q5_1", "bf16"]
REASONING = ["default", "minimal", "low", "medium", "high", "xhigh", "max"]

_NAME_OK = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def valid_name(name):
    return bool(_NAME_OK.match(name or ""))


# ------------------------------------------------------------------- gguf ---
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


def scan_models():
    seen, models = set(), []
    for root in MODEL_DIRS:
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*.gguf")):
            if p in seen:
                continue
            seen.add(p)
            models.append(model_info(p))
    return models


def find_mmproj(models=None):
    for m in models if models is not None else scan_models():
        if m["mmproj"]:
            return m["path"]
    return None


# ---------------------------------------------------------------- presets ---
def _defaults():
    return {
        "name": "", "model": "", "mmproj": "", "alias": "", "binary": "",
        "host": config.LLAMA_HOST, "port": config.DEFAULT_LLAMA_PORT, "ctx": 32768,
        "mode": "layer", "ngl": "", "tensor_split": "",
        "fit": True, "fit_target": 512,
        "cache_k": "q8_0", "cache_v": "q8_0", "flash_attn": "on",
        "spec": "none", "spec_draft_model": "", "spec_n_max": 2,
        "spec_ngl": "all", "spec_cache_k": "q4_0", "spec_cache_v": "q4_0",
        "parallel": 1, "threads": config.DEFAULT_THREADS, "reasoning": "default",
        "jinja": True, "metrics": True,
        "temp": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0,
        "batch": 0, "ubatch": 0,
    }


def load_preset(name):
    if not valid_name(name):
        raise ValueError("bad preset name")
    p = PRESET_DIR / f"{name}.json"
    cfg = _defaults()
    cfg.update(json.loads(p.read_text()))
    cfg["name"] = name
    return cfg


def save_preset(cfg):
    name = cfg.get("name") or ""
    if not valid_name(name):
        raise ValueError("preset name must be letters, digits, dot, dash or underscore")
    PRESET_DIR.mkdir(parents=True, exist_ok=True)
    clean = _defaults()
    clean.update({k: v for k, v in cfg.items() if k in clean})
    clean["name"] = name
    (PRESET_DIR / f"{name}.json").write_text(json.dumps(clean, indent=1))
    return clean


def list_presets():
    if not PRESET_DIR.is_dir():
        return []
    out = []
    for p in sorted(PRESET_DIR.glob("*.json")):
        try:
            cfg = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"name": p.stem,
                    "model": Path(cfg.get("model", "")).name,
                    "port": cfg.get("port", config.DEFAULT_LLAMA_PORT),
                    "ctx": cfg.get("ctx"),
                    "mode": cfg.get("mode"),
                    "spec": cfg.get("spec")})
    return out


# ------------------------------------------------------------------ argv ---
def build_argv(cfg, binary=None):
    """Produce the llama-server argv for a preset."""
    c = _defaults()
    c.update(cfg)
    if not c["model"]:
        raise ValueError("preset has no model")

    argv = [str(binary or c.get("binary") or LLAMA_SERVER), "--model", c["model"]]
    if c.get("mmproj"):
        argv += ["--mmproj", c["mmproj"]]
    if c.get("alias"):
        argv += ["--alias", c["alias"]]
    argv += ["--host", c["host"], "--port", str(int(c["port"]))]
    argv += ["--ctx-size", str(int(c["ctx"]))]
    argv += ["--flash-attn", c["flash_attn"]]
    if c.get("jinja"):
        argv += ["--jinja"]
    if c.get("metrics"):
        argv += ["--metrics"]
    argv += ["--parallel", str(int(c["parallel"]))]
    argv += ["--threads", str(int(c["threads"]))]

    spec = c.get("spec") or "none"
    if c.get("reasoning") and c["reasoning"] != "default":
        argv += ["--reasoning-format", "deepseek", "--reasoning-effort", c["reasoning"]]

    if c["mode"] == "tensor":
        argv += ["--split-mode", "tensor",
                 "--tensor-split", c["tensor_split"] or "0.40,0.60",
                 "--n-gpu-layers", c["ngl"] or "all",
                 "--fit", "off",
                 "--no-mmproj-offload",
                 "--cache-type-k", "f16",
                 "--cache-type-v", "f16",
                 "--batch-size", str(int(c["batch"] or 512)),
                 "--ubatch-size", str(int(c["ubatch"] or 128))]
        if spec != "none":
            argv += ["--spec-type", spec,
                     "--spec-draft-n-max", str(int(c["spec_n_max"])),
                     "--spec-draft-ngl", c["spec_ngl"] or "all",
                     "--spec-draft-type-k", c["spec_cache_k"],
                     "--spec-draft-type-v", c["spec_cache_v"]]
    else:
        argv += ["--split-mode", "layer",
                 "--cache-type-k", c["cache_k"],
                 "--cache-type-v", c["cache_v"]]
        if c.get("fit"):
            argv += ["--fit", "on", "--fit-target", str(int(c["fit_target"]))]
        if c.get("tensor_split"):
            argv += ["--tensor-split", c["tensor_split"]]
        if c.get("ngl"):
            argv += ["--n-gpu-layers", str(c["ngl"])]
        if spec != "none":
            argv += ["--spec-type", spec]

    if c.get("spec_draft_model"):
        argv += ["--spec-draft-model", c["spec_draft_model"]]

    argv += ["--temp", str(float(c["temp"])),
             "--top-p", str(float(c["top_p"])),
             "--top-k", str(int(c["top_k"])),
             "--min-p", str(float(c["min_p"]))]
    return argv


def env_for(cfg):
    binary = Path(cfg.get("binary") or LLAMA_SERVER)
    dirs = [str(binary.parent)]
    if CUDART and Path(CUDART).is_dir() and str(CUDART) not in dirs:
        dirs.append(str(CUDART))
    env = {"LD_LIBRARY_PATH": ":".join(dirs)}
    if cfg.get("mode") == "tensor":
        env["GGML_CUDA_DISABLE_GRAPHS"] = "1"
    return env
