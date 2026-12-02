"""The composition root: one object that owns every component of a running panel.

    settings ─► Rig ─┬─ system adapters  (shell, systemd, gpus, host, procs, llama)
                     ├─ domain           (presets, power, runtime, actions)
                     └─ collector        (background sampler shared by all clients)

The web layer only talks to a Rig (``current_app.extensions["rigscope"]``).
Tests build one with fake adapters; nothing is global.
"""

from .actions import ActionRunner
from .collector import Collector
from .config import default_settings
from .power import PowerControl
from .presets import PresetStore
from .services import Runtime
from .system.gpus import Gpus
from .system.host import HostProbe
from .system.llama import LlamaProbe
from .system.procs import Procs
from .system.shell import Shell
from .system.systemd import Systemd


class Rig:
    def __init__(self, settings=None, *, shell=None, systemd=None, gpus=None, host=None,
                 procs=None, llama=None, proc_root="/proc", sys_root="/sys"):
        self.settings = settings or default_settings()
        self.shell = shell or Shell()
        self.systemd = systemd or Systemd(self.shell)
        self.gpus = gpus or Gpus(self.shell, sys_root)
        self.host = host or HostProbe(proc_root, sys_root)
        self.procs = procs or Procs(proc_root)
        self.llama = llama or LlamaProbe()

        self.presets = PresetStore(self.settings)
        self.power = PowerControl(self.settings, self.shell)
        self.runtime = Runtime(self.settings, shell=self.shell, systemd=self.systemd,
                               presets=self.presets, llama=self.llama,
                               procs=self.procs, gpus=self.gpus)
        self.collector = Collector(self.settings, host=self.host, gpus=self.gpus,
                                   power=self.power, runtime=self.runtime)
        self.actions = ActionRunner(self.runtime, on_change=self.collector.poke)

    def start(self):
        self.collector.start()

    def stop(self):
        self.collector.stop()

    def stats(self):
        """The /api/stats payload: latest snapshot plus live action state."""
        return dict(self.collector.latest(), action=self.actions.snapshot())
