"""Model discovery, presets and llama.cpp argument building. Stdlib only.

Shared by the web API (configuration UI) and run_preset.py (the systemd
launcher), so the argument list is produced in exactly one place.

``PresetStore`` is the API. The module-level functions (``load_preset``,
``build_argv``, ...) and names (``LLAMA_SERVER``, ``PRESET_DIR``, ...) of
earlier versions remain as thin wrappers over a store built from the default
settings.
"""

import functools
import json
import re
import threading
from pathlib import Path

from .config import Settings, default_settings
from .gguf import gguf_meta, model_info  # noqa: F401  (re-exported)

SPEC_TYPES = ["none", "draft-mtp", "draft-dflash", "draft-dflash2", "draft-dspark",
              "draft-eagle3", "draft-simple", "draft-lilicorr",
              "ngram-simple", "ngram-mod", "ngram-cache"]
MODES = ["layer", "tensor"]
CACHE_TYPES = ["f16", "q8_0", "q4_0", "q4_1", "q5_0", "q5_1", "bf16"]
REASONING = ["default", "minimal", "low", "medium", "high", "xhigh", "max"]

_NAME_OK = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def valid_name(name):
    return bool(_NAME_OK.match(name or ""))


class PresetStore:
    """Presets on disk plus the GGUF files they can point at."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.dir = Path(settings.presets_dir)
        self.model_dirs = [Path(settings.models_dir)]
        self._info_cache = {}
        self._lock = threading.Lock()

    # -------------------------------------------------------------- models ---
    def _model_info(self, path):
        """model_info() cached by size and mtime; GGUF headers can be megabytes."""
        try:
            st = path.stat()
            key = (str(path), st.st_size, st.st_mtime_ns)
        except OSError:
            return model_info(path)
        with self._lock:
            hit = self._info_cache.get(key)
        if hit is None:
            hit = model_info(path)
            with self._lock:
                self._info_cache[key] = hit
        return dict(hit)

    def scan_models(self):
        seen, models = set(), []
        for root in self.model_dirs:
            if not root.is_dir():
                continue
            for p in sorted(root.rglob("*.gguf")):
                if p in seen:
                    continue
                seen.add(p)
                models.append(self._model_info(p))
        return models

    def find_mmproj(self, models=None):
        for m in models if models is not None else self.scan_models():
            if m["mmproj"]:
                return m["path"]
        return None

    # ------------------------------------------------------------- presets ---
    def defaults(self):
        s = self.settings
        return {
            "name": "", "model": "", "mmproj": "", "alias": "", "binary": "",
            "host": s.llama_host, "port": s.default_llama_port, "ctx": 32768,
            "mode": "layer", "ngl": "", "tensor_split": "",
            "fit": True, "fit_target": 512,
            "cache_k": "q8_0", "cache_v": "q8_0", "flash_attn": "on",
            "spec": "none", "spec_draft_model": "", "spec_n_max": 2,
            "spec_ngl": "all", "spec_cache_k": "q4_0", "spec_cache_v": "q4_0",
            "parallel": 1, "threads": s.threads, "reasoning": "default",
            "jinja": True, "metrics": True,
            "temp": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0,
            "batch": 0, "ubatch": 0,
        }

    def load(self, name):
        if not valid_name(name):
            raise ValueError("bad preset name")
        cfg = self.defaults()
        cfg.update(json.loads((self.dir / f"{name}.json").read_text()))
        cfg["name"] = name
        return cfg

    def save(self, cfg):
        name = cfg.get("name") or ""
        if not valid_name(name):
            raise ValueError("preset name must be letters, digits, dot, dash or underscore")
        self.dir.mkdir(parents=True, exist_ok=True)
        clean = self.defaults()
        clean.update({k: v for k, v in cfg.items() if k in clean})
        clean["name"] = name
        (self.dir / f"{name}.json").write_text(json.dumps(clean, indent=1))
        return clean

    def list(self):
        if not self.dir.is_dir():
            return []
        out = []
        for p in sorted(self.dir.glob("*.json")):
            try:
                cfg = json.loads(p.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            out.append({"name": p.stem,
                        "model": Path(cfg.get("model", "")).name,
                        "port": cfg.get("port", self.settings.default_llama_port),
                        "ctx": cfg.get("ctx"),
                        "mode": cfg.get("mode"),
                        "spec": cfg.get("spec")})
        return out

    def port(self, name):
        """The port a preset serves on (the default when it cannot be read)."""
        try:
            return int(self.load(name).get("port", self.settings.default_llama_port))
        except (OSError, ValueError, json.JSONDecodeError):
            return self.settings.default_llama_port

    # ---------------------------------------------------------------- argv ---
    def build_argv(self, cfg, binary=None):
        """Produce the llama-server argv for a preset."""
        c = self.defaults()
        c.update(cfg)
        if not c["model"]:
            raise ValueError("preset has no model")

        argv = [str(binary or c.get("binary") or self.settings.llama_server),
                "--model", c["model"]]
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
        if int(c.get("threads") or 0) > 0:          # 0 = let llama.cpp pick for this CPU
            argv += ["--threads", str(int(c["threads"]))]

        spec = c.get("spec") or "none"
        if c.get("reasoning") and c["reasoning"] != "default":
            argv += ["--reasoning-format", "deepseek", "--reasoning-effort", c["reasoning"]]

        if c["mode"] == "tensor":
            argv += ["--split-mode", "tensor"]
            if c.get("tensor_split"):               # empty = llama.cpp splits by free VRAM
                argv += ["--tensor-split", c["tensor_split"]]
            argv += ["--n-gpu-layers", c["ngl"] or "all",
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

    def env_for(self, cfg):
        """Environment for llama-server: its own libraries, then the CUDA runtime."""
        binary = Path(cfg.get("binary") or self.settings.llama_server)
        cudart = self.settings.cudart
        dirs = [str(binary.parent)]
        if cudart and Path(cudart).is_dir() and str(cudart) not in dirs:
            dirs.append(str(cudart))
        env = {"LD_LIBRARY_PATH": ":".join(dirs)}
        if cfg.get("mode") == "tensor":
            env["GGML_CUDA_DISABLE_GRAPHS"] = "1"
        return env


# --------------------------------------------------- module-level wrappers ---
@functools.lru_cache(maxsize=1)
def default_store():
    return PresetStore(default_settings())


def scan_models():
    return default_store().scan_models()


def find_mmproj(models=None):
    return default_store().find_mmproj(models)


def load_preset(name):
    return default_store().load(name)


def save_preset(cfg):
    return default_store().save(cfg)


def list_presets():
    return default_store().list()


def build_argv(cfg, binary=None):
    return default_store().build_argv(cfg, binary)


def env_for(cfg):
    return default_store().env_for(cfg)


_LEGACY = {
    "LLM": lambda s: s.home,
    "MODEL_DIRS": lambda s: [s.models_dir],
    "PRESET_DIR": lambda s: s.presets_dir,
    "LLAMA_SERVER": lambda s: s.llama_server,
    "CUDART": lambda s: s.cudart,
}


def __getattr__(name):
    if name in _LEGACY:
        return _LEGACY[name](default_settings())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
