#!/usr/bin/env python3
"""NVIDIA power-limit helper for the local inference rig.

Installed as /usr/local/sbin/nvidia-power (root:root, 0755) and called by the
dashboard through a narrow NOPASSWD sudoers rule. It is deliberately not a
generic command runner: the only operations are show / set / reset / snapshot /
apply-saved, wattages are validated against each card's real min/max, and every
GPU lookup goes through nvidia-smi with a UUID argument.

State lives in /etc/nvidia-power-limits.json (0644, keyed by GPU UUID so it
survives PCIe enumeration changes). nvidia-powercap.service runs
"apply-saved" at boot, which is what makes a limit survive a reboot.

Usage:
    nvidia-power show                 # JSON, works unprivileged
    nvidia-power set <gpu> <watts>    # root
    nvidia-power reset <gpu>          # root, restore the default limit
    nvidia-power snapshot             # root, persist the *current* limits
    nvidia-power apply-saved          # root, re-apply the persisted limits
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CONF = Path("/etc/nvidia-power-limits.json")
QUERY = ("index,uuid,name,power.limit,power.default_limit,"
         "power.min_limit,power.max_limit")


def die(msg, code=2):
    print(f"nvidia-power: {msg}", file=sys.stderr)
    sys.exit(code)


def _num(s):
    s = (s or "").strip()
    if not s or s in ("N/A", "[N/A]", "[Not Supported]", "[Unknown Error]"):
        return None
    try:
        return float(s.split()[0])
    except ValueError:
        return None


def query_gpus():
    try:
        p = subprocess.run(
            ["nvidia-smi", f"--query-gpu={QUERY}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15,
        )
    except (subprocess.SubprocessError, OSError) as e:
        die(f"nvidia-smi failed: {e}")
    if p.returncode != 0:
        die((p.stderr or p.stdout).strip() or "nvidia-smi failed")
    gpus = []
    for line in p.stdout.strip().splitlines():
        parts = [x.strip() for x in line.split(",")]
        if len(parts) < 7:
            continue
        gpus.append({
            "index": int(_num(parts[0]) or 0),
            "uuid": parts[1],
            "name": parts[2],
            "limit_w": _num(parts[3]),
            "default_w": _num(parts[4]),
            "min_w": _num(parts[5]),
            "max_w": _num(parts[6]),
        })
    return gpus


def read_conf():
    try:
        data = json.loads(CONF.read_text())
    except (OSError, json.JSONDecodeError):
        return {"gpus": {}}
    if not isinstance(data, dict) or not isinstance(data.get("gpus"), dict):
        return {"gpus": {}}
    return data


def write_conf(data):
    data["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    CONF.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(CONF.parent), prefix=".nvidia-power-")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, CONF)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def resolve(gpus, key):
    key = str(key).strip()
    for g in gpus:
        if key == g["uuid"] or key == str(g["index"]):
            return g
    # last resort: unique name match (e.g. "RTX 3060") when the index moved
    hits = [g for g in gpus if key.lower() in g["name"].lower()]
    return hits[0] if len(hits) == 1 else None


def require_root():
    if os.geteuid() != 0:
        die("this subcommand must run as root (install the sudoers rule first)")


def watts_error(gpu, watts):
    """Return an error string if watts is not settable on this card."""
    lo, hi = gpu.get("min_w"), gpu.get("max_w")
    if lo is None or hi is None:
        return (f"GPU {gpu['index']}: this driver does not report a settable "
                "power range")
    if not (lo <= watts <= hi):
        return (f"GPU {gpu['index']}: {watts} W is outside the supported range "
                f"{lo:.0f}-{hi:.0f} W")
    return None


def apply_limit(gpu, watts):
    """Call nvidia-smi for one card; returns (ok, message)."""
    error = watts_error(gpu, watts)
    if error:
        return False, error
    try:
        p = subprocess.run(
            ["nvidia-smi", "-i", gpu["uuid"], "-pl", str(watts)],
            capture_output=True, text=True, timeout=20,
        )
    except (subprocess.SubprocessError, OSError) as e:
        return False, f"GPU {gpu['index']}: {e}"
    out = (p.stdout + p.stderr).strip()
    if p.returncode != 0:
        return False, f"GPU {gpu['index']}: {out[-300:] or 'nvidia-smi exited ' + str(p.returncode)}"
    return True, f"GPU {gpu['index']}: {watts} W"


def cmd_show(_args):
    conf = read_conf().get("gpus", {})
    gpus = query_gpus()
    for g in gpus:
        saved = conf.get(g["uuid"]) or {}
        g["target_w"] = saved.get("limit_w")
        g["saved"] = g["target_w"] is not None
        g["synced"] = (g["target_w"] is not None and g["limit_w"] is not None
                       and abs(g["target_w"] - g["limit_w"]) < 0.51)
    print(json.dumps({
        "installed": True,
        "conf": str(CONF),
        "updated": read_conf().get("updated"),
        "gpus": gpus,
    }, indent=2))


def cmd_set(args):
    require_root()
    if len(args) != 2:
        die("usage: nvidia-power set <gpu-index|uuid> <watts>")
    try:
        watts = int(float(args[1]))
    except ValueError:
        die(f"invalid wattage: {args[1]!r}")
    gpus = query_gpus()
    gpu = resolve(gpus, args[0])
    if not gpu:
        die(f"no GPU matches {args[0]!r}")
    ok, msg = apply_limit(gpu, watts)
    if not ok:
        print(msg, file=sys.stderr)
        return 1
    conf = read_conf()
    conf.setdefault("gpus", {})[gpu["uuid"]] = {
        "limit_w": watts, "name": gpu["name"],
    }
    write_conf(conf)
    print(f"{msg} (saved; re-applied at boot)")
    return 0


def cmd_reset(args):
    require_root()
    if len(args) != 1:
        die("usage: nvidia-power reset <gpu-index|uuid|all>")
    gpus = query_gpus()
    targets = gpus if args[0] == "all" else [resolve(gpus, args[0])]
    if not targets or targets[0] is None:
        die(f"no GPU matches {args[0]!r}")
    conf = read_conf()
    rc = 0
    for gpu in targets:
        default = gpu.get("default_w")
        if default is None:
            print(f"GPU {gpu['index']}: default limit unknown", file=sys.stderr)
            rc = 1
            continue
        ok, msg = apply_limit(gpu, int(round(default)))
        if not ok:
            print(msg, file=sys.stderr)
            rc = 1
            continue
        conf.get("gpus", {}).pop(gpu["uuid"], None)
        print(f"{msg} (default restored)")
    write_conf(conf)
    return rc


def cmd_snapshot(_args):
    require_root()
    gpus = query_gpus()
    conf = {"gpus": {}}
    for g in gpus:
        if g["limit_w"] is not None:
            conf["gpus"][g["uuid"]] = {"limit_w": int(round(g["limit_w"])),
                                       "name": g["name"]}
    write_conf(conf)
    print(f"persisted current limits for {len(conf['gpus'])} GPU(s)")
    return 0


def cmd_apply_saved(_args):
    require_root()
    conf = read_conf()
    entries = conf.get("gpus") or {}
    if not entries:
        print("no saved limits; nothing to apply")
        return 0
    gpus = query_gpus()
    by_uuid = {g["uuid"]: g for g in gpus}
    rc = 0
    for uuid, saved in entries.items():
        gpu = by_uuid.get(uuid)
        if not gpu:
            print(f"GPU {saved.get('name', uuid)} is not present; skipped", file=sys.stderr)
            continue
        watts = int(round(float(saved.get("limit_w", 0))))
        ok, msg = apply_limit(gpu, watts)
        print(msg)
        if not ok:
            rc = 1
    return rc


COMMANDS = {
    "show": cmd_show,
    "status": cmd_show,
    "set": cmd_set,
    "reset": cmd_reset,
    "snapshot": cmd_snapshot,
    "apply-saved": cmd_apply_saved,
}


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if len(argv) >= 2 else 2
    fn = COMMANDS.get(argv[1])
    if not fn:
        die(f"unknown command {argv[1]!r}; try --help")
    return fn(argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
