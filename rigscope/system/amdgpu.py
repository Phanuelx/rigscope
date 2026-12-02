"""AMD GPUs through the amdgpu driver's sysfs files (read-only telemetry).

Reported in the same shape and units as nvidia.parse_gpus (MiB, W, MHz, %), so
the rest of the app does not care which vendor a card is from. Power caps are
only settable on NVIDIA cards (the root helper drives nvidia-smi).
"""

import os
import re
from pathlib import Path

from .host import read

_CARD = re.compile(r"^card(\d+)$")


def _int(path):
    s = read(path).strip()
    try:
        return int(s)
    except ValueError:
        return None


def _scaled(path, div):
    v = _int(path)
    return None if v is None else round(v / div, 1)


class AmdSysfs:
    def __init__(self, sys_root="/sys"):
        self.drm = Path(sys_root) / "class/drm"

    def cards(self):
        out = []
        for card in self.drm.glob("card*"):
            m = _CARD.match(card.name)
            if not m:
                continue                  # connectors: card0-DP-1 ...
            dev = card / "device"
            try:
                driver = os.path.basename(os.readlink(dev / "driver"))
            except OSError:
                continue
            if driver == "amdgpu":
                out.append((int(m.group(1)), dev))
        return sorted(out)

    def gpus(self):
        gpus = []
        for n, dev in self.cards():
            hw = next(iter(sorted(dev.glob("hwmon/hwmon*"))), None)
            used = _scaled(dev / "mem_info_vram_used", 1024 * 1024)
            total = _scaled(dev / "mem_info_vram_total", 1024 * 1024)
            slot = ""
            for line in read(dev / "uevent").splitlines():
                if line.startswith("PCI_SLOT_NAME="):
                    slot = line.split("=", 1)[1]
            name = read(dev / "product_name").strip()
            if not name:
                name = f"AMD GPU {read(dev / 'device').strip() or n}"
            fan = None
            if hw is not None:
                pwm, pwm_max = _int(hw / "pwm1"), _int(hw / "pwm1_max") or 255
                if pwm is not None:
                    fan = round(100 * pwm / pwm_max)
            power = None
            if hw is not None:
                power = _scaled(hw / "power1_average", 1e6)
                if power is None:
                    power = _scaled(hw / "power1_input", 1e6)
            util = _int(dev / "gpu_busy_percent")
            gpus.append({
                "index": n,
                "uuid": read(dev / "unique_id").strip() or f"amdgpu-{slot or n}",
                "name": name,
                "util": float(util) if util is not None else None,
                "mem_used": used, "mem_total": total,
                "mem_percent": round(100 * used / total, 1) if used and total else None,
                "temp_c": _scaled(hw / "temp1_input", 1000) if hw else None,
                "power_w": power,
                "power_limit": _scaled(hw / "power1_cap", 1e6) if hw else None,
                "power_default": _scaled(hw / "power1_cap_default", 1e6) if hw else None,
                "power_min": _scaled(hw / "power1_cap_min", 1e6) if hw else None,
                "power_max": _scaled(hw / "power1_cap_max", 1e6) if hw else None,
                "fan": fan,
                "clock_sm": _scaled(hw / "freq1_input", 1e6) if hw else None,
                "clock_mem": _scaled(hw / "freq2_input", 1e6) if hw else None,
            })
        return gpus
