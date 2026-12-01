#!/usr/bin/env python3
"""Local dashboard: PC/GPU stats + one-click control of the local LLM stack.

Stdlib only (no pip installs). Binds to 127.0.0.1 so it is never exposed to the
network. Actions are a fixed allowlist - there is no arbitrary command execution.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import llmcfg

HOME = Path.home()
RIGSCOPE_HOME = Path(os.environ.get("RIGSCOPE_HOME") or (HOME / "llm"))
UNIT_QWEN = HOME / ".config/systemd/user/qwen3.8.service"
CTX_SCRIPT = RIGSCOPE_HOME / "ctx.sh"
LLAMA = "http://127.0.0.1:8080"
DSH = "http://127.0.0.1:3080"
PORT = int(os.environ.get("PORT", "8090"))
POWER_HELPER = "/usr/local/sbin/nvidia-power"
POWER_CONF = Path("/etc/nvidia-power-limits.json")
ICON_DIR = RIGSCOPE_HOME / "static/icons"
FONT_DIR = RIGSCOPE_HOME / "static/fonts"
ICONS = {"gear", "chart-pie", "folder", "globe", "server", "laptop", "chat"}
BUILD = "18"

# ---------------------------------------------------------------- sampling ---
_prev = {}
_state_lock = threading.Lock()
_action = {"running": False, "label": "", "detail": "", "ok": None, "at": 0.0}
_gpu_hist = []          # rolling [[util, temp], ...] per GPU, sampled in the background
HIST_LEN = 48


def _read(path, default=""):
    try:
        return Path(path).read_text()
    except OSError:
        return default


def cpu_times():
    """Return {cpu_id: (idle, total)} from /proc/stat."""
    out = {}
    for line in _read("/proc/stat").splitlines():
        if not line.startswith("cpu"):
            continue
        parts = line.split()
        name = parts[0]
        vals = [int(x) for x in parts[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        out[name] = (idle, sum(vals))
    return out


def pct_from(prev, cur):
    if not prev:
        return None
    di = cur[0] - prev[0]
    dt = cur[1] - prev[1]
    if dt <= 0:
        return None
    return max(0.0, min(100.0, 100.0 * (1 - di / dt)))


def cpu_info():
    stat = cpu_times()
    with _state_lock:
        prev = _prev.get("cpu")
        _prev["cpu"] = stat
    per_core = []
    for i in range(64):
        key = f"cpu{i}"
        if key not in stat:
            break
        p = pct_from(prev.get(key) if prev else None, stat[key])
        per_core.append(round(p, 1) if p is not None else None)
    overall = pct_from(prev.get("cpu") if prev else None, stat.get("cpu"))

    freqs = []
    for i in range(len(per_core) or 16):
        f = _read(f"/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq").strip()
        if f:
            freqs.append(int(f) / 1000.0)
    load = _read("/proc/loadavg").split()[:3]
    temp = None
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        if _read(hw / "name").strip() != "coretemp":
            continue
        vals = []
        for t in hw.glob("temp*_input"):
            try:
                v = int(t.read_text().strip()) / 1000.0
                if 0 < v < 130:
                    vals.append(v)
            except (OSError, ValueError):
                pass
        if vals:
            temp = max(vals)
        break

    name = ""
    for line in _read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            name = line.split(":", 1)[1].strip()
            break
    return {
        "name": name,
        "cores": len(per_core),
        "usage": round(overall, 1) if overall is not None else None,
        "per_core": per_core,
        "freq_mhz": round(max(freqs), 0) if freqs else None,
        "temp_c": round(temp, 1) if temp else None,
        "load": load,
    }


def mem_info():
    info = {}
    for line in _read("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        info[k] = int(v.split()[0]) * 1024
    total = info.get("MemTotal", 0)
    avail = info.get("MemAvailable", 0)
    used = total - avail
    st = info.get("SwapTotal", 0)
    sf = info.get("SwapFree", 0)
    return {
        "total": total, "used": used, "available": avail,
        "percent": round(100 * used / total, 1) if total else 0,
        "swap_total": st, "swap_used": st - sf,
        "swap_percent": round(100 * (st - sf) / st, 1) if st else 0,
    }


def disk_info():
    du = shutil.disk_usage("/")
    stats = {}
    for line in _read("/proc/diskstats").splitlines():
        p = line.split()
        if len(p) > 13 and p[2] in ("sda", "nvme0n1"):
            stats[p[2]] = (int(p[5]) * 512, int(p[9]) * 512)  # sectors read/written
    net = {}
    for nic in Path("/sys/class/net").glob("*"):
        if nic.name == "lo":
            continue
        try:
            rx = int(_read(nic / "statistics/rx_bytes").strip() or 0)
            tx = int(_read(nic / "statistics/tx_bytes").strip() or 0)
            net[nic.name] = (rx, tx)
        except ValueError:
            pass
    now = time.time()
    with _state_lock:
        pdisk = _prev.get("disk")
        pnet = _prev.get("net")
        pt = _prev.get("net_t", now)
        _prev["disk"] = stats
        _prev["net"] = net
        _prev["net_t"] = now
    # only the loudest interface
    rx_bps = tx_bps = 0.0
    iface = ""
    if pnet and net and now > pt:
        best = 0.0
        for k, (rx, tx) in net.items():
            if k not in pnet:
                continue
            drx = (rx - pnet[k][0]) / (now - pt)
            dtx = (tx - pnet[k][1]) / (now - pt)
            if drx + dtx > best:
                best = drx + dtx
                rx_bps, tx_bps, iface = drx, dtx, k
    rd = wr = 0.0
    if pdisk and stats:
        for k, (r, w) in stats.items():
            if k in pdisk:
                rd += max(0, r - pdisk[k][0])
                wr += max(0, w - pdisk[k][1])
    return {
        "total": du.total, "used": du.used, "free": du.free,
        "percent": round(100 * du.used / du.total, 1),
        "read_bps": rd, "write_bps": wr,
        "rx_bps": rx_bps, "tx_bps": tx_bps, "iface": iface,
    }


def _num(s):
    s = s.strip()
    if not s or s in ("N/A", "[N/A]", "[Not Supported]"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


GPU_FIELDS = ("index,uuid,name,utilization.gpu,memory.used,memory.total,temperature.gpu,"
              "power.draw,power.limit,power.default_limit,power.min_limit,power.max_limit,"
              "fan.speed,clocks.sm,clocks.mem")

_saved_cache = {"at": 0.0, "gpus": {}}


def _saved_limits():
    """Persisted per-GPU watt caps, keyed by UUID (cheap; cached ~5 s)."""
    now = time.time()
    if now - _saved_cache["at"] < 5:
        return _saved_cache["gpus"]
    try:
        data = json.loads(POWER_CONF.read_text())
        gpus = data.get("gpus") if isinstance(data, dict) else {}
        gpus = gpus if isinstance(gpus, dict) else {}
    except (OSError, json.JSONDecodeError):
        gpus = {}
    _saved_cache.update(at=now, gpus=gpus)
    return gpus


def gpu_info():
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-gpu={GPU_FIELDS}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    saved = _saved_limits()
    gpus = []
    for line in out.strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 15:
            continue
        used, total = _num(p[4]), _num(p[5])
        uuid = p[1]
        target = (saved.get(uuid) or {}).get("limit_w")
        gpus.append({
            "index": int(_num(p[0]) or 0),
            "uuid": uuid,
            "name": p[2],
            "util": _num(p[3]),
            "mem_used": used, "mem_total": total,
            "mem_percent": round(100 * used / total, 1) if used and total else None,
            "temp_c": _num(p[6]),
            "power_w": _num(p[7]),
            "power_limit": _num(p[8]),
            "power_default": _num(p[9]),
            "power_min": _num(p[10]),
            "power_max": _num(p[11]),
            "target_w": target,
            "saved": target is not None,
            "fan": _num(p[12]),
            "clock_sm": _num(p[13]),
            "clock_mem": _num(p[14]),
        })
    return gpus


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
    return {"active": run("is-active") == "active", "enabled": run("is-enabled") == "enabled"}


def active_preset():
    """Name of the running llm@ preset, or None."""
    try:
        out = subprocess.run(
            ["systemctl", "--user", "list-units", "llm@*.service",
             "--state=active", "--no-legend", "--plain"],
            capture_output=True, text=True, timeout=5).stdout
    except (subprocess.SubprocessError, OSError):
        return None
    for line in out.splitlines():
        parts = line.split()
        if not parts:
            continue
        unit = parts[0]
        if unit.startswith("llm@") and unit.endswith(".service"):
            return unit[4:-8]
    return None


def active_port():
    name = active_preset()
    if name:
        try:
            return int(llmcfg.load_preset(name).get("port", 8080))
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return 8080


def _proc_name(pid):
    try:
        name = Path(f"/proc/{pid}/comm").read_text().strip()
        return name or pid
    except OSError:
        return pid


def gpu_conflicts(min_mb=1024):
    """Processes using meaningful VRAM that are not our llama-server."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,used_memory",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    busy = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 2:
            continue
        pid, mem = parts
        try:
            mb = int(mem)
        except ValueError:
            continue
        if mb < min_mb:
            continue
        name = _proc_name(pid)
        if "llama-server" in name:
            continue
        busy.append({"pid": pid, "process": name, "mem_mb": str(mb)})
    return busy


def server_log(name, lines=200):
    if not llmcfg.valid_name(name or ""):
        return ""
    try:
        return subprocess.run(
            ["journalctl", "--user", "-u", f"llm@{name}.service", "-n", str(lines),
             "--no-pager", "-o", "cat"],
            capture_output=True, text=True, timeout=8).stdout[-12000:]
    except (subprocess.SubprocessError, OSError):
        return ""


def llm_info():
    preset = active_preset()
    base = f"http://127.0.0.1:{active_port()}"
    props = _http_json(f"{base}/props")
    ctx = model = None
    if props:
        ctx = props.get("default_generation_settings", {}).get("n_ctx")
        model = os.path.basename(props.get("model_path") or "") or None
    health = bool(props)
    metrics = {}
    txt = ""
    try:
        with urllib.request.urlopen(f"{base}/metrics", timeout=1.5) as r:
            txt = r.read().decode()
    except Exception:
        pass
    for key in ("tokens_predicted_total", "tokens_evaluated_total",
                "requests_processing", "requests_deferred"):
        m = re.search(rf"^llamacpp:{key}\s+([0-9.e+]+)$", txt, re.M)
        if m:
            metrics[key] = float(m.group(1))
    mode_val = None
    ctx_val = None
    if preset:
        try:
            cfg = llmcfg.load_preset(preset)
            mode_val = cfg.get("mode")
            ctx_val = int(cfg.get("ctx"))
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    if mode_val is None or ctx_val is None:
        unit = _read(UNIT_QWEN)
        m = re.search(r"^Environment=MODE=(\w+)", unit, re.M)
        c = re.search(r"^Environment=CTX=(\d+)", unit, re.M)
        mode_val = mode_val or (m.group(1) if m else None)
        ctx_val = ctx_val or (int(c.group(1)) if c else None)
    return {
        "health": health, "ctx": ctx, "model": model, "metrics": metrics,
        "mode": mode_val, "unit_ctx": ctx_val, "preset": preset,
    }


