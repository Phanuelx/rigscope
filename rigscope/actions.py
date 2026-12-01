"""The dashboard's fixed action allowlist (no arbitrary command execution).

The action names are stable; what they target comes from rigscope.toml.
"""

import threading
import time

from . import services
from .services import _ctx, stop_all

_state_lock = threading.Lock()
_action = {"running": False, "label": "", "detail": "", "ok": None, "at": 0.0}


ACTIONS = {
    "model_start": lambda: services.model_action("start"),
    "model_stop": lambda: services.model_action("stop"),
    "model_restart": lambda: services.model_action("restart"),
    "harness_start": lambda: services.harness_action("start"),
    "harness_stop": lambda: services.harness_action("stop"),
    "harness_restart": lambda: services.harness_action("restart"),
    "ctx_fast": lambda: _ctx("fast"),
    "ctx_long": lambda: _ctx("long"),
    "stop_all": stop_all,
}


def run_action(key):
    with _state_lock:
        if _action["running"]:
            return False, "another action is still running"
        _action.update(running=True, label=key, detail="working...", ok=None, at=time.time())

    def work():
        try:
            ok, out = ACTIONS[key]()
        except Exception as e:  # keep the dashboard alive
            ok, out = False, f"{type(e).__name__}: {e}"
        with _state_lock:
            _action.update(running=False, detail=out, ok=ok, at=time.time())

    threading.Thread(target=work, daemon=True).start()
    return True, "started"


def snapshot():
    with _state_lock:
        return dict(_action)
