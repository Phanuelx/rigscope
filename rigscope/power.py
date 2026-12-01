"""GPU power caps: the unprivileged half.

The dashboard never runs nvidia-smi -pl itself. It calls the small root helper
installed by tools/install-power-control.sh through a narrow sudoers rule; the
helper re-validates the wattage against the card's real range.
"""

import json
import os
import subprocess
import time

from . import config

_saved_cache = {"at": 0.0, "gpus": {}}

def _saved_limits():
    """Persisted per-GPU watt caps, keyed by UUID (cheap; cached ~5 s)."""
    now = time.time()
    if now - _saved_cache["at"] < 5:
        return _saved_cache["gpus"]
    try:
        data = json.loads(config.POWER_STATE.read_text())
        gpus = data.get("gpus") if isinstance(data, dict) else {}
        gpus = gpus if isinstance(gpus, dict) else {}
    except (OSError, json.JSONDecodeError):
        gpus = {}
    _saved_cache.update(at=now, gpus=gpus)
    return gpus


def installed():
    return os.path.exists(config.POWER_HELPER)


def power_apply(limits=None, reset=None):
    """Change GPU watt caps through the root helper + narrow sudoers rule."""
    if not os.path.exists(config.POWER_HELPER):
        return False, ("power control is not installed — run:\n"
                       f"sudo {config.INSTALL_SCRIPT}")

    jobs = []
    for gpu in (reset or []):
        jobs.append([config.POWER_HELPER, "reset", str(gpu)])
    for gpu, watts in (limits or {}).items():
        try:
            w = int(round(float(watts)))
        except (TypeError, ValueError):
            return False, f"invalid wattage for GPU {gpu}: {watts!r}"
        jobs.append([config.POWER_HELPER, "set", str(gpu), str(w)])
    if not jobs:
        return False, "nothing to apply"

    done, failed = [], []
    for cmd in jobs:
        try:
            p = subprocess.run(["sudo", "-n", *cmd],
                               capture_output=True, text=True, timeout=25)
        except (subprocess.SubprocessError, OSError) as e:
            failed.append(str(e))
            continue
        out = (p.stdout + p.stderr).strip()
        if p.returncode == 0:
            done.append(out.splitlines()[0] if out else "ok")
        else:
            failed.append(out or f"exit code {p.returncode}")
    _saved_cache["at"] = 0.0            # refresh caps on the next tick
    if failed:
        detail = " · ".join(failed)[-600:]
        if "password" in detail.lower() or "no tty" in detail.lower():
            detail += f"\nrun: sudo {INSTALL_SCRIPT}"
        return False, detail
    return True, " · ".join(done)[-600:]
