"""Compatibility shim.

Preset/model logic now lives in rigscope.presets; this module keeps older
scripts (and the original import in run_preset.py) working.
"""

from rigscope.presets import *  # noqa: F401,F403
from rigscope.presets import LLAMA_SERVER, CUDART, LLM, MODEL_DIRS, PRESET_DIR  # noqa: F401
