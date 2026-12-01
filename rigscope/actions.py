"""The dashboard's fixed action allowlist (no arbitrary command execution)."""

import threading
import time

from .services import _ctx, _svc_action, stop_all

_state_lock = threading.Lock()
_action = {"running": False, "label": "", "detail": "", "ok": None, "at": 0.0}


ACTIONS = {
    "model_start": lambda: _svc_action("qwen3.8", "start"),
    "model_stop": lambda: _svc_action("qwen3.8", "stop"),
    "model_restart": lambda: _svc_action("qwen3.8", "restart"),
    "dsh_start": lambda: _svc_action("dsh-web", "start"),
    "dsh_stop": lambda: _svc_action("dsh-web", "stop"),
    "dsh_restart": lambda: _svc_action("dsh-web", "restart"),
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
