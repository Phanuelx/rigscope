"""All GPUs on the machine, whatever the vendor or count (zero included)."""

from .amdgpu import AmdSysfs
from .nvidia import Nvidia


class Gpus:
    """Merges GPU sources into one list with unique, stable indexes.

    NVIDIA cards keep nvidia-smi's index (the one the power helper and
    CUDA_VISIBLE_DEVICES use); cards from other sources are numbered after them.
    """

    def __init__(self, shell, sys_root="/sys", sources=None):
        self.nvidia = Nvidia(shell)
        self.sources = sources if sources is not None else [
            ("nvidia", self.nvidia.gpus, True),
            ("amd", AmdSysfs(sys_root).gpus, False),
        ]

    def read(self):
        out = []
        for n, (vendor, read, settable) in enumerate(self.sources):
            try:
                found = read()
            except Exception:          # one broken source must not hide the others
                found = []
            base = max((g["index"] for g in out), default=-1) + 1
            for i, g in enumerate(sorted(found, key=lambda g: g["index"])):
                g = dict(g, vendor=vendor, power_settable=settable)
                if n:                  # only the first source keeps its own numbering
                    g["index"] = base + i
                out.append(g)
        return out

    def compute_apps(self):
        return self.nvidia.compute_apps()
