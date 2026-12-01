#!/usr/bin/env python3
"""Launch llama-server from a saved preset. Used by llm@.service."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rigscope.presets import LLAMA_SERVER, build_argv, env_for, load_preset


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: run_preset.py <preset-name>")
    cfg = load_preset(sys.argv[1])
    if not Path(cfg["model"]).is_file():
        sys.exit(f"model not found: {cfg['model']}")
    if not Path(LLAMA_SERVER).is_file():
        sys.exit(f"llama-server not found: {LLAMA_SERVER}")

    os.environ.update(env_for(cfg))
    argv = build_argv(cfg)
    print("exec:", " ".join(argv), flush=True)
    os.execv(argv[0], argv)


if __name__ == "__main__":
    main()
