"""The dashboard's fixed action allowlist (no arbitrary command execution).

The action names are stable; what they target comes from rigscope.toml.
One action runs at a time, in a background thread; its progress is part of
every snapshot the frontend receives.
"""

import threading
import time

NAMES = ("model_start", "model_stop", "model_restart",
         "harness_start", "harness_stop", "harness_restart",
         "ctx_fast", "ctx_long", "stop_all")


class ActionRunner:
    def __init__(self, runtime, on_change=None):
        self.on_change = on_change or (lambda: None)
        self.table = {
            "model_start": lambda: runtime.model_action("start"),
            "model_stop": lambda: runtime.model_action("stop"),
            "model_restart": lambda: runtime.model_action("restart"),
            "harness_start": lambda: runtime.harness_action("start"),
            "harness_stop": lambda: runtime.harness_action("stop"),
            "harness_restart": lambda: runtime.harness_action("restart"),
            "ctx_fast": lambda: runtime.ctx("fast"),
            "ctx_long": lambda: runtime.ctx("long"),
            "stop_all": runtime.stop_all,
        }
        self._lock = threading.Lock()
        self._state = {"running": False, "label": "", "detail": "", "ok": None, "at": 0.0}
        self._thread = None

    def __contains__(self, key):
        return key in self.table

    def run(self, key):
        """Start ``key`` in the background; (False, why) if it cannot start."""
        if key not in self.table:
            return False, "unknown action"
        with self._lock:
            if self._state["running"]:
                return False, "another action is still running"
            self._state.update(running=True, label=key, detail="working...", ok=None,
                               at=time.time())
        self._thread = threading.Thread(target=self._work, args=(key,),
                                        name=f"action-{key}", daemon=True)
        self._thread.start()
        self.on_change()
        return True, "started"

    def _work(self, key):
        try:
            ok, out = self.table[key]()
        except Exception as e:  # keep the dashboard alive
            ok, out = False, f"{type(e).__name__}: {e}"
        with self._lock:
            self._state.update(running=False, detail=out, ok=ok, at=time.time())
        self.on_change()

    def join(self, timeout=None):
        """Wait for the current action (tests, shutdown)."""
        t = self._thread
        if t is not None:
            t.join(timeout)

    def snapshot(self):
        with self._lock:
            return dict(self._state)
