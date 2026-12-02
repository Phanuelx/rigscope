"""Model, preset and harness lifecycle on top of systemd user units.

Nothing here names a specific model or service: units come from rigscope.toml.
All OS access goes through the adapters passed in (systemd, procs, gpus, llama).
"""

import json
import re
import signal
import time

from .presets import valid_name

_ASK = object()     # "look the active preset up" (None means: known, none running)


class Runtime:
    def __init__(self, settings, *, shell, systemd, presets, llama, procs, gpus,
                 sleep=time.sleep):
        self.settings = settings
        self.shell = shell
        self.systemd = systemd
        self.presets = presets
        self.llama = llama
        self.procs = procs
        self.gpus = gpus
        self.sleep = sleep

    # ------------------------------------------------------------- presets ---
    def preset_unit(self, name):
        # explicit suffix: a preset may be called "x.path" or "x.target"
        return f"{self.settings.preset_unit_prefix}{name}.service"

    def active_preset(self):
        """Name of the running preset unit, or None."""
        prefix = self.settings.preset_unit_prefix
        for unit in self.systemd.units(f"{prefix}*.service", state="active"):
            if unit.startswith(prefix) and unit.endswith(".service"):
                return unit[len(prefix):-len(".service")]
        return None

    def active_port(self, preset=_ASK):
        """Port of the running preset (pass it if already known), else the default."""
        if preset is _ASK:
            preset = self.active_preset()
        return self.presets.port(preset) if preset else self.settings.default_llama_port

    def server_log(self, name, lines=200):
        if not valid_name(name or ""):
            return ""
        return self.systemd.journal(self.preset_unit(name), lines)

    def vram_conflicts(self, min_mb=1024):
        """Processes holding meaningful VRAM that are not a llama-server."""
        busy = []
        for pid, mb in self.gpus.compute_apps():
            if mb < min_mb:
                continue
            name = self.procs.comm(pid)
            if "llama-server" in name:
                continue
            busy.append({"pid": str(pid), "process": name, "mem_mb": str(mb)})
        return busy

    def launch(self, name, cfg=None, force=False):
        """Save ``cfg`` (if given) and start or restart preset ``name``.

        Returns (status, body): 200/400/409/500 and the JSON the API sends.
        """
        name = name or (cfg or {}).get("name") or ""
        try:
            if cfg:
                self.presets.save(cfg)
            if not valid_name(name):
                raise ValueError("bad preset name")
            self.presets.load(name)
        except (ValueError, OSError, json.JSONDecodeError) as e:
            return 400, {"ok": False, "detail": str(e)}

        busy = self.vram_conflicts()
        if busy and not force:
            return 409, {"ok": False, "detail": "VRAM is in use by another process",
                         "conflicts": busy}

        current = self.active_preset()
        if current and current != name:
            self.systemd.act("stop", self.preset_unit(current))
        verb = "restart" if current == name else "start"
        ok, detail = self.systemd.act(verb, self.preset_unit(name))
        return (200 if ok else 500), {"ok": ok, "detail": detail, "preset": name}

    def stop_preset(self, name=None):
        name = name or self.active_preset()
        if not valid_name(name or ""):
            return False, "no preset running"
        return self.systemd.act("stop", self.preset_unit(name))

    # ------------------------------------------------------- model/harness ---
    def model_action(self, verb):
        """start|stop|restart the running preset, else the configured fallback."""
        s = self.settings
        active = self.active_preset()
        if active:
            return self.systemd.act(verb, self.preset_unit(active))
        if verb == "stop":
            if s.model_unit:
                return self.systemd.act("stop", s.model_unit)
            return True, "nothing running"
        if s.default_preset:
            return self.systemd.act("start", self.preset_unit(s.default_preset))
        if s.model_unit:
            return self.systemd.act(verb, s.model_unit)
        return False, "no model.unit or model.default_preset configured"

    def harness_action(self, verb):
        if not self.settings.harness_unit:
            return False, "harness.unit is not configured"
        return self.systemd.act(verb, self.settings.harness_unit)

    def harness_url(self):
        """URL of the configured harness, including a journal-scraped login token."""
        s = self.settings
        if s.harness_unit:
            out = self.systemd.journal_raw(s.harness_unit)
            pattern = re.escape(s.harness_url) + r"/\?token=[A-Za-z0-9_-]+"
            found = re.findall(pattern, out)
            if found:
                return found[-1]
        return f"{s.harness_url}/"

    def ctx(self, profile):
        script = self.settings.ctx_script
        if not script.exists():
            return False, f"ctx script not found: {script}"
        r = self.shell.run([str(script), profile], timeout=240)
        return r.ok, r.detail()

    # ------------------------------------------------------------- status ---
    def _unit_from_file(self):
        """MODE/CTX from Environment= lines of the configured model unit file."""
        unit = self.settings.unit_dir / f"{self.settings.model_unit}.service"
        try:
            text = unit.read_text()
        except OSError:
            return None, None
        m = re.search(r"^Environment=MODE=(\w+)", text, re.M)
        c = re.search(r"^Environment=CTX=(\d+)", text, re.M)
        return (m.group(1) if m else None), (int(c.group(1)) if c else None)

    def status(self):
        """{"llm": ..., "services": ...} with one systemd query for the preset."""
        s = self.settings
        preset = self.active_preset()
        base = f"http://{s.llama_host}:{self.active_port(preset)}"
        info = self.llama.probe(base)

        mode_val = ctx_val = None
        if preset:
            try:
                cfg = self.presets.load(preset)
                mode_val = cfg.get("mode")
                ctx_val = int(cfg.get("ctx"))
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                pass
        # No preset: fall back to Environment=MODE/CTX of the configured model unit.
        if (mode_val is None or ctx_val is None) and s.model_unit:
            m, c = self._unit_from_file()
            mode_val = mode_val or m
            ctx_val = ctx_val or c

        llm = {**info, "mode": mode_val, "unit_ctx": ctx_val, "preset": preset,
               "endpoint": base}
        services = {
            "model": self.systemd.state(s.model_unit),
            "harness": self.systemd.state(s.harness_unit),
            "llm": {"active": bool(preset)},
        }
        return {"llm": llm, "services": services}

    # ------------------------------------------------------------ stop all ---
    def running_ai_units(self):
        """Active user units that belong to the local AI stack (never the dashboard)."""
        s = self.settings
        excluded = {f"{u}.service" for u in s.stop_exclude_units}
        return [u for u in self.systemd.units(state="running")
                if u not in excluded and u.startswith(s.stop_units)]

    def stop_all(self):
        """Stop every local AI unit and orphan process. The dashboard stays up."""
        markers = self.settings.stop_markers
        stopped, failed = [], []
        for unit in self.running_ai_units():
            ok, _ = self.systemd.act("stop", unit)
            (stopped if ok else failed).append(unit.removesuffix(".service"))

        self.sleep(1.0)
        killed = []
        for pid, _cmd in self.procs.matching(markers):
            if self.procs.signal(pid, signal.SIGTERM):
                killed.append(pid)
        self.sleep(1.4)
        for pid, _cmd in self.procs.matching(markers):
            self.procs.signal(pid, signal.SIGKILL)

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
