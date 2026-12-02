"""Host readings: CPU, memory, disk and network from /proc and /sys.

Written to work on any Linux machine: any CPU vendor or architecture, any
number of cores (offline or hot-plugged ones included), any block devices and
interfaces. A missing file yields an empty reading, never an exception.

CPU %, disk and network rates are differences between two calls, so one
caller (the collector) should own a HostProbe and call it on a schedule.
"""

import os
import platform
import re
import shutil
import threading
import time
from pathlib import Path

# hwmon drivers that report the CPU package/die temperature.
CPU_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "soc_thermal",
               "cpu-thermal", "aml_thermal", "imx_thermal", "rockchip_thermal")
# thermal_zone types that do the same (ARM boards, some laptops).
CPU_ZONES = re.compile(r"(cpu|soc|x86_pkg_temp|package)", re.I)
# block devices without real hardware behind them (fallback when /sys has no link).
VIRTUAL_DISKS = re.compile(r"^(loop|ram|zram|dm-|md|sr|fd|nbd)")
# partitions, for when /sys is unavailable: sda1, vdb2, nvme0n1p1, mmcblk0p2
PARTITION = re.compile(r"^(sd|vd|hd|xvd)[a-z]+\d+$|\dp\d+$")
_CPU_KEY = re.compile(r"^cpu(\d+)$")


def read(path, default=""):
    try:
        return Path(path).read_text()
    except (OSError, ValueError):
        return default


def cpu_times(stat_text):
    """{"cpu": (idle, total), "cpu0": ..., ...} from /proc/stat text."""
    out = {}
    for line in stat_text.splitlines():
        if not line.startswith("cpu"):
            continue
        parts = line.split()
        try:
            vals = [int(x) for x in parts[1:]]
        except ValueError:
            continue
        if len(vals) < 4:
            continue
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)   # idle + iowait
        out[parts[0]] = (idle, sum(vals))
    return out


def pct_from(prev, cur):
    if not prev or not cur:
        return None
    di = cur[0] - prev[0]
    dt = cur[1] - prev[1]
    if dt <= 0:
        return None
    return max(0.0, min(100.0, 100.0 * (1 - di / dt)))


def core_ids(times):
    """Logical CPU numbers present in /proc/stat, in numeric order."""
    return sorted(int(m.group(1)) for k in times if (m := _CPU_KEY.match(k)))


def cpu_name(cpuinfo_text, sys_root=Path("/sys")):
    """Marketing name of the CPU on x86, ARM, POWER, RISC-V ..."""
    fields = {}
    for line in cpuinfo_text.splitlines():
        key, sep, value = line.partition(":")
        if sep and value.strip():
            fields.setdefault(key.strip().lower(), value.strip())
    for key in ("model name", "cpu model", "hardware", "model", "cpu", "uarch",
                "processor"):
        value = fields.get(key)
        if value and not value.isdigit():
            return value
    dt_model = read(sys_root / "firmware/devicetree/base/model").strip("\x00 \n")
    return dt_model or platform.processor() or platform.machine() or ""


def short_cpu_name(name):
    """'Intel(R) Xeon(R) Gold 6238 CPU @ 2.10GHz' -> 'Xeon Gold 6238'."""
    s = re.sub(r"\((R|TM|tm|r)\)", "", name)
    s = re.sub(r"\s+@\s+[\d.]+\s*[GM]Hz", "", s)
    s = re.sub(r"\b(Intel|AMD|Core|CPU|Processor|\d+-Core)\b", "", s)
    s = re.sub(r"\bwith Radeon.*$", "", s)
    return re.sub(r"\s{2,}", " ", s).strip() or name.strip()


