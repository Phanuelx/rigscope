import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rigscope.config import Settings, load_config  # noqa: E402
from rigscope.system.shell import Result  # noqa: E402


class FakeShell:
    """Records argv lists; answers from a table of argv-prefix -> Result."""

    def __init__(self, answers=None):
        self.calls = []
        self.answers = dict(answers or {})

    def run(self, argv, timeout=10):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        best = None
        for prefix, result in self.answers.items():
            if tuple(argv[:len(prefix)]) == tuple(prefix):
                if best is None or len(prefix) > len(best[0]):
                    best = (prefix, result)
        return best[1] if best else Result(-1, "", "not available in tests")


class FakeSystemd:
    def __init__(self, active=(), running=()):
        self.active = set(active)
        self.running = list(running)
        self.acts = []
        self.logs = {}

    def state(self, unit):
        return {"active": unit in self.active, "enabled": False}

    def units(self, pattern=None, state="active"):
        if state == "running":
            return list(self.running)
        import fnmatch
        return [u for u in sorted(self.active) if pattern is None or fnmatch.fnmatch(u, pattern)]

    def act(self, verb, unit, timeout=60):
        self.acts.append((verb, unit))
        return True, "ok"

    def journal(self, unit, lines=200):
        return self.logs.get(unit, "")

    def journal_raw(self, unit, lines=300):
        return self.logs.get(unit, "")


class FakeGpus:
    def __init__(self, gpus=None, apps=()):
        self.list = gpus if gpus is not None else [
            gpu(0, "NVIDIA GeForce RTX 3090", util=50.0, temp=60.0),
            gpu(1, "NVIDIA GeForce RTX 5060 Ti", util=10.0, temp=40.0),
        ]
        self.apps = list(apps)
        self.reads = 0

    def read(self):
        self.reads += 1
        return [dict(g) for g in self.list]

    def compute_apps(self):
        return list(self.apps)


class FakeHost:
    def __init__(self):
        self.calls = 0

    def cpu(self):
        self.calls += 1
        return {"name": "Test CPU", "short_name": "Test", "cores": 4, "usage": 12.5,
                "per_core": [10.0, 20.0, 5.0, 15.0], "freq_mhz": 3000.0,
                "temp_c": 45.0, "load": ["0.1", "0.2", "0.3"]}

    def memory(self):
        return {"total": 8, "used": 4, "available": 4, "percent": 50.0,
                "swap_total": 0, "swap_used": 0, "swap_percent": 0}

    def disk(self):
        return {"total": 10, "used": 5, "free": 5, "percent": 50.0, "read_bps": 0.0,
                "write_bps": 0.0, "rx_bps": 0.0, "tx_bps": 0.0, "iface": "eth0"}

    def uptime(self):
        return 123.0

    def hostname(self):
        return "testbox"


class FakeLlama:
    def __init__(self, health=False):
        self.health = health
        self.bases = []

    def probe(self, base):
        self.bases.append(base)
        return {"health": self.health, "ctx": 4096 if self.health else None,
                "model": "m.gguf" if self.health else None, "metrics": {}}


class FakeProcs:
    def __init__(self, names=None):
        self.names = names or {}
        self.signals = []

    def comm(self, pid):
        return self.names.get(pid, str(pid))

    def matching(self, markers, skip=()):
        return []

    def signal(self, pid, sig):
        self.signals.append((pid, sig))
        return True


def gpu(index, name, util=0.0, temp=30.0, uuid=None):
    return {"index": index, "uuid": uuid or f"GPU-{index}", "name": name, "util": util,
            "mem_used": 1024.0, "mem_total": 24576.0, "mem_percent": 4.2, "temp_c": temp,
            "power_w": 30.0, "power_limit": 300.0, "power_default": 350.0,
            "power_min": 100.0, "power_max": 350.0, "fan": 30.0, "clock_sm": 210.0,
            "clock_mem": 405.0, "vendor": "nvidia", "power_settable": True}


def make_settings(tmp_path, **overrides):
    cfg = load_config(tmp_path / "none.toml")
    for dotted, value in overrides.items():
        section, key = dotted.split("__")
        cfg[section][key] = value
    return Settings.from_dict(cfg, home=tmp_path)


@pytest.fixture()
def settings(tmp_path):
    return make_settings(tmp_path)


@pytest.fixture()
def fakes():
    return {"shell": FakeShell(), "systemd": FakeSystemd(), "gpus": FakeGpus(),
            "host": FakeHost(), "procs": FakeProcs(), "llama": FakeLlama()}


@pytest.fixture()
def rig(settings, fakes):
    from rigscope.rig import Rig
    r = Rig(settings, **fakes)
    yield r
    r.stop()
