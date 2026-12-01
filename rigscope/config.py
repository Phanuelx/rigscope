"""Configuration: paths, ports, unit names and defaults, all overridable.

Resolution order:

1. defaults in ``DEFAULTS`` below
2. ``$RIGSCOPE_CONFIG`` or ``$RIGSCOPE_HOME/rigscope.toml`` (any subset of keys)
3. a few environment overrides (``RIGSCOPE_HOST``, ``RIGSCOPE_PORT``, ...)

Nothing in the code should name a specific model, service or port; the live rig
describes itself in ``rigscope.toml``. See ``rigscope.toml.example``.
"""

import hashlib
import os
import re
import tomllib
from copy import deepcopy
from pathlib import Path

HOME = Path.home()
RIGSCOPE_HOME = Path(os.environ.get("RIGSCOPE_HOME") or (HOME / "llm"))

PACKAGE_DIR = Path(__file__).resolve().parent
WEB_DIR = PACKAGE_DIR / "web"
STATIC_DIR = WEB_DIR / "static"
TEMPLATE_DIR = WEB_DIR / "templates"

CONFIG_PATH = Path(os.environ.get("RIGSCOPE_CONFIG") or (RIGSCOPE_HOME / "rigscope.toml"))
UNIT_DIR = HOME / ".config/systemd/user"

DEFAULTS = {
    "server": {
        "host": "127.0.0.1",
        "port": 8090,
    },
    "llama": {
        "host": "127.0.0.1",
        "default_port": 8080,
        # empty = newest $RIGSCOPE_HOME/bin/llama-b*/llama-server
        "binary": "",
        # empty = newest $RIGSCOPE_HOME/bin/cudart-*
        "cudart": "",
        "threads": 10,
    },
    "model": {
        # optional user unit started by Start when no preset is active
        "unit": "",
        # optional preset started by Start when no preset is active
        "default_preset": "",
    },
    "harness": {
        "unit": "",
        "url": "http://127.0.0.1:3080",
        "label": "harness",
    },
    "paths": {
        # empty values fall back to the standard location under RIGSCOPE_HOME
        "models": "",
        "presets": "",
        "ctx": "",
        "install": "",
    },
    "power": {
        "helper": "/usr/local/sbin/nvidia-power",
        "state": "/etc/nvidia-power-limits.json",
    },
    "presets": {
        "unit_prefix": "llm@",
    },
    "dashboard": {
        "unit": "llm-dashboard",
    },
    "telemetry": {
        "history_points": 48,
        "sample_seconds": 5,
    },
    "stop": {
        "units": ["llm@", "comfyui", "qwen", "ollama", "vllm"],
        "exclude_units": ["llm-dashboard"],
        "markers": ["llama-server", "llama.cpp", "comfyui", "vllm", "ollama",
                    "sd-webui", "stable-diffusion",
                    "text-generation-inference", "kobold"],
    },
}


def _merge(base, over):
    for key, value in (over or {}).items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config(path=None):
    """Load defaults merged with a TOML file. Pure; usable in tests."""
    cfg = deepcopy(DEFAULTS)
    p = Path(path) if path is not None else CONFIG_PATH
    if p.is_file():
        try:
            data = tomllib.loads(p.read_text())
        except (OSError, tomllib.TOMLDecodeError):
            data = {}
        _merge(cfg, data)
    return cfg


CFG = load_config()


def _env(*names, default=None):
    for name in names:
        value = os.environ.get(name)
        if value not in (None, ""):
            return value
    return default


HOST = _env("RIGSCOPE_HOST", default=CFG["server"]["host"])
PORT = int(_env("RIGSCOPE_PORT", "PORT", default=CFG["server"]["port"]))
SERVER_URL = f"http://{HOST}:{PORT}"

LLAMA_HOST = CFG["llama"]["host"]
DEFAULT_LLAMA_PORT = int(CFG["llama"]["default_port"])
DEFAULT_THREADS = int(CFG["llama"]["threads"])

MODEL_UNIT = CFG["model"]["unit"]
DEFAULT_PRESET = CFG["model"]["default_preset"]

HARNESS_UNIT = CFG["harness"]["unit"]
HARNESS_URL = CFG["harness"]["url"].rstrip("/")
HARNESS_LABEL = CFG["harness"]["label"]

MODELS_DIR = Path(CFG["paths"]["models"] or (RIGSCOPE_HOME / "models"))
PRESETS_DIR = Path(CFG["paths"]["presets"] or (RIGSCOPE_HOME / "presets"))
CTX_SCRIPT = Path(CFG["paths"]["ctx"] or (RIGSCOPE_HOME / "ctx.sh"))
INSTALL_SCRIPT = Path(CFG["paths"]["install"] or
                      (RIGSCOPE_HOME / "tools" / "install-power-control.sh"))

POWER_HELPER = Path(CFG["power"]["helper"])
POWER_STATE = Path(CFG["power"]["state"])

PRESET_UNIT_PREFIX = CFG["presets"]["unit_prefix"]
DASHBOARD_UNIT = CFG["dashboard"]["unit"]

HISTORY_POINTS = int(CFG["telemetry"]["history_points"])
SAMPLE_SECONDS = int(CFG["telemetry"]["sample_seconds"])

STOP_UNITS = tuple(CFG["stop"]["units"])
STOP_EXCLUDE_UNITS = tuple(CFG["stop"]["exclude_units"])
STOP_MARKERS = tuple(CFG["stop"]["markers"])


def _build_number(path):
    match = re.search(r"llama-b(\d+)", str(path))
    return int(match.group(1)) if match else -1


def _newest(pattern, explicit):
    if explicit:
        return Path(explicit).expanduser()
    found = list((RIGSCOPE_HOME / "bin").glob(pattern))
    if not found:
        return RIGSCOPE_HOME / "bin" / "llama-server"
    return max(found, key=_build_number)


LLAMA_SERVER = _newest("llama-b*/llama-server", CFG["llama"]["binary"])
CUDART = _newest("cudart-*", CFG["llama"]["cudart"])


def _build_id():
    """Short fingerprint of the frontend assets, used for cache busting."""
    digest = hashlib.sha1()
    for path in sorted(WEB_DIR.rglob("*")):
        if path.suffix in {".html", ".css", ".js"} and path.is_file():
            stat = path.stat()
            digest.update(f"{path.name}:{stat.st_mtime_ns}:{stat.st_size}".encode())
    return digest.hexdigest()[:10]


BUILD = _build_id()
ICONS = tuple(sorted(p.stem for p in (STATIC_DIR / "icons").glob("*.svg")))