class HostProbe:
    def __init__(self, proc_root="/proc", sys_root="/sys", disk_path="/"):
        self.proc = Path(proc_root)
        self.sys = Path(sys_root)
        self.disk_path = disk_path
        self._prev = {}
        self._lock = threading.Lock()
        self._cpu_name = None

    # ------------------------------------------------------------- cpu ---
    def cpu(self):
        stat = cpu_times(read(self.proc / "stat"))
        with self._lock:
            prev = self._prev.get("cpu") or {}
            self._prev["cpu"] = stat
        ids = core_ids(stat)
        per_core = []
        for i in ids:
            p = pct_from(prev.get(f"cpu{i}"), stat.get(f"cpu{i}"))
            per_core.append(round(p, 1) if p is not None else None)
        overall = pct_from(prev.get("cpu"), stat.get("cpu"))
        if self._cpu_name is None:
            self._cpu_name = cpu_name(read(self.proc / "cpuinfo"), self.sys)
        load = read(self.proc / "loadavg").split()[:3]
        temp = self.cpu_temp()
        freq = self.cpu_freq_mhz(ids)
        return {
            "name": self._cpu_name,
            "short_name": short_cpu_name(self._cpu_name),
            "cores": len(ids) or (os.cpu_count() or 0),
            "usage": round(overall, 1) if overall is not None else None,
            "per_core": per_core,
            "freq_mhz": round(freq, 0) if freq else None,
            "temp_c": round(temp, 1) if temp else None,
            "load": load,
        }

    def cpu_freq_mhz(self, ids):
        """Highest current core clock: cpufreq, else /proc/cpuinfo (VMs, old kernels)."""
        best = 0.0
        for i in ids:
            f = read(self.sys / f"devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq").strip()
            if f.isdigit():
                best = max(best, int(f) / 1000.0)
        if best:
            return best
        for line in read(self.proc / "cpuinfo").splitlines():
            key, _, value = line.partition(":")
            if key.strip().lower() in ("cpu mhz", "clock"):
                try:
                    best = max(best, float(value.strip().lower().rstrip("mhz")))
                except ValueError:
                    pass
        return best or None

    def cpu_temp(self):
        """Hottest CPU sensor across every socket/die, in degrees C."""
        vals = []
        for hw in sorted((self.sys / "class/hwmon").glob("hwmon*")):
            if read(hw / "name").strip() not in CPU_SENSORS:
                continue
            vals += self._temps(hw.glob("temp*_input"))
        if not vals:
            for zone in sorted((self.sys / "class/thermal").glob("thermal_zone*")):
                if CPU_ZONES.search(read(zone / "type")):
                    vals += self._temps([zone / "temp"])
        return max(vals) if vals else None

    @staticmethod
    def _temps(paths):
        out = []
        for t in paths:
            try:
                v = int(read(t).strip()) / 1000.0
            except ValueError:
                continue
            if 0 < v < 130:
                out.append(v)
        return out

    # ---------------------------------------------------------- memory ---
    def memory(self):
        info = {}
        for line in read(self.proc / "meminfo").splitlines():
            k, _, v = line.partition(":")
            parts = v.split()
            if parts and parts[0].isdigit():
                info[k] = int(parts[0]) * 1024
        total = info.get("MemTotal", 0)
        avail = info.get("MemAvailable", info.get("MemFree", 0))
        used = total - avail
        st = info.get("SwapTotal", 0)
        sf = info.get("SwapFree", 0)
        return {
            "total": total, "used": used, "available": avail,
            "percent": round(100 * used / total, 1) if total else 0,
            "swap_total": st, "swap_used": st - sf,
            "swap_percent": round(100 * (st - sf) / st, 1) if st else 0,
        }

    # ------------------------------------------------------ disk + net ---
    def physical_disks(self):
        """Whole block devices backed by hardware (sda, nvme0n1, vda, mmcblk0 ...)."""
        block = self.sys / "block"
        if not block.is_dir():
            return None
        return {d.name for d in block.iterdir()
                if (d / "device").exists() and not VIRTUAL_DISKS.match(d.name)}

    def disk_counters(self):
        """Bytes read/written since boot, summed over physical disks."""
        disks = self.physical_disks()
        rd = wr = 0
        for line in read(self.proc / "diskstats").splitlines():
            p = line.split()
            if len(p) < 10:
                continue
            name = p[2]
            if disks is not None:
                if name not in disks:
                    continue
            elif VIRTUAL_DISKS.match(name) or PARTITION.search(name):
                continue      # no /sys: skip virtual devices and partitions
            try:
                rd += int(p[5]) * 512
                wr += int(p[9]) * 512
            except ValueError:
                pass
        return rd, wr

    def net_counters(self):
        net = {}
        for nic in sorted((self.sys / "class/net").glob("*")):
            if nic.name == "lo" or read(nic / "operstate").strip() == "down":
                continue
            try:
                rx = int(read(nic / "statistics/rx_bytes").strip() or 0)
                tx = int(read(nic / "statistics/tx_bytes").strip() or 0)
            except ValueError:
                continue
            net[nic.name] = (rx, tx)
        return net

    def disk(self):
        """Usage of the root filesystem, disk I/O and the busiest interface.

        Network rates live here too because the API has always reported them
        under ``disk``; the frontend reads them from there.
        """
        try:
            du = shutil.disk_usage(self.disk_path)
            usage = {"total": du.total, "used": du.used, "free": du.free,
                     "percent": round(100 * du.used / du.total, 1) if du.total else 0}
        except OSError:
            usage = {"total": 0, "used": 0, "free": 0, "percent": 0}
        io = self.disk_counters()
        net = self.net_counters()
        now = time.monotonic()
        with self._lock:
            prev_io = self._prev.get("io")
            prev_net = self._prev.get("net")
            prev_t = self._prev.get("io_t")
            self._prev.update(io=io, net=net, io_t=now)
        dt = (now - prev_t) if prev_t else 0
        rd = wr = rx_bps = tx_bps = 0.0
        iface = ""
        if dt > 0 and prev_io:
            rd = max(0.0, (io[0] - prev_io[0]) / dt)
            wr = max(0.0, (io[1] - prev_io[1]) / dt)
        if dt > 0 and prev_net:
            best = -1.0
            for k, (rx, tx) in net.items():
                if k not in prev_net:
                    continue
                drx = max(0.0, (rx - prev_net[k][0]) / dt)
                dtx = max(0.0, (tx - prev_net[k][1]) / dt)
                if drx + dtx > best:
                    best = drx + dtx
                    rx_bps, tx_bps, iface = drx, dtx, k
        return {**usage, "read_bps": rd, "write_bps": wr,
                "rx_bps": rx_bps, "tx_bps": tx_bps, "iface": iface}

    # ----------------------------------------------------------- misc ---
    def uptime(self):
        parts = read(self.proc / "uptime").split()
        try:
            return float(parts[0]) if parts else 0.0
        except ValueError:
            return 0.0

    @staticmethod
    def hostname():
        return platform.node()