def dsh_url():
    try:
        out = subprocess.run(["journalctl", "--user", "-u", "dsh-web", "--no-pager", "-n", "300"],
                             capture_output=True, text=True, timeout=6).stdout
        found = re.findall(r"http://127\.0\.0\.1:3080/\?token=[A-Za-z0-9_-]+", out)
        if found:
            return found[-1]
    except (subprocess.SubprocessError, OSError):
        pass
    return f"{DSH}/"


def stats():
    up = _read("/proc/uptime").split()
    gpus = gpu_info()
    with _state_lock:
        hist = [list(h) for h in _gpu_hist]
    return {
        "time": time.time(),
        "host": os.uname().nodename,
        "uptime": float(up[0]) if up else 0,
        "cpu": cpu_info(),
        "mem": mem_info(),
        "disk": disk_info(),
        "gpus": gpus,
        "gpu_hist": hist,
        "power_installed": os.path.exists(POWER_HELPER),
        "llm": llm_info(),
        "services": {"qwen3.8": _svc("qwen3.8"), "dsh-web": _svc("dsh-web"),
                     "llm": {"active": bool(active_preset())}},
        "action": dict(_action),
    }


def _sample_gpus():
    """Keep a rolling GPU history so the traces are populated on page load."""
    while True:
        try:
            gpus = gpu_info()
            with _state_lock:
                while len(_gpu_hist) < len(gpus):
                    _gpu_hist.append([])
                for i, g in enumerate(gpus):
                    _gpu_hist[i].append([g.get("util") or 0.0, g.get("temp_c") or 0.0])
                    if len(_gpu_hist[i]) > HIST_LEN:
                        del _gpu_hist[i][0]
        except Exception:
            pass
        time.sleep(5)


# ----------------------------------------------------------------- actions ---
def _sh(cmd, timeout=240):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    out = (p.stdout + p.stderr).strip()
    if not out:
        out = "done" if p.returncode == 0 else f"exit code {p.returncode}"
    return p.returncode == 0, out[-600:]


def _svc_action(unit, verb):
    return _sh(["systemctl", "--user", verb, unit], timeout=60)


def _ctx(profile):
    return _sh([str(CTX_SCRIPT), profile], timeout=240)


AI_UNIT_PREFIXES = ("llm@", "comfyui", "qwen", "dsh-web", "ollama", "vllm")
AI_MARKERS = ("llama-server", "llama.cpp", "comfyui", "vllm", "ollama",
              "sd-webui", "stable-diffusion", "text-generation-inference", "kobold")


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
        if unit == "llm-dashboard.service":
            continue          # keep the dashboard (and this button) alive
        if unit.startswith(AI_UNIT_PREFIXES):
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
        if any(m in hay for m in AI_MARKERS):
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


def power_apply(limits=None, reset=None):
    """Change GPU watt caps through the root helper + narrow sudoers rule."""
    if not os.path.exists(POWER_HELPER):
        return False, ("power control is not installed — run:\n"
                       f"sudo {RIGSCOPE_HOME}/install-power-control.sh")

    jobs = []
    for gpu in (reset or []):
        jobs.append([POWER_HELPER, "reset", str(gpu)])
    for gpu, watts in (limits or {}).items():
        try:
            w = int(round(float(watts)))
        except (TypeError, ValueError):
            return False, f"invalid wattage for GPU {gpu}: {watts!r}"
        jobs.append([POWER_HELPER, "set", str(gpu), str(w)])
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
            detail += f"\nrun: sudo {RIGSCOPE_HOME}/install-power-control.sh"
        return False, detail
    return True, " · ".join(done)[-600:]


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


def icon_svg(name):
    if name not in ICONS:
        return ""
    try:
        return (ICON_DIR / f"{name}.svg").read_text().strip()
    except OSError:
        return ""


def render_page():
    page = PAGE.replace("{{rigscope_home}}", str(RIGSCOPE_HOME))
    for name in ICONS:
        page = page.replace("{{icon:%s}}" % name, icon_svg(name))
    return page


