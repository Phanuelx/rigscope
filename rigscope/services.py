"""Systemd units, llama.cpp metrics and the generic model/harness actions.

Nothing here names a specific model or service: units come from rigscope.toml.
"""

import json
import os
import re
import signal
import subprocess
import time
import urllib.request
from pathlib import Path

from . import config, presets
from .util import read


def _http_json(url, timeout=1.5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def _svc(name):
    def run(*args):
        try:
            return subprocess.run(["systemctl", "--user", *args, name],
                                  capture_output=True, text=True, timeout=5).stdout.strip()
        except (subprocess.SubprocessError, OSError):
            return ""
    return {"active": run("is-active") == "active",
            "enabled": run("is-enabled") == "enabled"}


def preset_unit(name):
    return f"{config.PRESET_UNIT_PREFIX}{name}"


def active_preset():
    """Name of the running preset unit, or None."""
    prefix = config.PRESET_UNIT_PREFIX
    try:
        out = subprocess.run(
            ["systemctl", "--user", "list-units", f"{prefix}*.service",
             "--state=active", "--no-legend", "--plain"],
            capture_output=True, text=True, timeout=5).stdout
    except (subprocess.SubprocessError, OSError):
        return None
    for line in out.splitlines():
        parts = line.split()
        if not parts:
            continue
        unit = parts[0]
        if unit.startswith(prefix) and unit.endswith(".service"):
            return unit[len(prefix):-len(".service")]
    return None


def active_port():
    name = active_preset()
    if name:
        try:
            return int(presets.load_preset(name).get("port", config.DEFAULT_LLAMA_PORT))
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return config.DEFAULT_LLAMA_PORT


def server_log(name, lines=200):
    if not presets.valid_name(name or ""):
        return ""
    try:
        return subprocess.run(
            ["journalctl", "--user", "-u", f"{preset_unit(name)}.service",
             "-n", str(lines), "--no-pager", "-o", "cat"],
            capture_output=True, text=True, timeout=8).stdout[-12000:]
    except (subprocess.SubprocessError, OSError):
        return ""


def llm_info():
    preset = active_preset()
    base = f"http://{config.LLAMA_HOST}:{active_port()}"
    props = _http_json(f"{base}/props")
    ctx = model = None
    if props:
        ctx = props.get("default_generation_settings", {}).get("n_ctx")
        model = os.path.basename(props.get("model_path") or "") or None
    health = bool(props)

    metrics = {}
    try:
        with urllib.request.urlopen(f"{base}/metrics", timeout=1.5) as r:
            txt = r.read().decode()
    except Exception:
        txt = ""
    for key in ("tokens_predicted_total", "tokens_evaluated_total",
                "requests_processing", "requests_deferred"):
        m = re.search(rf"^llamacpp:{key}\s+([0-9.e+]+)$", txt, re.M)
        if m:
            metrics[key] = float(m.group(1))

    mode_val = None
    ctx_val = None
    if preset:
        try:
            cfg = presets.load_preset(preset)
            mode_val = cfg.get("mode")
            ctx_val = int(cfg.get("ctx"))
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    # No preset: fall back to Environment=MODE/CTX of the configured model unit.
    if (mode_val is None or ctx_val is None) and config.MODEL_UNIT:
        unit = read(config.UNIT_DIR / f"{config.MODEL_UNIT}.service")
        m = re.search(r"^Environment=MODE=(\w+)", unit, re.M)
        c = re.search(r"^Environment=CTX=(\d+)", unit, re.M)
        mode_val = mode_val or (m.group(1) if m else None)
        ctx_val = ctx_val or (int(c.group(1)) if c else None)

    return {
        "health": health, "ctx": ctx, "model": model, "metrics": metrics,
        "mode": mode_val, "unit_ctx": ctx_val, "preset": preset,
        "endpoint": base,
    }


def harness_url():
    """URL of the configured harness, including a journal-scraped login token."""
    if not config.HARNESS_UNIT:
        return f"{config.HARNESS_URL}/"
    try:
        out = subprocess.run(
            ["journalctl", "--user", "-u", f"{config.HARNESS_UNIT}.service",
             "--no-pager", "-n", "300"],
            capture_output=True, text=True, timeout=6).stdout
        pattern = re.escape(config.HARNESS_URL) + r"/\?token=[A-Za-z0-9_-]+"
        found = re.findall(pattern, out)
        if found:
            return found[-1]
    except (subprocess.SubprocessError, OSError):
        pass
    return f"{config.HARNESS_URL}/"


def _sh(cmd, timeout=240):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    out = (p.stdout + p.stderr).strip()
    if not out:
        out = "done" if p.returncode == 0 else f"exit code {p.returncode}"
    return p.returncode == 0, out[-600:]


def _svc_action(unit, verb):
    return _sh(["systemctl", "--user", verb, unit], timeout=60)


def _ctx(profile):
    if not config.CTX_SCRIPT.exists():
        return False, f"ctx script not found: {config.CTX_SCRIPT}"
    return _sh([str(config.CTX_SCRIPT), profile], timeout=240)


def model_action(verb):
    """start|stop|restart the running preset, else the configured fallback."""
    active = active_preset()
    if active:
        return _svc_action(f"{preset_unit(active)}.service", verb)

    if verb == "stop":
        if config.MODEL_UNIT:
            return _svc_action(f"{config.MODEL_UNIT}.service", "stop")
        return True, "nothing running"

    if config.DEFAULT_PRESET:
        return _svc_action(f"{preset_unit(config.DEFAULT_PRESET)}.service", "start")

    if config.MODEL_UNIT:
        return _svc_action(f"{config.MODEL_UNIT}.service", verb)

    return False, "no model.unit or model.default_preset configured"


def harness_action(verb):
    if not config.HARNESS_UNIT:
        return False, "harness.unit is not configured"
    return _svc_action(f"{config.HARNESS_UNIT}.service", verb)


def _running_ai_units():
    """Active user units that belong to the local AI stack (never the dashboard)."""
    try:
        out = subprocess.run(
            ["systemctl", "--user", "list-units", "--type=service", "--state=running",
             "--no-legend", "--plain", "--no-pager"],
            capture_output=True, text=True, timeout=6).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    units = []
    for line in out.splitlines():
        parts = line.split()
        if not parts or not parts[0].endswith(".service"):
            continue
        unit = parts[0]
        if unit in {f"{u}.service" for u in config.STOP_EXCLUDE_UNITS}:
            continue          # keep the dashboard (and this button) alive
        if unit.startswith(config.STOP_UNITS):
            units.append(unit)
    return units


def _ai_pids():
    """PIDs of AI processes not managed by systemd (matched by cmdline or cwd)."""
    skip = {os.getpid(), os.getppid()}
    hits = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid in skip:
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().replace(b"\x00", b" ").decode(errors="replace")
        except OSError:
            continue
        try:
            cwd = os.readlink(entry / "cwd")
        except OSError:
            cwd = ""
        hay = (cmd + " " + cwd).lower()
        if any(m in hay for m in config.STOP_MARKERS):
            hits.append((pid, cmd.strip()[:80] or cwd))
    return hits


def stop_all():
    """Stop every local AI unit and orphan process. The dashboard stays up."""
    stopped, failed = [], []
    for unit in _running_ai_units():
        ok, _ = _svc_action(unit, "stop")
        (stopped if ok else failed).append(unit[:-8])

    time.sleep(1.0)
    killed = []
    for pid, _cmd in _ai_pids():
        try:
            os.kill(pid, signal.SIGTERM)
            killed.append(pid)
        except OSError:
            pass
    time.sleep(1.4)
    for pid, _cmd in _ai_pids():
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass

    bits = []
    if stopped:
        bits.append("stopped " + ", ".join(stopped))
    if killed:
        bits.append(f"killed {len(killed)} orphan process(es)")
    if failed:
        bits.append("failed " + ", ".join(failed))
    if not bits:
        bits.append("nothing was running")
    return not failed, " · ".join(bits)


def _unit_state(unit):
    return _svc(unit) if unit else {"active": False, "enabled": False}


def services_state():
    return {
        "model": _unit_state(config.MODEL_UNIT),
        "harness": _unit_state(config.HARNESS_UNIT),
        "llm": {"active": bool(active_preset())},
    }
