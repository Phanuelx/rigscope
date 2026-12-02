#!/usr/bin/env python3
"""Launch llama-server from a saved preset. Used by llm@.service."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rigscope.config import Settings
from rigscope.presets import PresetStore


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: run_preset.py <preset-name>")
    settings = Settings.load()
    store = PresetStore(settings)
    cfg = store.load(sys.argv[1])
    if not Path(cfg["model"]).is_file():
        sys.exit(f"model not found: {cfg['model']}")
    binary = Path(cfg.get("binary") or settings.llama_server)
    if not binary.is_file():
        sys.exit(f"llama-server not found: {binary}")

    os.environ.update(store.env_for(cfg))
    argv = store.build_argv(cfg)
    print("exec:", " ".join(argv), flush=True)
    os.execv(argv[0], argv)


if __name__ == "__main__":
    main()
