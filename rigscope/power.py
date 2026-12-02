"""GPU power caps: the unprivileged half.

The dashboard never runs nvidia-smi -pl itself. It calls the small root helper
installed by tools/install-power-control.sh through a narrow sudoers rule; the
helper re-validates the wattage against the card's real range.
"""

import json
import threading
import time


class PowerControl:
    def __init__(self, settings, shell, cache_seconds=5.0):
        self.settings = settings
        self.shell = shell
        self.cache_seconds = cache_seconds
        self._cache = {"at": None, "gpus": {}}
        self._lock = threading.Lock()

    def installed(self):
        return self.settings.power_helper.exists()

    def saved(self):
        """Persisted per-GPU watt caps, keyed by UUID (cheap; cached a few seconds)."""
        now = time.monotonic()
        with self._lock:
            at = self._cache["at"]
            if at is not None and now - at < self.cache_seconds:
                return self._cache["gpus"]
        try:
            data = json.loads(self.settings.power_state.read_text())
            gpus = data.get("gpus") if isinstance(data, dict) else {}
            gpus = gpus if isinstance(gpus, dict) else {}
        except (OSError, json.JSONDecodeError):
            gpus = {}
        with self._lock:
            self._cache.update(at=now, gpus=gpus)
        return gpus

    def annotate(self, gpus):
        """Add each card's saved target (``target_w``, ``saved``) to GPU readings."""
        saved = self.saved()
        out = []
        for g in gpus:
            target = (saved.get(g.get("uuid")) or {}).get("limit_w")
            out.append(dict(g, target_w=target, saved=target is not None))
        return out

    def apply(self, limits=None, reset=None):
        """Change GPU watt caps through the root helper + narrow sudoers rule."""
        helper = self.settings.power_helper
        install = self.settings.install_script
        if not helper.exists():
            return False, ("power control is not installed — run:\n"
                           f"sudo {install}")

        jobs = []
        for gpu in (reset or []):
            jobs.append([str(helper), "reset", str(gpu)])
        for gpu, watts in (limits or {}).items():
            try:
                w = int(round(float(watts)))
            except (TypeError, ValueError):
                return False, f"invalid wattage for GPU {gpu}: {watts!r}"
            jobs.append([str(helper), "set", str(gpu), str(w)])
        if not jobs:
            return False, "nothing to apply"

        done, failed = [], []
        for cmd in jobs:
            r = self.shell.run(["sudo", "-n", *cmd], timeout=25)
            out = (r.stdout + r.stderr).strip()
            if r.ok:
                done.append(out.splitlines()[0] if out else "ok")
            else:
                failed.append(out or f"exit code {r.code}")
        with self._lock:
            self._cache["at"] = None            # re-read the saved caps next time
        if failed:
            detail = " · ".join(failed)[-600:]
            if "password" in detail.lower() or "no tty" in detail.lower():
                detail += f"\nrun: sudo {install}"
            return False, detail
        return True, " · ".join(done)[-600:]