# --------------------------------------------------------------------- http ---
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        raw = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        url = urlparse(self.path)
        path, q = url.path, parse_qs(url.query)
        if path == "/":
            self._send(200, render_page(), "text/html; charset=utf-8")
        elif path == "/api/build":
            self._send(200, json.dumps({"build": BUILD}))
        elif path == "/api/stats":
            self._send(200, json.dumps(stats()))
        elif path == "/api/models":
            self._send(200, json.dumps({
                "models": llmcfg.scan_models(),
                "mmproj": llmcfg.find_mmproj(),
                "modes": llmcfg.MODES,
                "spec_types": llmcfg.SPEC_TYPES,
                "cache_types": llmcfg.CACHE_TYPES,
                "reasoning": llmcfg.REASONING,
            }))
        elif path == "/api/presets":
            self._send(200, json.dumps({
                "presets": llmcfg.list_presets(),
                "active": active_preset(),
            }))
        elif path == "/api/preset":
            name = (q.get("name") or [""])[0]
            try:
                self._send(200, json.dumps(llmcfg.load_preset(name)))
            except (ValueError, OSError, json.JSONDecodeError) as e:
                self._send(404, json.dumps({"error": str(e)}))
        elif path == "/api/logs":
            name = (q.get("name") or [active_preset() or ""])[0]
            self._send(200, json.dumps({"log": server_log(name)}))
        elif path == "/api/active":
            self._send(200, json.dumps({
                "preset": active_preset(), "port": active_port(),
                "conflicts": gpu_conflicts(),
            }))
        elif path == "/api/power":
            self._send(200, json.dumps({
                "installed": os.path.exists(POWER_HELPER),
                "gpus": gpu_info(),
            }))
        elif path.startswith("/fonts/"):
            f = FONT_DIR / os.path.basename(path)
            if f.suffix == ".woff2" and f.is_file():
                self._send(200, f.read_bytes(), "font/woff2")
            else:
                self._send(404, json.dumps({"error": "not found"}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def _launch(self, body):
        cfg = body.get("cfg")
        name = body.get("name") or (cfg or {}).get("name") or ""
        try:
            if cfg:
                llmcfg.save_preset(cfg)
            if not llmcfg.valid_name(name):
                raise ValueError("bad preset name")
            llmcfg.load_preset(name)
        except (ValueError, OSError, json.JSONDecodeError) as e:
            self._send(400, json.dumps({"ok": False, "detail": str(e)}))
            return
        busy = gpu_conflicts()
        if busy and not body.get("force"):
            self._send(409, json.dumps({
                "ok": False, "detail": "VRAM is in use by another process",
                "conflicts": busy}))
            return
        current = active_preset()
        if current and current != name:
            _svc_action(f"llm@{current}", "stop")
        verb = "restart" if current == name else "start"
        ok, detail = _svc_action(f"llm@{name}", verb)
        self._send(200 if ok else 500,
                   json.dumps({"ok": ok, "detail": detail, "preset": name}))

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send(400, json.dumps({"ok": False, "detail": "bad json"}))
            return

        if path == "/api/preset":
            try:
                self._send(200, json.dumps({"ok": True,
                                            "preset": llmcfg.save_preset(body)}))
            except ValueError as e:
                self._send(400, json.dumps({"ok": False, "detail": str(e)}))
            return

        if path == "/api/launch":
            self._launch(body)
            return

        if path == "/api/stop":
            name = body.get("name") or active_preset()
            if not llmcfg.valid_name(name or ""):
                self._send(400, json.dumps({"ok": False, "detail": "no preset running"}))
                return
            ok, detail = _svc_action(f"llm@{name}", "stop")
            self._send(200 if ok else 500, json.dumps({"ok": ok, "detail": detail}))
            return

        if path == "/api/power":
            limits = body.get("limits") or {}
            reset = body.get("reset") or []
            if not isinstance(limits, dict) or not isinstance(reset, (list, tuple)):
                self._send(400, json.dumps({"ok": False,
                                            "detail": "bad power request"}))
                return
            ok, detail = power_apply(limits, reset)
            self._send(200 if ok else 500,
                       json.dumps({"ok": ok, "detail": detail,
                                   "gpus": gpu_info()}))
            return

        if path != "/api/action":
            self._send(404, json.dumps({"error": "not found"}))
            return
        key = body.get("action")
        if key == "dsh_url":
            self._send(200, json.dumps({"ok": True, "url": dsh_url()}))
            return
        if key not in ACTIONS:
            self._send(400, json.dumps({"ok": False, "detail": "unknown action"}))
            return
        ok, detail = run_action(key)
        self._send(200 if ok else 409, json.dumps({"ok": ok, "detail": detail}))


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Local inference rig</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='4' fill='%23000000'/%3E%3Ccircle cx='16' cy='16' r='9' fill='none' stroke='%23ffb340' stroke-width='1.5'/%3E%3Ccircle cx='16' cy='16' r='2.2' fill='%23ece9e2'/%3E%3C/svg%3E">
<style>
@font-face{font-family:'Silkscreen';src:url('/fonts/silkscreen-latin-400-normal.woff2') format('woff2');
  font-weight:400;font-style:normal;font-display:swap}
@font-face{font-family:'JetBrains Mono';src:url('/fonts/jetbrains-mono-latin-wght-normal.woff2') format('woff2');
  font-weight:100 800;font-style:normal;font-display:swap}
@font-face{font-family:'Inter';src:url('/fonts/inter-latin-wght-normal.woff2') format('woff2');
  font-weight:100 900;font-style:normal;font-display:swap}
:root{
  color-scheme:dark;
  --ink:#000000; --panel:#060606; --panel2:#0a0a0a;
  --rule:#242424; --rule2:#1c1c1c; --rule3:#161616;
  --tx:#ece9e2; --dim:#a5a29b; --dim2:#7d7a74;
  --signal:#ffb340; --accent:#ffd88f; --thermal:#ece9e2; --fault:#e05252;
  --display:'Silkscreen','DejaVu Sans Mono',monospace;
  --body:'Inter','DejaVu Sans',sans-serif;
  --mono:'JetBrains Mono','DejaVu Sans Mono',monospace;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:var(--ink);color:var(--tx);font-family:var(--body);font-size:13.5px;line-height:1.45;
  -webkit-font-smoothing:antialiased}
a{color:inherit}

body::after{display:none}

/* ---------- masthead ---------- */
.masthead{display:flex;align-items:center;justify-content:space-between;gap:20px;
  padding:11px 26px;border-bottom:1px solid var(--rule);position:sticky;top:0;z-index:6;
  background:#000000}
.brand{display:flex;align-items:center;gap:11px}
.brand svg{display:block}
.brand-text{display:flex;flex-direction:column;line-height:1.2}
.brand-text h1{margin:0;font-family:var(--display);font-size:17px;font-weight:400;letter-spacing:.2px}
.brand-text span{font-family:var(--display);font-size:10px;color:var(--dim2);letter-spacing:.13em;
  text-transform:uppercase}
.statusline{display:flex;align-items:center;gap:12px;font-family:var(--display);font-size:12px;
  color:var(--dim)}
.state{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--rule2);
  border-radius:99px;padding:2px 10px 2px 9px;background:#0d0d0d;font-size:11.5px}
.pill{font-family:var(--display);font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;
  padding:2px 9px;border-radius:99px;border:1px solid #3a3a3a;color:var(--dim);background:#0d0d0d}
.pill.on{color:#ffd88f;border-color:#5a4520;background:#171207}
.dot{width:6px;height:6px;border-radius:99px;background:var(--dim2);display:inline-block}
.dot.up{background:var(--signal);box-shadow:0 0 0 3px #ffb34020}
.dot.down{background:var(--fault);box-shadow:0 0 0 3px #e0525218}
.gen{display:none;align-items:center;gap:8px;color:var(--thermal);font-family:var(--display)}
.gen.on{display:inline-flex}
.gen .wave{width:22px;height:10px;display:block}
.gen .wave path{stroke:var(--thermal);stroke-width:1.4;fill:none;
  stroke-dasharray:3 3;animation:flow 1s linear infinite}
@keyframes flow{to{stroke-dashoffset:-6}}

/* ---------- layout ---------- */
main{padding:22px 26px 96px;max-width:1560px;margin:0 auto;display:flex;flex-direction:column;gap:16px}

/* ---------- section labels ---------- */
.sect{display:flex;align-items:center;gap:14px;margin:6px 0 -2px}
.sect span{font-family:var(--display);font-size:10px;letter-spacing:.22em;text-transform:uppercase;
  color:var(--dim2);white-space:nowrap}
.sect i{flex:1;height:1px;background:linear-gradient(90deg,var(--rule),transparent 85%)}

/* ---------- hero: the two cards ---------- */
.stage{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.gpu{border:1px solid var(--rule);background:linear-gradient(180deg,#0b0b0b,var(--panel2));
  position:relative;overflow:hidden;display:flex;flex-direction:column}
.gpu::before{content:"";position:absolute;inset:0;pointer-events:none;
  box-shadow:inset 0 0 90px var(--glow,transparent);transition:box-shadow .9s ease}
.gpu::after{content:"";position:absolute;top:0;left:0;right:0;height:2px;pointer-events:none;
  background:linear-gradient(90deg,var(--signal),var(--accent));opacity:.45}
.gpu-head{display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:10px 15px;border-bottom:1px solid var(--rule2)}
.gpu-head .name{display:flex;align-items:center;gap:8px;min-width:0;
  font-family:var(--display);font-size:14.5px;letter-spacing:.2px}
.gpu-head .name em{font-style:normal;font-family:var(--mono);font-size:10.5px;line-height:16px;
  color:var(--dim);background:#141414;border:1px solid var(--rule);border-radius:3px;padding:0 5px}
.gpu-head .name .m{font-family:var(--mono);font-size:10.5px;color:var(--dim2);white-space:nowrap}
.gpu-head .state{font-family:var(--display);font-size:12px;color:var(--dim)}
.gpu-main{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);align-items:center;
  flex:1}
.gpu-art{padding:6px 4px 6px 14px;min-width:0}
.gpu-side{padding:10px 14px 10px 4px;min-width:0;border-left:1px solid var(--rule2)}
@keyframes fan-spin{to{transform:rotate(360deg)}}
.figures{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--rule2)}
.fig{padding:9px 11px 10px;border-right:1px solid var(--rule2);border-bottom:1px solid var(--rule2)}
.fig:nth-child(2n){border-right:0}
.fig:nth-child(n+3){border-bottom:0}
.fig b{display:block;font-family:var(--mono);font-size:20px;font-weight:400;letter-spacing:-.5px;
  font-variant-numeric:tabular-nums;line-height:1.15}
.fig b s{text-decoration:none;font-size:10.5px;color:var(--dim2);margin-left:2px;letter-spacing:0}
.fig>span{display:block;font-family:var(--display);font-size:10.5px;color:var(--dim);margin-top:1px}
.trace{padding:9px 0 0}
.trace svg{width:100%;height:60px;display:block}
.trace .legend{display:flex;align-items:center;gap:14px;font-family:var(--display);font-size:10.5px;
  color:var(--dim2);margin:0 0 4px}
.trace .legend i{display:inline-block;width:12px;height:2px;vertical-align:middle;margin-right:5px}
.trace .legend em{margin-left:auto;font-style:normal;font-family:var(--mono);font-size:10px}
.badge{font-family:var(--display);font-size:11px;color:var(--dim);white-space:nowrap;
  border:1px solid var(--rule);border-radius:99px;padding:1px 8px;background:#0d0d0d}
.badge.work{color:var(--signal);border-color:#5a4520;background:#171207}
.badge.hot{color:var(--fault);border-color:#4a2a2a;background:#140d0d}
.badge.quiet{color:var(--dim2)}

/* ---------- metric strip ---------- */
.strip{display:grid;grid-template-columns:1.16fr 1fr 1fr 1fr;border:1px solid var(--rule);
  background:var(--panel2)}
.cell{padding:14px 16px 15px;border-right:1px solid var(--rule2);min-width:0;
  position:relative;overflow:hidden}
.cell>*{position:relative;z-index:1}
.wm{position:absolute!important;z-index:0!important;top:6px;right:4px;width:60px;height:60px;
  color:var(--signal);opacity:.17;pointer-events:none;transition:opacity .3s}
.wm svg{width:100%;height:100%;display:block}
.wm svg [stroke]{stroke-width:1.1}
.cell:hover .wm{opacity:.30}
.cell:last-child{border-right:0}
.cell h2{margin:0 0 9px;font-family:var(--display);font-size:12px;font-weight:400;
  color:var(--dim);letter-spacing:.04em;text-transform:uppercase}
.readout{display:flex;align-items:baseline;gap:5px}
.readout b{font-family:var(--mono);font-size:25px;font-weight:400;letter-spacing:-.8px;
  font-variant-numeric:tabular-nums;line-height:1}
.readout s{text-decoration:none;font-family:var(--mono);font-size:11.5px;color:var(--dim2)}
.sub{display:flex;justify-content:space-between;gap:10px;min-width:0;font-family:var(--display);
  font-size:11px;color:var(--dim);margin-top:8px}
.sub span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.meter{height:3px;background:#101010;margin-top:8px;position:relative;overflow:hidden}
.meter i{position:absolute;left:0;top:0;bottom:0;background:var(--signal);width:0;
  transition:width .45s cubic-bezier(.2,.7,.3,1),background .4s}
.meter.amber i{background:var(--thermal)}
.meter::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:linear-gradient(90deg,transparent 49.6%,#000000 49.6%,#000000 50.4%,transparent 50.4%)}
.spectrum{display:grid;grid-template-columns:repeat(16,1fr);gap:3px;height:40px;align-items:end;
  margin-top:10px}
.spectrum i{background:var(--signal);opacity:.45;border-radius:1px;height:4%;
  transition:height .4s cubic-bezier(.2,.7,.3,1),opacity .4s}
.spectrum i.hi{opacity:.85}

/* ---------- isometric icons (Nucleo, nucleoapp.com) ---------- */
.ico{display:inline-block;width:20px;height:20px;vertical-align:-5px;margin-right:7px;
  color:#ffd88f;opacity:1}
.ico svg{width:100%;height:100%;display:block}
.ico svg [stroke]{stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.ico.dim{color:var(--dim);opacity:.95}

/* ---------- runtime console ---------- */
.console{border:1px solid var(--rule);background:var(--panel2)}
.console-head{display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:10px 16px;border-bottom:1px solid var(--rule2)}
.console-head h2{margin:0;font-family:var(--display);font-size:12px;font-weight:400;color:var(--dim);
  letter-spacing:.04em;text-transform:uppercase}
.console-body{display:grid;grid-template-columns:.92fr 1.08fr}
.rt{padding:11px 16px 13px;border-right:1px solid var(--rule2);min-width:0}
.rt-row{display:flex;align-items:baseline;justify-content:space-between;gap:14px;
  padding:5px 0;border-bottom:1px solid var(--rule3);font-family:var(--display);font-size:12px}
.rt-row:last-of-type{border-bottom:0}
.rt-row>span{color:var(--dim);white-space:nowrap}
.rt-row b{font-family:var(--mono);font-size:12px;font-weight:400;text-align:right;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.rt-ep{display:flex;align-items:center;gap:8px;min-width:0}
.rt-ep a{color:var(--signal);text-decoration:none;border-bottom:1px solid #5a4520}
.rt-ep a:hover{border-bottom-color:var(--signal)}
.ctl{padding:9px 16px 11px;display:flex;flex-direction:column;gap:1px}
.ctl-row{display:flex;align-items:center;justify-content:space-between;gap:16px;
  padding:6px 0;border-bottom:1px solid var(--rule3)}
.ctl-row:last-child{border-bottom:0}
.ctl-row>span{font-family:var(--display);font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;
  color:var(--dim2);white-space:nowrap}
.btns{display:flex;flex-wrap:wrap;gap:6px;justify-content:flex-end}

/* ---------- buttons ---------- */
button{font-family:var(--display);font-size:12.5px;height:29px;padding:0 11px;border-radius:3px;
  border:1px solid var(--rule);background:#121212;color:var(--tx);cursor:pointer;
  display:inline-flex;align-items:center;justify-content:center;gap:6px;
  transition:background .15s,border-color .15s,color .15s}
button:hover:not(:disabled){background:#171717;border-color:#333333}
button:active:not(:disabled){background:#0f0f0f}
button:focus-visible{outline:2px solid var(--signal);outline-offset:2px}
button:disabled{opacity:.38;cursor:not-allowed}
button.go{color:#ffd88f;border-color:#5a4520;background:#1f1708}
button.go:hover:not(:disabled){background:#2a2010;border-color:#8a6a2a}
button.primary{background:var(--signal);border-color:var(--signal);color:#080808;font-weight:600}
button.primary:hover:not(:disabled){background:#ffc966;border-color:#ffc966}
button.stop{color:#f09090;border-color:#4a2a2a;background:#160e0e}
button.stop:hover:not(:disabled){background:#221212;border-color:#6b3333}
button.sel{border-color:#8a6a2a;color:#ffd88f;background:#2a2010}
button.danger{background:#b8383f;border-color:#b8383f;color:#fff;font-weight:600}
button.danger:hover:not(:disabled){background:#d1444b;border-color:#d1444b}
.ctl-row.danger-row{border-top:1px solid #3a2222;margin-top:3px}
button.mini{height:22px;font-size:10.5px;padding:0 7px;color:var(--dim)}
.pl{align-items:center}
.plf{display:inline-flex;align-items:center;gap:5px;font-family:var(--display);font-size:11px;
  color:var(--dim);white-space:nowrap}
.plf input{width:62px;height:29px;padding:0 6px;font-family:var(--mono);font-size:12px;
  color:var(--tx);background:#0f0f0f;border:1px solid var(--rule);border-radius:3px;
  text-align:right;transition:border-color .15s,box-shadow .15s}
.plf input:focus{outline:0;border-color:#8a6a2a;box-shadow:0 0 0 3px #ffb34022}
.plf input.unsaved{border-color:#8a6a2a;color:#f0c27a}
.plf em{font-style:normal;color:var(--dim2);font-size:10.5px}
.pl-note{margin:0 0 2px;min-height:0;max-height:44px}
.note{font-family:var(--display);font-size:12px;color:var(--dim);min-height:16px;
  margin-top:10px;white-space:pre-wrap;word-break:break-word;max-height:76px;overflow:auto}
.note.ok{color:var(--signal)}
.note.bad{color:var(--fault)}

/* ---------- model manager ---------- */
.manager{display:grid;grid-template-columns:1.12fr .88fr;border:1px solid var(--rule);
  background:var(--panel2);align-items:start}
.manager>div{padding:14px 16px 16px}
.manager>div+div{border-left:1px solid var(--rule2)}
.manager h2{margin:0 0 10px;font-family:var(--display);font-size:12px;font-weight:400;
  color:var(--dim);letter-spacing:.04em;text-transform:uppercase}
.formgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px 12px}
.fhead{grid-column:1/-1;margin-top:4px;padding-top:9px;border-top:1px solid var(--rule3);
  font-family:var(--display);font-size:10px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--dim2)}
.fhead:first-child{margin-top:0;padding-top:0;border-top:0}
.formgrid label{display:flex;flex-direction:column;gap:3px;font-family:var(--display);
  font-size:11px;color:var(--dim)}
.formgrid input,.formgrid select{font-family:var(--mono);font-size:12px;height:30px;padding:0 7px;
  border:1px solid var(--rule);background:#0f0f0f;color:var(--tx);border-radius:3px;width:100%;
  transition:border-color .15s,box-shadow .15s}
.formgrid input:focus,.formgrid select:focus{outline:0;border-color:#8a6a2a;
  box-shadow:0 0 0 3px #ffb34022}
.formgrid .wide{grid-column:1/-1}
.chk{display:flex;flex-direction:row;align-items:center;gap:7px;grid-column:1/-1;
  font-family:var(--display);font-size:11.5px;color:var(--dim)}
.chk input{width:auto;height:auto}
.actions{justify-content:flex-start;margin-top:14px}
.logside{position:sticky;top:70px}
.log{margin:0;font-family:var(--mono);font-size:11px;line-height:1.5;color:#b3aea4;
  background:#000000;border:1px solid var(--rule2);padding:10px 12px;border-radius:3px;
  height:min(560px,calc(100vh - 260px));min-height:320px;overflow:auto;
  white-space:pre-wrap;word-break:break-word}
.log.empty{display:flex;align-items:center;justify-content:center;border-style:dashed;
  color:var(--dim2);font-family:var(--display);font-size:12px}

footer{position:fixed;bottom:0;left:0;right:0;display:flex;justify-content:space-between;
  gap:16px;padding:8px 26px;background:#000000;border-top:1px solid var(--rule);
  font-family:var(--display);font-size:11.5px;color:var(--dim2)}

@keyframes rise{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:none}}
.stage,.strip,.console,.manager{animation:rise .55s cubic-bezier(.2,.7,.3,1) both}
.strip{animation-delay:.07s}
.console{animation-delay:.13s}
.manager{animation-delay:.19s}

@media (max-width:1080px){
  .stage{grid-template-columns:1fr}
  .strip{grid-template-columns:1fr 1fr}
  .strip .cell:nth-child(2n){border-right:0}
  .strip .cell:nth-child(-n+2){border-bottom:1px solid var(--rule2)}
  .console-body{grid-template-columns:1fr}
  .rt{border-right:0;border-bottom:1px solid var(--rule2)}
  .manager{grid-template-columns:1fr}
  .manager>div+div{border-left:0;border-top:1px solid var(--rule2)}
  .logside{position:static}
  .log{height:320px}
}
@media (max-width:640px){
  main{padding:16px 14px 90px}
  .masthead{padding:11px 14px;gap:12px}
  .brand-text span{display:none}
  .strip{grid-template-columns:1fr}
  .strip .cell{border-right:0;border-bottom:1px solid var(--rule2)}
  .strip .cell:last-child{border-bottom:0}
  .gpu-main{grid-template-columns:1fr}
  .gpu-side{border-left:0;border-top:1px solid var(--rule2);padding:10px 14px}
  .formgrid{grid-template-columns:1fr}
  .ctl-row{flex-direction:column;align-items:flex-start;gap:8px}
  .btns{justify-content:flex-start}
  .statusline{gap:10px;font-size:11px}
}
@media (prefers-reduced-motion:reduce){
  .blades,.gen .wave path{animation:none!important}
  .stage,.strip,.console,.manager{animation:none}
  .meter i,.spectrum i{transition:none}
}

/* ---------- isometric rig ---------- */
.masthead button{font-size:11.5px;padding:4px 9px;font-family:var(--display)}
.gpu-art svg.iso{width:100%;max-width:400px;height:auto;display:block;margin:0 auto;
  overflow:hidden;filter:drop-shadow(0 12px 20px rgba(0,0,0,.6))}
.iso .scene{animation:iso-float 7s ease-in-out infinite}
.iso .blades{transform-box:fill-box;transform-origin:center;
  animation:fan-spin var(--dur,1.8s) linear infinite}
.iso .blades.paused{animation-play-state:paused}
.iso .ledbar{animation:led-breathe 2.6s ease-in-out infinite}
.iso .pled{animation:led-blink 1.7s steps(2,end) infinite}
.iso .part{animation:air-rise 3.4s linear infinite}
.iso .haze{animation:heat 4.6s ease-in-out infinite}
.iso .flow{stroke-dasharray:5 8;animation:dash-flow 1.3s linear infinite}
.iso .rim{animation:rim-pulse 3.2s ease-in-out infinite}
body.nofx .iso *{animation:none!important}
@keyframes iso-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}
@keyframes air-rise{0%{transform:translateY(0);opacity:0}18%{opacity:.75}
  100%{transform:translateY(-30px);opacity:0}}
@keyframes heat{0%,100%{transform:translateY(0) scaleY(1)}50%{transform:translateY(-7px) scaleY(1.2)}}
@keyframes dash-flow{to{stroke-dashoffset:-26}}
@keyframes rim-pulse{0%,100%{opacity:.28}50%{opacity:.6}}
/* ---------- form controls: themed selects (no native white menu) ---------- */
select,.formgrid select{
  -webkit-appearance:none;appearance:none;
  background-color:#0f0f0f;color:var(--tx);
  background-image:url("data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23a5a29b' stroke-width='1.5'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right 9px center;background-size:10px 6px;
  padding-right:28px;cursor:pointer;
}
select:hover{background-color:#141414}
select:focus{outline:0;border-color:#8a6a2a;box-shadow:0 0 0 3px rgba(255,179,64,.14)}
select option,select optgroup{background-color:#0f0f0f;color:var(--tx)}
select option:checked{background-color:#2a2010;color:#ffd88f}
input[type=checkbox]{-webkit-appearance:none;appearance:none;width:15px;height:15px;
  border:1px solid #3a3a3a;background:#0f0f0f;border-radius:3px;display:inline-grid;
  place-content:center;margin:0;vertical-align:middle;cursor:pointer}
input[type=checkbox]:hover{border-color:#5a4520}
input[type=checkbox]:checked{background:#ffb340;border-color:#ffb340}
input[type=checkbox]:checked::after{content:"";width:8px;height:4px;
  border-left:2px solid #080808;border-bottom:2px solid #080808;
  transform:rotate(-45deg) translate(0,-1px)}
::-webkit-scrollbar{width:10px;height:10px}
::-webkit-scrollbar-track{background:#0a0a0a}
::-webkit-scrollbar-thumb{background:#2a2a2a;border:2px solid #0a0a0a;border-radius:6px}
::-webkit-scrollbar-thumb:hover{background:#3a3a3a}
</style></head>
<body>
<header class="masthead">
  <div class="brand">
    <svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="8.4" fill="none" stroke="#ffb340" stroke-width="1.4"/>
      <circle cx="12" cy="12" r="2.1" fill="#ece9e2"/>
      <path d="M12 3.6v3M12 17.4v3M3.6 12h3M17.4 12h3" stroke="#ffb340" stroke-width="1.4"/>
    </svg>
    <div class="brand-text">
      <h1>Local inference rig</h1>
      <span>2&times; RTX 3060 &middot; 24 GB &middot; i5-14400F</span>
    </div>
  </div>
  <div class="statusline">
    <span class="state" id="s-model"><i class="dot"></i><span>model</span></span>
    <span class="state" id="s-dsh"><i class="dot"></i><span>dsh</span></span>
    <span class="gen" id="s-gen">
      <svg class="wave" viewBox="0 0 22 10" aria-hidden="true"><path d="M0 5h4l2-4 3 8 3-6 2 2h4"/></svg>
      generating
    </span>
    <span id="s-uptime" style="font-family:var(--mono);font-size:11.5px"></span>
    <button id="fx-toggle" title="Toggle animations">FX on</button>
  </div>
</header>

<main>
  <div class="sect"><span>Live</span><i></i></div>

  <section class="stage" aria-label="Graphics cards">
    <article class="gpu" id="gpu0"></article>
    <article class="gpu" id="gpu1"></article>
  </section>

  <section class="strip" aria-label="System">
    <div class="cell">
      <span class="wm" aria-hidden="true">{{icon:gear}}</span>
      <h2><span class="ico">{{icon:gear}}</span>Processor</h2>
      <div class="readout"><b id="cpu-util">--</b><s>%</s></div>
      <div class="meter"><i id="cpu-bar"></i></div>
      <div class="sub"><span id="cpu-name">--</span><span id="cpu-temp">--</span></div>
      <div class="spectrum" id="spectrum" aria-hidden="true"></div>
      <div class="sub"><span id="cpu-load">--</span><span id="cpu-freq"></span></div>
    </div>
    <div class="cell">
      <span class="wm" aria-hidden="true">{{icon:chart-pie}}</span>
      <h2><span class="ico">{{icon:chart-pie}}</span>Memory</h2>
      <div class="readout"><b id="mem-pct">--</b><s>%</s></div>
      <div class="meter amber"><i id="mem-bar"></i></div>
      <div class="sub"><span id="mem-used">--</span><span id="mem-avail">--</span></div>
      <div class="sub" style="margin-top:12px"><span>Swap</span><span id="swap-txt">--</span></div>
      <div class="meter"><i id="swap-bar"></i></div>
    </div>
    <div class="cell">
      <span class="wm" aria-hidden="true">{{icon:folder}}</span>
      <h2><span class="ico">{{icon:folder}}</span>Storage</h2>
      <div class="readout"><b id="disk-pct">--</b><s>% used</s></div>
      <div class="meter"><i id="disk-bar"></i></div>
      <div class="sub"><span id="disk-free">--</span><span id="disk-io">--</span></div>
      <div class="sub" style="margin-top:12px"><span>Swap used</span><span id="swap-note">--</span></div>
    </div>
    <div class="cell">
      <span class="wm" aria-hidden="true">{{icon:globe}}</span>
      <h2><span class="ico">{{icon:globe}}</span>Network</h2>
      <div class="readout"><b id="net-down">--</b><s>down</s></div>
      <div class="sub"><span id="net-if">--</span><span id="net-up">--</span></div>
      <div class="sub" style="margin-top:12px"><span>In flight</span><span id="net-req">--</span></div>
    </div>
  </section>

  <div class="sect"><span>Control</span><i></i></div>

  <section class="console" aria-label="Runtime and controls">
    <div class="console-head">
      <h2><span class="ico dim">{{icon:server}}</span>Runtime</h2>
      <span class="pill" id="m-state">offline</span>
    </div>
    <div class="console-body">
      <div class="rt">
        <div class="rt-row"><span>Weights</span><b id="m-name">--</b></div>
        <div class="rt-row"><span>Mode</span><b id="m-mode">--</b></div>
        <div class="rt-row"><span>Context</span><b id="m-ctx2">--</b></div>
        <div class="rt-row"><span>Endpoint</span><b class="rt-ep">
          <a href="http://127.0.0.1:8080/" target="_blank" rel="noopener">127.0.0.1:8080</a>
          <button class="mini" id="copy-ep" type="button" title="Copy endpoint URL">copy</button>
        </b></div>
        <div class="note" id="action-out" role="status" aria-live="polite"></div>
      </div>
      <div class="ctl">
        <div class="ctl-row"><span>Inference</span><div class="btns">
          <button class="primary" data-a="model_start">Start</button>
          <button data-a="model_restart">Restart</button>
          <button class="stop" data-a="model_stop">Stop</button>
        </div></div>
        <div class="ctl-row"><span>Context</span><div class="btns">
          <button data-a="ctx_fast" id="btn-fast">Fast, 32K</button>
          <button data-a="ctx_long" id="btn-long">Long, 131K</button>
        </div></div>
        <div class="ctl-row"><span>Harness</span><div class="btns">
          <button data-a="dsh_start">Start dsh</button>
          <button data-a="dsh_restart">Restart</button>
          <button class="stop" data-a="dsh_stop">Stop</button>
          <button data-a="open_dsh">Open dsh</button>
          <button data-a="open_llama">llama.cpp</button>
        </div></div>
        <div class="ctl-row"><span>GPU power</span><div class="btns pl" id="pl-box">
          <label class="plf">GPU 0<input id="pl-0" type="number" inputmode="numeric" step="5"><em>W</em></label>
          <label class="plf">GPU 1<input id="pl-1" type="number" inputmode="numeric" step="5"><em>W</em></label>
          <button class="go" id="pl-apply" type="button">Apply</button>
          <button id="pl-reset" type="button" title="Restore each card's factory power limit">Default</button>
        </div></div>
        <div class="note pl-note" id="pl-note" role="status" aria-live="polite"></div>
        <div class="ctl-row danger-row"><span>All services</span><div class="btns">
          <button class="danger" data-a="stop_all"
            title="Stop ComfyUI, llama.cpp, the model server and the harness">Stop all</button>
        </div></div>
      </div>
    </div>
  </section>

  <div class="sect"><span>Configuration</span><i></i></div>

  <section class="manager" aria-label="Model manager">
    <div>
      <h2><span class="ico dim">{{icon:laptop}}</span>Model manager</h2>
      <div class="formgrid">
        <div class="fhead">Model</div>
        <label class="wide">Installed weights<select id="pm-model"></select></label>
        <label>Preset<select id="pm-preset"><option value="">&mdash; new &mdash;</option></select></label>
        <label>Preset name<input id="pm-name" placeholder="qwen3.8-27b"></label>
        <label>Alias<input id="pm-alias" placeholder="qwen3.8-27b"></label>
        <label>Port<input id="pm-port" type="number" value="8080"></label>

        <div class="fhead">Runtime</div>
        <label>Context<input id="pm-ctx" type="number" value="32768"></label>
        <label>Mode<select id="pm-mode"></select></label>
        <label>GPU layers<input id="pm-ngl" value="all"></label>
        <label>Tensor split<input id="pm-tsplit" value="0.40,0.60"></label>
        <label>Fit target (MiB)<input id="pm-fit" type="number" value="512"></label>
        <label>Threads<input id="pm-threads" type="number" value="10"></label>

        <div class="fhead">Cache &amp; speculation</div>
        <label>KV cache K<select id="pm-ck"></select></label>
        <label>KV cache V<select id="pm-cv"></select></label>
        <label>Speculative<select id="pm-spec"></select></label>
        <label>Spec n-max<input id="pm-specn" type="number" value="2"></label>
        <label>Parallel<input id="pm-par" type="number" value="1"></label>
        <label>Reasoning<select id="pm-reason"></select></label>

        <div class="fhead">Vision</div>
        <label class="wide">Multimodal projector<select id="pm-mmproj"></select></label>
        <label class="chk wide"><input type="checkbox" id="pm-force">
          Start anyway if another process holds VRAM</label>
      </div>
      <div class="btns actions">
        <button class="primary" id="pm-launch">Launch</button>
        <button id="pm-save">Save preset</button>
        <button class="stop" id="pm-stop">Stop</button>
      </div>
      <div class="note" id="pm-note" role="status" aria-live="polite"></div>
    </div>
    <div class="logside">
      <h2><span class="ico dim">{{icon:chat}}</span>Server log</h2>
      <pre class="log empty" id="pm-log">waiting for output&hellip;</pre>
    </div>
  </section>
</main>

<footer>
  <span id="f-left">--</span>
  <span>isometric icons by <a href="https://nucleoapp.com/svg-isometric-icons" target="_blank" rel="noopener">Nucleo</a> &middot; build 18 &middot; polling every 2 s</span>
</footer>

<script>
const $=id=>document.getElementById(id);
const fmtB=b=>{if(b==null)return"--";const u=["B","KB","MB","GB","TB"];let i=0;
  while(b>=1024&&i<u.length-1){b/=1024;i++}return b.toFixed(i?1:0)+" "+u[i]};
const fmtR=b=>{if(b==null)return"--";const k=b*8;return k>=1e9?(k/1e9).toFixed(1)+" Gb/s"
  :k>=1e6?(k/1e6).toFixed(1)+" Mb/s":(k/1e3).toFixed(0)+" kb/s"};
const set=(id,v)=>{const e=$(id);if(e)e.textContent=v};

/* ---------- GPU illustration ---------- */
function gpuISO(slot){
  const U=0.866, V=0.5, ox=190, oy=58;
  const P=(x,y,z=0)=>[ox+(x-y)*U, oy+(x+y)*V-z];
  const f=n=>n.toFixed(1);
  const pt=a=>{const q=P(a[0],a[1],a[2]||0);return f(q[0])+","+f(q[1])};
  const poly=(pts,attr)=>`<polygon points="${pts.map(pt).join(" ")}" ${attr}/>`;
  const L=(a,b,attr)=>{const p=P(a[0],a[1],a[2]||0),q=P(b[0],b[1],b[2]||0);
    return `<line x1="${f(p[0])}" y1="${f(p[1])}" x2="${f(q[0])}" y2="${f(q[1])}" ${attr}/>`};

  const W=188, D=94, H=24, C=7;
  const cham=(x0,y0,x1,y1,c)=>[
    [x0+c,y0],[x1-c,y0],[x1,y0+c],[x1,y1-c],[x1-c,y1],[x0+c,y1],[x0,y1-c],[x0,y0+c]];

  const fan=(cx,cy,r)=>{
    const c=P(cx,cy,H+3);
    const blades=Array.from({length:11},(_,i)=>`
      <g transform="rotate(${f(i*360/11)})">
        <path d="M2.6 -5.6 C10.6 -7.4 20.2 -14.8 24.8 -25 C25.9 -27.7 22.4 -29.2 19 -27.4
                 C10.2 -22.6 3.6 -14.8 1.4 -7.4 Z"
          fill="url(#bl-${slot})" stroke="#070b0f" stroke-width=".4"/>
        <path d="M3.4 -7.2 C10.4 -9.4 17.6 -15.4 21.6 -24"
          fill="none" stroke="url(#bs-${slot})" stroke-width=".6" opacity=".45"/>
      </g>`).join("");
    return `<g transform="translate(${f(c[0])},${f(c[1])}) scale(1,0.5774)">
      <circle r="${(r+4).toFixed(1)}" fill="#05090d"/>
      <circle r="${(r+4).toFixed(1)}" fill="none" stroke="#312e28" stroke-width="1.1"/>
      <circle r="${(r+2.6).toFixed(1)}" fill="none" stroke="url(#ring-${slot})" stroke-width="1.6"/>
      <circle r="${r}" fill="#080808"/>
      <circle r="${r}" fill="none" stroke="#000" stroke-width="7" opacity=".7"/>
      <g class="blades">${blades}
        <circle r="8.8" fill="url(#hub-${slot})" stroke="#534e45" stroke-width=".8"/>
        <circle r="8.8" fill="none" stroke="#000" stroke-width=".5" opacity=".55"/>
        <circle r="3.2" fill="#0d0c0b"/>
        <circle r="3.2" fill="none" stroke="#756e61" stroke-width=".5"/>
      </g>
      ${[45,135,225,315].map(a=>{
        const rad=a*Math.PI/180, sx=Math.cos(rad)*(r+1.8), sy=Math.sin(rad)*(r+1.8);
        return `<circle cx="${f(sx)}" cy="${f(sy)}" r="1.5" fill="#131210"
          stroke="#59544a" stroke-width=".55"/>`;
      }).join("")}
      <circle r="${r}" fill="none" stroke="#afa591" stroke-width=".55" opacity=".22"/>
    </g>`;
  };

  const grid=[];
  for(let x=-28;x<=W+28;x+=28) grid.push(L([x,-28,0],[x,D+28,0],'stroke="#1a1916" stroke-width=".7"'));
  for(let y=-28;y<=D+28;y+=28) grid.push(L([-28,y,0],[W+28,y,0],'stroke="#1a1916" stroke-width=".7"'));

  const fins=[];
  for(let x=26;x<=W-16;x+=6.4){
    fins.push(L([x,D,H-4],[x,D,5],'stroke="#080808" stroke-width="2.3"'));
    fins.push(L([x+1.1,D,H-5],[x+1.1,D,6],'stroke="#47433b" stroke-width=".6" opacity=".45"'));
  }

  const screws=[[13,13],[W-13,13],[13,D-13],[W-13,D-13]].map(([x,y])=>{
    const c=P(x,y,H+1);
    return `<g transform="translate(${f(c[0])},${f(c[1])}) scale(1,0.5774)">
      <circle r="2.7" fill="#131210" stroke="#59544a" stroke-width=".7"/>
      <line x1="-1.5" y1="0" x2="1.5" y2="0" stroke="#686256" stroke-width=".7"/>
    </g>`;
  }).join("");

  const connX=W-62, connY=13;
  const connector=`
    ${poly([[connX,connY,H],[connX+34,connY,H],[connX+34,connY+15,H],[connX,connY+15,H]],
      'fill="#151411" stroke="#433f38" stroke-width=".8"')}
    ${poly([[connX,connY,H+5],[connX+34,connY,H+5],[connX+34,connY+15,H+5],[connX,connY+15,H+5]],
      'fill="url(#cn-'+slot+')"')}
    ${poly([[connX,connY+15,H],[connX+34,connY+15,H],[connX+34,connY+15,H+5],[connX,connY+15,H+5]],
      'fill="#0b0a09"')}
    ${Array.from({length:8},(_,i)=>{
      const x=connX+4+i*3.7;
      return L([x,connY+2,H+5.2],[x,connY+13,H+5.2],'stroke="#04070b" stroke-width="1.6"');
    }).join("")}`;

  const ledPts=[[9,D-1,H+1.2],[W-9,D-1,H+1.2],[W-9,D+1.4,H+1.2],[9,D+1.4,H+1.2]];

  const particles=(x,y,n)=>Array.from({length:n},(_,i)=>{
    const q=P(x+((i%3)-1)*10, y+(Math.floor(i/3)-0.5)*8, H+9);
    return `<circle class="part" cx="${f(q[0])}" cy="${f(q[1])}" r="1.1"
      fill="#ffb340" opacity="0" style="animation-delay:${(i*0.29).toFixed(2)}s"/>`;
  }).join("");

  const haze=Array.from({length:3},(_,i)=>{
    const q=P(44+i*54, D-26, H+11);
    return `<ellipse class="haze" cx="${f(q[0])}" cy="${f(q[1])}" rx="22" ry="6"
      fill="#ece9e2" filter="url(#hz-${slot})" opacity="0"
      style="animation-delay:${(i*0.7).toFixed(1)}s"/>`;
  }).join("");

  const leds=[0,1,2].map(i=>{
    const q=P(W+6, 30+i*14, 11);
    return `<circle class="pled" cx="${f(q[0])}" cy="${f(q[1])}" r="1.4" fill="#ffb340"
      style="animation-delay:${(i*0.45).toFixed(1)}s"/>`;
  }).join("");

  return `<svg class="iso" viewBox="90 22 290 190" role="img"
      aria-label="Isometric graphics card, fans and lighting driven by live load">
    <defs>
      <linearGradient id="top-${slot}" x1="0" y1="0" x2=".75" y2="1">
        <stop offset="0" stop-color="#6a6458"/><stop offset=".22" stop-color="#444038"/>
        <stop offset=".55" stop-color="#2c2924"/><stop offset=".82" stop-color="#1c1b18"/>
        <stop offset="1" stop-color="#141311"/></linearGradient>
      <linearGradient id="plate-${slot}" x1="0" y1="0" x2=".6" y2="1">
        <stop offset="0" stop-color="#2f2c27"/><stop offset=".5" stop-color="#1d1c18"/>
        <stop offset="1" stop-color="#0b0b0b"/></linearGradient>
      <linearGradient id="sf-${slot}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#262420"/><stop offset=".45" stop-color="#151411"/>
        <stop offset="1" stop-color="#05090d"/></linearGradient>
      <linearGradient id="sr-${slot}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#1f1d1a"/><stop offset=".5" stop-color="#11100e"/>
        <stop offset="1" stop-color="#040709"/></linearGradient>
      <linearGradient id="sheen-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#f3f0e9" stop-opacity=".16"/>
        <stop offset=".35" stop-color="#f3f0e9" stop-opacity=".04"/>
        <stop offset=".6" stop-color="#000" stop-opacity="0"/>
        <stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>
      <linearGradient id="bl-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#534e45"/><stop offset=".55" stop-color="#272521"/>
        <stop offset="1" stop-color="#0b0b0b"/></linearGradient>
      <linearGradient id="bs-${slot}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#b3aea4" stop-opacity=".75"/>
        <stop offset="1" stop-color="#b3aea4" stop-opacity="0"/></linearGradient>
      <linearGradient id="ring-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#c9bea7"/><stop offset=".45" stop-color="#7d7668"/>
        <stop offset="1" stop-color="#48443c"/></linearGradient>
      <radialGradient id="hub-${slot}" cx=".35" cy=".3">
        <stop offset="0" stop-color="#5c574d"/><stop offset=".6" stop-color="#2a2823"/>
        <stop offset="1" stop-color="#0b0b0b"/></radialGradient>
      <linearGradient id="br-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#4e4941"/><stop offset=".5" stop-color="#26231f"/>
        <stop offset="1" stop-color="#0f0f0f"/></linearGradient>
      <linearGradient id="cn-${slot}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#35322c"/><stop offset="1" stop-color="#0d0d0d"/></linearGradient>
      <linearGradient id="pcb-${slot}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#0b1712"/><stop offset=".5" stop-color="#07100c"/>
        <stop offset="1" stop-color="#040a08"/></linearGradient>
      <linearGradient id="led-${slot}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#ffb340"/><stop offset=".45" stop-color="#ffd88f"/>
        <stop offset="1" stop-color="#ffb340"/></linearGradient>
      <radialGradient id="sh-${slot}">
        <stop offset="0" stop-color="#000" stop-opacity=".72"/>
        <stop offset=".65" stop-color="#000" stop-opacity=".28"/>
        <stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
      <radialGradient id="glow-${slot}">
        <stop offset="0" stop-color="var(--glowc,#ffb340)" stop-opacity=".5"/>
        <stop offset="1" stop-color="var(--glowc,#ffb340)" stop-opacity="0"/></radialGradient>
      <filter id="hz-${slot}" x="-60%" y="-60%" width="220%" height="220%">
        <feGaussianBlur stdDeviation="3.2"/></filter>
      <filter id="soft-${slot}" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="5"/></filter>
      <pattern id="brush-${slot}" width="6" height="6" patternUnits="userSpaceOnUse"
        patternTransform="rotate(28)">
        <line x1="0" y1="0" x2="0" y2="6" stroke="#bdb29d" stroke-width=".45" opacity=".35"/>
      </pattern>
    </defs>

    <g class="scene">
      <polygon points="${[[-30,-30],[W+30,-30],[W+30,D+30],[-30,D+30]].map(pt).join(" ")}"
        fill="#0d0c0b" stroke="#1e1c19"/>
      <g>${grid.join("")}</g>

      <ellipse cx="${f(P(W/2+6,D/2+14,-8)[0])}" cy="${f(P(W/2+6,D/2+14,-8)[1])}"
        rx="152" ry="54" fill="url(#sh-${slot})"/>
      <polygon points="${[[4,4,0],[W-4,4,0],[W-4,D-4,0],[4,D-4,0]].map(pt).join(" ")}"
        fill="#080808" opacity=".7" filter="url(#soft-${slot})"/>
      <ellipse class="rim" cx="${f(P(W/2,D/2,-4)[0])}" cy="${f(P(W/2,D/2,-4)[1])}"
        rx="126" ry="50" fill="url(#glow-${slot})" opacity=".3"/>

      ${poly([[-4,-4,0],[W+4,-4,0],[W+4,D+4,0],[-4,D+4,0]],
        'fill="url(#pcb-'+slot+')" stroke="#08120d" stroke-width=".6"')}
      ${poly([[-4,D+4,0],[W+4,D+4,0],[W+4,D+4,4],[-4,D+4,4]],'fill="#060f0b"')}
      ${poly([[W+4,-4,0],[W+4,D+4,0],[W+4,D+4,4],[W+4,-4,4]],'fill="#050c09"')}

      ${poly([[0,D,4],[W,D,4],[W,D,H],[0,D,H]],'fill="url(#sf-'+slot+')"')}
      ${poly([[W,0,4],[W,D,4],[W,D,H],[W,0,H]],'fill="url(#sr-'+slot+')"')}
      ${fins.join("")}

      ${poly([[W+2,7,0],[W+2,7,H+8],[W+2,D-7,H+8],[W+2,D-7,0]],'fill="url(#br-'+slot+')" stroke="#5b564c" stroke-width=".6"')}
      ${[0,1,2].map(k=>poly([[W+2,20+k*16,H-1],[W+2,20+k*16,7],[W+2,30+k*16,7],[W+2,30+k*16,H-1]],'fill="#04080b"')).join("")}
      ${poly([[W+2,7,H+8],[W+2,D-7,H+8],[W+3.6,D-9,H+8],[W+3.6,9,H+8]],'fill="#6c665a" opacity=".55"')}

      ${poly(cham(0,0,W,D,C).map(([x,y])=>[x,y,H]),
        'fill="url(#top-'+slot+')" stroke="#777163" stroke-width=".8"')}
      ${poly(cham(0,0,W,D,C).map(([x,y])=>[x,y,H]),'fill="url(#brush-'+slot+')" opacity=".5"')}
      ${poly(cham(0,0,W,D,C).map(([x,y])=>[x,y,H]),'fill="url(#sheen-'+slot+')" opacity=".9"')}

      ${poly(cham(8,8,W-8,D-8,6).map(([x,y])=>[x,y,H+0.8]),
        'fill="url(#plate-'+slot+')" stroke="#4f4a41" stroke-width=".7"')}
      ${poly(cham(8,8,W-8,D-8,6).map(([x,y])=>[x,y,H+0.8]),
        'fill="url(#brush-'+slot+')" opacity=".35"')}

      ${fan(W*0.30,D*0.5,31)}
      ${fan(W*0.70,D*0.5,31)}

      ${connector}
      ${screws}

      <polygon class="ledbar" points="${ledPts.map(pt).join(" ")}" fill="url(#led-${slot})"
        opacity=".55" stroke="#0b0b0b" stroke-width=".4"/>
      ${leds}
      ${particles(W*0.30,D*0.5,5)}
      ${particles(W*0.70,D*0.5,5)}
      ${haze}
    </g>
  </svg>`;
}

function gpuCard(g,slot,hist){
  const el=$(slot); if(!el) return;
  if(!g){el.innerHTML='<div class="gpu-head"><span class="name">Not detected</span></div>';return}
  el.classList.add("gpu");
  if(el.dataset.built!=="1"){
    el.dataset.built="1";
    el.innerHTML=`
      <div class="gpu-head">
        <span class="name"><em>${g.index}</em>${g.name.replace("NVIDIA GeForce ","")}<span class="m">${g.mem_total?Math.round(g.mem_total/1024)+" GB":""}</span></span>
        <span class="badge" id="${slot}-badge">--</span>
      </div>
      <div class="gpu-main">
        <div class="gpu-art">${gpuISO(slot)}</div>
        <div class="gpu-side">
          <div class="figures">
            <div class="fig"><b><span id="${slot}-util">0</span><s>%</s></b><span>load</span></div>
            <div class="fig"><b><span id="${slot}-temp">--</span><s>&deg;C</s></b><span>core temp</span></div>
            <div class="fig"><b><span id="${slot}-fan">--</span><s>%</s></b><span>fan</span></div>
            <div class="fig"><b><span id="${slot}-pw">--</span><s>W</s></b><span>of <span id="${slot}-cap">--</span> W</span></div>
          </div>
          <div class="trace">
            <div class="legend">
              <span><i style="background:#ffb340"></i>load</span>
              <span><i style="background:#ece9e2"></i>temp</span>
              <em id="${slot}-peak">peak 0%</em>
            </div>
            <svg viewBox="0 0 240 56" preserveAspectRatio="none" aria-hidden="true">
              <g stroke="#111a22" stroke-width="1">
                <line x1="0" y1="14" x2="240" y2="14"/><line x1="0" y1="28" x2="240" y2="28"/>
                <line x1="0" y1="42" x2="240" y2="42"/>
                <line x1="60" y1="0" x2="60" y2="56" stroke="#1a1a1a"/>
                <line x1="120" y1="0" x2="120" y2="56" stroke="#1a1a1a"/>
                <line x1="180" y1="0" x2="180" y2="56" stroke="#1a1a1a"/>
              </g>
              <path id="${slot}-area" fill="#ffb340" fill-opacity=".14" d=""/>
              <polyline id="${slot}-uline" fill="none" stroke="#ffb340" stroke-width="1.2"
                vector-effect="non-scaling-stroke"/>
              <polyline id="${slot}-tline" fill="none" stroke="#ece9e2" stroke-width="1.2"
                vector-effect="non-scaling-stroke" stroke-dasharray="3 3"/>
              <circle id="${slot}-udot" r="2.2" fill="#ffb340"/>
              <circle id="${slot}-tdot" r="2.2" fill="#ece9e2"/>
            </svg>
          </div>
        </div>
      </div>`;
  }

  const util=g.util??0, temp=g.temp_c??30;
  const h=(hist&&hist.length>1?hist:Array(48).fill([util,temp]));
  const n=h.length, W=240, H=56, SLOTS=48;
  const xs=i=>n>1?Math.min(W-2,Math.max(2,i/(n-1)*W)):W;  // stretch to full width as history grows
  const yU=v=>H-v/100*H;
  const yT=t=>H-Math.max(0,Math.min(1,(t-25)/(95-25)))*H;
  const up=h.map((d,i)=>`${xs(i).toFixed(1)},${yU(d[0]).toFixed(1)}`).join(" ");
  const tp=h.map((d,i)=>`${xs(i).toFixed(1)},${yT(d[1]).toFixed(1)}`).join(" ");
  $(slot+"-uline").setAttribute("points",up);
  $(slot+"-tline").setAttribute("points",tp);
  $(slot+"-area").setAttribute("d",
    `M${xs(0).toFixed(1)},${H} L${up.replace(/ /g," L")} L${W},${H} Z`);
  set(slot+"-peak","peak "+Math.round(Math.max(...h.map(d=>d[0])))+"%");
  const lastX=W;
  $(slot+"-udot").setAttribute("cx",lastX); $(slot+"-udot").setAttribute("cy",yU(h[n-1][0]));
  $(slot+"-tdot").setAttribute("cx",lastX); $(slot+"-tdot").setAttribute("cy",yT(h[n-1][1]));

  set(slot+"-util",Math.round(util));
  set(slot+"-temp",g.temp_c??"--");
  set(slot+"-fan",g.fan??"--");
  set(slot+"-pw",g.power_w!=null?g.power_w.toFixed(0):"--");
  set(slot+"-cap",g.power_limit??"--");

  const fan=g.fan??0, spinVal=Math.max(fan,util>20?util:0), spinning=spinVal>0;
  el.querySelectorAll(".blades").forEach(b=>
    b.classList.toggle("paused",!spinning));
  el.style.setProperty("--dur",(2.6-Math.min(100,spinVal)/75).toFixed(2)+"s");
  el.querySelectorAll(".ledbar").forEach(n=>
    n.setAttribute("opacity",(0.22+util/100*0.78).toFixed(2)));
  el.querySelectorAll(".rim").forEach(n=>
    n.setAttribute("opacity",(0.18+util/100*0.62).toFixed(2)));
  const heat=Math.max(0,Math.min(1,(temp-48)/42));
  el.querySelectorAll(".haze").forEach(n=>
    n.setAttribute("opacity",(0.04+heat*0.30).toFixed(2)));
  const t=g.temp_c??0;
  const rgb=t>=80?"232,92,92":t>=68?"240,160,60":"90,169,255";
  el.style.setProperty("--glow",`rgba(${rgb},${(0.05+util/100*0.30).toFixed(3)})`);
  const bd=$(slot+"-badge");
  if(fan===0&&util<8){bd.className="badge quiet";bd.textContent="fan stop"}
  else if(util>80){bd.className="badge hot";bd.textContent="full load"}
  else if(util>20){bd.className="badge work";bd.textContent="working"}
  else{bd.className="badge";bd.textContent="idle"}
}

/* ---------- system ---------- */
function spectrum(per){
  const el=$("spectrum");
  if(el.children.length!==per.length)
    el.innerHTML=per.map(()=>"<i></i>").join("");
  per.forEach((p,i)=>{const c=el.children[i];if(!c)return;
    const v=Math.max(3,p||0);
    c.style.height=v+"%";
    c.classList.toggle("hi",v>55);
  });
}

function toastAction(a){
  const n=$("action-out");
  n.className="note "+(a.ok?"ok":"bad");
  n.textContent=(a.ok?"":"Failed. ")+a.detail;
}

const FKEY="rig.fx";
function fxOn(){ try{return localStorage.getItem(FKEY)!=="0"}catch(e){return true} }
function applyFx(on){
  document.body.classList.toggle("nofx",!on);
  const b=$("fx-toggle");
  if(b){b.textContent=on?"FX on":"FX off";b.title="Animations: "+(on?"on":"off")}
  try{localStorage.setItem(FKEY,on?"1":"0")}catch(e){}
}
applyFx(fxOn());
$("fx-toggle").addEventListener("click",()=>
  applyFx(document.body.classList.contains("nofx")));

$("copy-ep").addEventListener("click",async()=>{
  const b=$("copy-ep");
  try{await navigator.clipboard.writeText("http://127.0.0.1:8080/");
    b.textContent="copied";setTimeout(()=>{b.textContent="copy"},1200);
  }catch(e){b.textContent="n/a"}
});

const BUILD="18";
async function buildWatch(){
  try{
    const r=await fetch("/api/build",{cache:"no-store"});
    const b=await r.json();
    if(String(b.build)!==BUILD) location.reload();
  }catch(e){}
}
setInterval(buildWatch,15000);

/* ---------- GPU power caps ---------- */
const PL={busy:false,gpus:[],installed:null};
function plMsg(kind,text){
  const n=$("pl-note"); if(!n)return;
  n.className="note pl-note"+(kind===true?" ok":kind===false?" bad":"");
  n.textContent=text;
}
function plFill(gpus,installed){
  PL.gpus=gpus||[];
  const first=PL.installed!==installed; PL.installed=!!installed;
  PL.gpus.forEach(g=>{
    const i=$("pl-"+g.index); if(!i)return;
    if(g.power_min!=null)i.min=Math.round(g.power_min);
    if(g.power_max!=null)i.max=Math.round(g.power_max);
    i.step=5;
    i.title=`${g.power_min??"?"}-${g.power_max??"?"} W supported · factory ${g.power_default??"?"} W`;
    if(document.activeElement!==i){
      const v=g.target_w!=null?g.target_w:g.power_limit;
      i.value=v!=null?Math.round(v):"";
    }
    i.classList.toggle("unsaved",
      g.target_w!=null&&g.power_limit!=null&&Math.abs(g.target_w-g.power_limit)>0.5);
  });
  $("pl-apply").disabled=!installed; $("pl-reset").disabled=!installed;
  if(!installed){
    plMsg(false,"Power control isn't installed - run: sudo {{rigscope_home}}/install-power-control.sh");
  }else if(first){
    plMsg(null,"Saved automatically; re-applied on every boot.");
  }
}
async function plSend(payload){
  if(PL.busy)return;
  PL.busy=true; plMsg(null,"applying...");
  try{
    const r=await (await fetch("/api/power",{method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify(payload)})).json();
    plMsg(!!r.ok,r.ok?("Applied · "+r.detail):(r.detail||"failed"));
    if(r.gpus)plFill(r.gpus,true);
  }catch(e){plMsg(false,"request failed")}
  PL.busy=false;
}
$("pl-apply").addEventListener("click",()=>{
  const limits={};
  document.querySelectorAll("#pl-box input").forEach(i=>{
    const v=i.value.trim(); if(v!=="")limits[i.id.slice(3)]=Number(v);
  });
  if(!Object.keys(limits).length)return plMsg(false,"enter a wattage first");
  plSend({limits});
});
$("pl-reset").addEventListener("click",()=>{
  if(!confirm("Restore the factory power limits?\n\nThis can raise power draw and temperatures."))return;
  plSend({reset:PL.gpus.map(g=>g.index)});
});

async function tick(){
  let s; try{ s=await (await fetch("/api/stats")).json() }catch(e){ return }
  // header
  const up=$("s-model"), dp=$("s-dsh");
  const llmUp=(s.services.llm&&s.services.llm.active)||s.services["qwen3.8"].active;
  up.querySelector(".dot").className="dot "+(llmUp?"up":"down");
  up.querySelector("span").textContent="model "+(llmUp?"up":"down");
  dp.querySelector(".dot").className="dot "+(s.services["dsh-web"].active?"up":"down");
  dp.querySelector("span").textContent="dsh "+(s.services["dsh-web"].active?"up":"down");
  const d=Math.floor(s.uptime);
  set("s-uptime",`up ${Math.floor(d/86400)}d ${Math.floor(d%86400/3600)}h ${Math.floor(d%3600/60)}m`);
  const busy=(s.llm.metrics?.requests_processing||0)>0;
  $("s-gen").className="gen"+(busy?" on":"");
  // gpus
  const gh=s.gpu_hist||[];
  gpuCard(s.gpus[0],"gpu0",gh[0]); gpuCard(s.gpus[1],"gpu1",gh[1]);
  plFill(s.gpus||[],!!s.power_installed);
  // cpu
  set("cpu-util",s.cpu.usage??"--");
  $("cpu-bar").style.width=(s.cpu.usage||0)+"%";
  set("cpu-name",s.cpu.name.replace("Intel(R) Core(TM) ",""));
  set("cpu-temp",s.cpu.temp_c!=null?s.cpu.temp_c+" °C":"--");
  set("cpu-load","load "+s.cpu.load.join(" "));
  set("cpu-freq",s.cpu.freq_mhz?Math.round(s.cpu.freq_mhz)+" MHz":"");
  spectrum(s.cpu.per_core);
  // memory
  set("mem-pct",s.mem.percent);
  $("mem-bar").style.width=s.mem.percent+"%";
  set("mem-used",fmtB(s.mem.used)+" of "+fmtB(s.mem.total));
  set("mem-avail",fmtB(s.mem.available)+" free");
  set("swap-txt",s.mem.swap_total?fmtB(s.mem.swap_used)+" of "+fmtB(s.mem.swap_total):"none");
  $("swap-bar").style.width=(s.mem.swap_percent||0)+"%";
  set("swap-note",(s.mem.swap_percent||0)<1?"idle":fmtB(s.mem.swap_used));
  // storage
  set("disk-pct",s.disk.percent);
  $("disk-bar").style.width=s.disk.percent+"%";
  set("disk-free",fmtB(s.disk.free)+" free");
  set("disk-io",`r ${fmtB(s.disk.read_bps)}/s, w ${fmtB(s.disk.write_bps)}/s`);
  // network
  set("net-down",fmtR(s.disk.rx_bps));
  set("net-up","up "+fmtR(s.disk.tx_bps));
  set("net-if",s.disk.iface||"no link");
  // model
  set("m-health",s.llm.health?"online":"offline");
  const st=$("m-state");
  if(st){st.textContent=s.llm.health?"online":"offline";st.classList.toggle("on",!!s.llm.health)}
  set("net-req",(s.llm.metrics?.requests_processing||0)+" req");
  set("m-ctx",s.llm.ctx?Number(s.llm.ctx).toLocaleString():"--");
  set("m-ctx2",s.llm.ctx?Number(s.llm.ctx).toLocaleString()+" tokens":"--");
  set("m-mode",s.llm.mode||"--");
  set("m-name",s.llm.model||"--");

  $("btn-fast").classList.toggle("sel",s.llm.mode==="tensor");
  $("btn-long").classList.toggle("sel",s.llm.mode==="layer");
  // action state
  const a=s.action;
  document.querySelectorAll("button[data-a]").forEach(b=>{
    if(b.dataset.a==="open_dsh"||b.dataset.a==="open_llama")return;
    b.disabled=a.running;
  });
  if(a.running)$("action-out").textContent="Working: "+a.label.replace(/_/g," ")+"…";
  else if(a.detail&&window._last!==a.at){window._last=a.at;toastAction(a)}
  set("f-left",new Date(s.time*1000).toLocaleString());
}

document.addEventListener("click",async e=>{
  const b=e.target.closest("button[data-a]"); if(!b) return;
  const a=b.dataset.a;
  if(a==="open_dsh"){
    const r=await (await fetch("/api/action",{method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({action:"dsh_url"})})).json();
    window.open(r.url,"_blank"); return;
  }
  if(a==="open_llama"){window.open("http://127.0.0.1:8080/","_blank");return}
  if(a==="stop_all" && !confirm("Stop every local AI service?\n\nComfyUI, llama.cpp, the model server and the harness will be shut down. The dashboard itself stays up."))return;
  const r=await (await fetch("/api/action",{method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({action:a})})).json();
  if(!r.ok){$("action-out").className="note bad";$("action-out").textContent=r.detail}
  tick();
});

/* ---------- model manager ---------- */
let PM={models:[],mmproj:null};
const pmVal=id=>$(id).value;
function pmFill(sel,items,val){const e=$(sel);
  e.innerHTML=items.map(x=>`<option>${x}</option>`).join("");
  if(val!=null)e.value=val}
async function pmLoad(){
  let d; try{ d=await (await fetch("/api/models")).json() }catch(e){ return }
  PM=d;
  const weights=d.models.filter(m=>!m.mmproj&&!m.draft).map(m=>m.path);
  $("pm-model").innerHTML=weights.map(p=>`<option value="${p}">${p.split("/").pop()}</option>`).join("");
  const mm=d.models.filter(m=>m.mmproj).map(m=>m.path);
  $("pm-mmproj").innerHTML='<option value="">none</option>'+
    mm.map(p=>`<option value="${p}">${p.split("/").pop()}</option>`).join("");
  if(d.mmproj)$("pm-mmproj").value=d.mmproj;
  pmFill("pm-mode",d.modes);pmFill("pm-ck",d.cache_types,"q8_0");
  pmFill("pm-cv",d.cache_types,"q8_0");
  pmFill("pm-spec",d.spec_types);pmFill("pm-reason",d.reasoning);
  const p=await (await fetch("/api/presets")).json();
  $("pm-preset").innerHTML='<option value="">— new —</option>'+
    p.presets.map(x=>`<option value="${x.name}">${x.name}</option>`).join("");
  if(p.active){$("pm-preset").value=p.active;await pmSelect(p.active)}
}
async function pmSelect(name){
  if(!name)return;
  const c=await (await fetch("/api/preset?name="+encodeURIComponent(name))).json();
  if(c.error){pmNote(c.error,false);return}
  $("pm-name").value=c.name||"";$("pm-alias").value=c.alias||"";
  $("pm-port").value=c.port;$("pm-ctx").value=c.ctx;
  $("pm-mode").value=c.mode;$("pm-ngl").value=c.ngl??"all";
  $("pm-tsplit").value=c.tensor_split||"";$("pm-fit").value=c.fit_target;
  $("pm-ck").value=c.cache_k;$("pm-cv").value=c.cache_v;
  $("pm-spec").value=c.spec;$("pm-specn").value=c.spec_n_max;
  $("pm-par").value=c.parallel;$("pm-threads").value=c.threads;
  $("pm-reason").value=c.reasoning;
  if(c.model)$("pm-model").value=c.model;
  $("pm-mmproj").value=c.mmproj||"";
}
function pmCfg(){return {
  name:pmVal("pm-name"),model:pmVal("pm-model"),mmproj:pmVal("pm-mmproj"),
  alias:pmVal("pm-alias"),port:+pmVal("pm-port"),ctx:+pmVal("pm-ctx"),
  mode:pmVal("pm-mode"),ngl:pmVal("pm-ngl"),tensor_split:pmVal("pm-tsplit"),
  fit_target:+pmVal("pm-fit"),cache_k:pmVal("pm-ck"),cache_v:pmVal("pm-cv"),
  spec:pmVal("pm-spec"),spec_n_max:+pmVal("pm-specn"),
  parallel:+pmVal("pm-par"),threads:+pmVal("pm-threads"),reasoning:pmVal("pm-reason")
}}
function pmNote(txt,ok){const n=$("pm-note");n.className="note "+(ok?"ok":"bad");
  n.textContent=txt}
async function pmPost(path,body){
  return await (await fetch(path,{method:"POST",
    headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})).json()}
async function pmLog(){
  const cur=$("pm-preset").value;
  let d; try{ d=await (await fetch("/api/logs"+
    (cur?"?name="+encodeURIComponent(cur):""))).json() }catch(e){ return }
  const el=$("pm-log"),stick=el.scrollTop+el.clientHeight>=el.scrollHeight-40;
  el.textContent=d.log||"waiting for output\u2026";
  el.classList.toggle("empty",!d.log);
  if(stick)el.scrollTop=el.scrollHeight;
}
$("pm-preset").addEventListener("change",e=>pmSelect(e.target.value));
$("pm-model").addEventListener("change",e=>{
  const m=PM.models.find(x=>x.path===e.target.value);
  if(m&&m.ctx_train)$("pm-ctx").value=m.ctx_train;
  if(m&&!$("pm-name").value)
    $("pm-name").value=m.name.replace(/\.gguf$/i,"").toLowerCase()
      .replace(/[^a-z0-9._-]+/g,"-");
});
$("pm-save").addEventListener("click",async()=>{
  const r=await pmPost("/api/preset",pmCfg());
  pmNote(r.ok?"Saved preset "+r.preset.name:r.detail,r.ok); if(r.ok)pmLoad();
});
$("pm-launch").addEventListener("click",async()=>{
  const r=await pmPost("/api/launch",{cfg:pmCfg(),force:$("pm-force").checked});
  if(r.conflicts){
    pmNote("VRAM busy: "+r.conflicts.map(c=>c.process+" ("+c.mem_mb+" MB)").join(", ")+
      ". Stop it or tick the force box.",false);
  }else pmNote(r.ok?"Started "+r.preset:r.detail,r.ok);
  pmLog(); tick();
});
$("pm-stop").addEventListener("click",async()=>{
  const r=await pmPost("/api/stop",{});
  pmNote(r.ok?"Stopped":r.detail,r.ok); pmLog();
});
pmLoad().then(pmLog);
setInterval(pmLog,3000);

tick(); setInterval(tick,2000);
</script>
</body></html>
"""


def main():
    threading.Thread(target=_sample_gpus, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"dashboard on http://127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
