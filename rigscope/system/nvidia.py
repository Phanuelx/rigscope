"""NVIDIA GPUs through nvidia-smi."""

GPU_FIELDS = ("index,uuid,name,utilization.gpu,memory.used,memory.total,temperature.gpu,"
              "power.draw,power.limit,power.default_limit,power.min_limit,power.max_limit,"
              "fan.speed,clocks.sm,clocks.mem")


def num(s):
    s = s.strip()
    if not s or s in ("N/A", "[N/A]", "[Not Supported]"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_gpus(text):
    """Rows of ``nvidia-smi --query-gpu=GPU_FIELDS --format=csv,noheader,nounits``."""
    gpus = []
    for line in text.strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 15:
            continue
        used, total = num(p[4]), num(p[5])
        gpus.append({
            "index": int(num(p[0]) or 0),
            "uuid": p[1],
            "name": p[2],
            "util": num(p[3]),
            "mem_used": used, "mem_total": total,
            "mem_percent": round(100 * used / total, 1) if used and total else None,
            "temp_c": num(p[6]),
            "power_w": num(p[7]),
            "power_limit": num(p[8]),
            "power_default": num(p[9]),
            "power_min": num(p[10]),
            "power_max": num(p[11]),
            "fan": num(p[12]),
            "clock_sm": num(p[13]),
            "clock_mem": num(p[14]),
        })
    return gpus


def parse_apps(text):
    """Rows of ``--query-compute-apps=pid,used_memory`` as (pid, MiB) pairs."""
    apps = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 2:
            continue
        try:
            apps.append((int(parts[0]), int(parts[1])))
        except ValueError:
            continue
    return apps


class Nvidia:
    def __init__(self, shell):
        self.shell = shell

    def gpus(self):
        r = self.shell.run(["nvidia-smi", f"--query-gpu={GPU_FIELDS}",
                            "--format=csv,noheader,nounits"], timeout=4)
        # A lost card makes nvidia-smi exit non-zero while it still lists the
        # healthy ones, so keep every row that parses.
        return parse_gpus(r.stdout)

    def compute_apps(self):
        r = self.shell.run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                            "--format=csv,noheader,nounits"], timeout=4)
        return parse_apps(r.stdout)
