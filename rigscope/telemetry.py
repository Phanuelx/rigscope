"""Telemetry: CPU, memory, disk, network and NVIDIA GPUs.

All measurements are read server-side. The GPU history ring buffer is filled by
a background thread so traces are populated when a page loads.
"""

import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import config
from .util import read

_prev = {}
_state_lock = threading.Lock()
from .power import _saved_limits

def cpu_times():
    """Return {cpu_id: (idle, total)} from /proc/stat."""
    out = {}
    for line in read("/proc/stat").splitlines():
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
        f = read(f"/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq").strip()
        if f:
            freqs.append(int(f) / 1000.0)
    load = read("/proc/loadavg").split()[:3]
    temp = None
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        if read(hw / "name").strip() != "coretemp":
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
    for line in read("/proc/cpuinfo").splitlines():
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
    for line in read("/proc/meminfo").splitlines():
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
    for line in read("/proc/diskstats").splitlines():
        p = line.split()
        if len(p) > 13 and p[2] in ("sda", "nvme0n1"):
            stats[p[2]] = (int(p[5]) * 512, int(p[9]) * 512)  # sectors read/written
    net = {}
    for nic in Path("/sys/class/net").glob("*"):
        if nic.name == "lo":
            continue
        try:
            rx = int(read(nic / "statistics/rx_bytes").strip() or 0)
            tx = int(read(nic / "statistics/tx_bytes").strip() or 0)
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


# ------------------------------------------------------------------ history ---
_hist = []
_hist_lock = threading.Lock()


def hist_snapshot():
    with _hist_lock:
        return [list(h) for h in _hist]


def snapshot():
    """Everything the CPU/GPU strip needs, ready to be extended by the API."""
    up = read("/proc/uptime").split()
    return {
        "time": time.time(),
        "host": os.uname().nodename,
        "uptime": float(up[0]) if up else 0,
        "cpu": cpu_info(),
        "mem": mem_info(),
        "disk": disk_info(),
        "gpus": gpu_info(),
        "gpu_hist": hist_snapshot(),
    }


def sample_forever():
    """Keep a rolling GPU history so the traces are populated on page load."""
    while True:
        try:
            gpus = gpu_info()
            with _hist_lock:
                while len(_hist) < len(gpus):
                    _hist.append([])
                for i, g in enumerate(gpus):
                    _hist[i].append([g.get("util") or 0.0, g.get("temp_c") or 0.0])
                    if len(_hist[i]) > config.HISTORY_POINTS:
                        del _hist[i][0]
        except Exception:
            pass
        time.sleep(config.SAMPLE_SECONDS)
