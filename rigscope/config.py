"""Configuration: defaults, rigscope.toml and the environment, as one object.

Resolution order:

1. ``DEFAULTS`` below
2. ``$RIGSCOPE_CONFIG`` or ``$RIGSCOPE_HOME/rigscope.toml`` (any subset of keys)
3. a few environment overrides (``RIGSCOPE_HOST``, ``RIGSCOPE_PORT``, ...)

``Settings.load()`` does all three and returns a frozen ``Settings``. Every
component receives the instance it should use, so nothing reads configuration
at import time and tests can build as many independent configurations as they
like. Nothing in the code should name a specific model, service or port; the
live rig describes itself in ``rigscope.toml``. See ``rigscope.toml.example``.

The upper-case module attributes of earlier versions (``config.PORT``,
``config.MODEL_UNIT``, ...) still resolve, lazily, against ``default_settings()``
for scripts written against them.
"""

import functools
import os
import re
import tomllib
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

HOME = Path.home()

PACKAGE_DIR = Path(__file__).resolve().parent
WEB_DIR = PACKAGE_DIR / "web"
STATIC_DIR = WEB_DIR / "static"
TEMPLATE_DIR = WEB_DIR / "templates"

DEFAULTS = {
    "server": {
        "host": "127.0.0.1",
        "port": 8090,
        # live connections (/api/stream) served at once; more fall back to polling
        "max_streams": 16,
    },
    "llama": {
        "host": "127.0.0.1",
        "default_port": 8080,
        # empty = newest $RIGSCOPE_HOME/bin/llama-b*/llama-server
        "binary": "",
        # empty = newest $RIGSCOPE_HOME/bin/cudart-*
        "cudart": "",
        # llama-server --threads for new presets; 0 = llama.cpp's own choice for this CPU
        "threads": 0,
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
        # GPU trace length and the spacing of its points
        "history_points": 48,
        "sample_seconds": 5,
        # how often a fresh snapshot is taken while someone is watching
        "interval_seconds": 2,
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


def load_config(path):
    """Defaults merged with a TOML file, as plain dicts. Pure; usable in tests."""
    cfg = deepcopy(DEFAULTS)
    p = Path(path)
    if p.is_file():
        try:
            data = tomllib.loads(p.read_text())
        except (OSError, tomllib.TOMLDecodeError):
            data = {}
        _merge(cfg, data)
    return cfg


def _env(environ, *names, default=None):
    for name in names:
        value = environ.get(name)
        if value not in (None, ""):
            return value
    return default


def _build_number(path):
    match = re.search(r"llama-b(\d+)", str(path))
    return int(match.group(1)) if match else -1


def _newest(home, pattern, explicit, fallback):
    """An explicit path, else the highest-numbered build under home/bin."""
    if explicit:
        return Path(explicit).expanduser()
    found = list((home / "bin").glob(pattern))
    if not found:
        return home / "bin" / fallback
    return max(found, key=_build_number)


@dataclass(frozen=True)
class Settings:
    """Everything configurable, resolved. Build with ``Settings.load()``."""

    home: Path
    config_path: Path
    host: str
    port: int
    max_streams: int
    llama_host: str
    default_llama_port: int
    llama_server: Path
    cudart: Path
    threads: int
    model_unit: str
    default_preset: str
    harness_unit: str
    harness_url: str
    harness_label: str
    preset_unit_prefix: str
    dashboard_unit: str
    models_dir: Path
    presets_dir: Path
    ctx_script: Path
    install_script: Path
    power_helper: Path
    power_state: Path
    history_points: int
    sample_seconds: float
    interval_seconds: float
    stop_units: tuple
    stop_exclude_units: tuple
    stop_markers: tuple
    unit_dir: Path = HOME / ".config/systemd/user"
    raw: dict = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def load(cls, path=None, environ=None):
        """Defaults + TOML file + environment. ``environ`` defaults to os.environ."""
        env = os.environ if environ is None else environ
        home = Path(_env(env, "RIGSCOPE_HOME", default=HOME / "llm")).expanduser()
        cfg_path = Path(path) if path is not None else Path(
            _env(env, "RIGSCOPE_CONFIG", default=home / "rigscope.toml"))
        return cls.from_dict(load_config(cfg_path), home=home,
                             config_path=cfg_path, environ=env)

    @classmethod
    def from_dict(cls, cfg, *, home, config_path=None, environ=None):
        env = {} if environ is None else environ
        home = Path(home)
        paths = cfg["paths"]
        tele = cfg["telemetry"]
        stop = cfg["stop"]
        return cls(
            home=home,
            config_path=Path(config_path or home / "rigscope.toml"),
            host=_env(env, "RIGSCOPE_HOST", default=cfg["server"]["host"]),
            port=int(_env(env, "RIGSCOPE_PORT", "PORT", default=cfg["server"]["port"])),
            max_streams=max(0, int(cfg["server"].get("max_streams", 16))),
            llama_host=cfg["llama"]["host"],
            default_llama_port=int(cfg["llama"]["default_port"]),
            llama_server=_newest(home, "llama-b*/llama-server",
                                 cfg["llama"]["binary"], "llama-server"),
            cudart=_newest(home, "cudart-*", cfg["llama"]["cudart"], "cudart"),
            threads=int(cfg["llama"]["threads"]),
            model_unit=cfg["model"]["unit"],
            default_preset=cfg["model"]["default_preset"],
            harness_unit=cfg["harness"]["unit"],
            harness_url=cfg["harness"]["url"].rstrip("/"),
            harness_label=cfg["harness"]["label"],
            preset_unit_prefix=cfg["presets"]["unit_prefix"],
            dashboard_unit=cfg["dashboard"]["unit"],
            models_dir=Path(paths["models"] or home / "models"),
            presets_dir=Path(paths["presets"] or home / "presets"),
            ctx_script=Path(paths["ctx"] or home / "ctx.sh"),
            install_script=Path(paths["install"] or
                                home / "tools" / "install-power-control.sh"),
            power_helper=Path(cfg["power"]["helper"]),
            power_state=Path(cfg["power"]["state"]),
            history_points=max(2, int(tele["history_points"])),
            sample_seconds=max(0.5, float(tele["sample_seconds"])),
            interval_seconds=max(0.5, float(tele.get("interval_seconds", 2))),
            stop_units=tuple(stop["units"]),
            stop_exclude_units=tuple(stop["exclude_units"]),
            stop_markers=tuple(stop["markers"]),
            raw=cfg,
        )

    @property
    def server_url(self):
        """URL a local client (the desktop shell) should use to reach the panel."""
        host = self.host
        if host in ("0.0.0.0", "", "::"):
            host = "127.0.0.1"
        elif ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"http://{host}:{self.port}"


@functools.lru_cache(maxsize=1)
def default_settings():
    """Settings from the process environment, loaded once."""
    return Settings.load()


# Upper-case names of earlier versions -> Settings attributes.
_LEGACY = {
    "RIGSCOPE_HOME": "home", "CONFIG_PATH": "config_path", "CFG": "raw",
    "HOST": "host", "PORT": "port", "SERVER_URL": "server_url",
    "LLAMA_HOST": "llama_host", "DEFAULT_LLAMA_PORT": "default_llama_port",
    "DEFAULT_THREADS": "threads", "LLAMA_SERVER": "llama_server", "CUDART": "cudart",
    "MODEL_UNIT": "model_unit", "DEFAULT_PRESET": "default_preset",
    "HARNESS_UNIT": "harness_unit", "HARNESS_URL": "harness_url",
    "HARNESS_LABEL": "harness_label",
    "MODELS_DIR": "models_dir", "PRESETS_DIR": "presets_dir",
    "CTX_SCRIPT": "ctx_script", "INSTALL_SCRIPT": "install_script",
    "POWER_HELPER": "power_helper", "POWER_STATE": "power_state",
    "PRESET_UNIT_PREFIX": "preset_unit_prefix", "DASHBOARD_UNIT": "dashboard_unit",
    "HISTORY_POINTS": "history_points", "SAMPLE_SECONDS": "sample_seconds",
    "STOP_UNITS": "stop_units", "STOP_EXCLUDE_UNITS": "stop_exclude_units",
    "STOP_MARKERS": "stop_markers", "UNIT_DIR": "unit_dir",
}


def __getattr__(name):
    if name in _LEGACY:
        return getattr(default_settings(), _LEGACY[name])
    if name in ("BUILD", "ICONS"):
        from .web import assets
        return assets.build_id() if name == "BUILD" else assets.icons()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
