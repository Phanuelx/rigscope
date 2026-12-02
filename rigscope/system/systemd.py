"""systemd user units through systemctl and journalctl."""


_UNIT_TYPES = (".service", ".target", ".timer", ".socket", ".scope", ".slice",
               ".mount", ".path")


def service(unit):
    """Unit name with an explicit type suffix (.service unless it has one).

    Preset names may contain dots (``llm@qwen3.8``), so only a known unit type
    counts as a suffix.
    """
    return unit if unit.endswith(_UNIT_TYPES) else f"{unit}.service"


class Systemd:
    def __init__(self, shell):
        self.shell = shell

    def _ctl(self, *args, timeout=5):
        return self.shell.run(["systemctl", "--user", *args], timeout=timeout)

    def is_active(self, unit):
        return self._ctl("is-active", service(unit)).stdout.strip() == "active"

    def is_enabled(self, unit):
        return self._ctl("is-enabled", service(unit)).stdout.strip() == "enabled"

    def state(self, unit):
        if not unit:
            return {"active": False, "enabled": False}
        return {"active": self.is_active(unit), "enabled": self.is_enabled(unit)}

    def units(self, pattern=None, state="active"):
        """Names of loaded services in ``state``, optionally matching a glob."""
        args = ["list-units", "--type=service", f"--state={state}",
                "--no-legend", "--plain", "--no-pager"]
        if pattern:
            args.append(pattern)
        out = self._ctl(*args, timeout=6).stdout
        names = []
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].endswith(".service"):
                names.append(parts[0])
        return names

    def act(self, verb, unit, timeout=60):
        """start/stop/restart; returns (ok, detail) for the UI."""
        r = self._ctl(verb, service(unit), timeout=timeout)
        return r.ok, r.detail()

    def journal(self, unit, lines=200, limit=12000):
        r = self.shell.run(["journalctl", "--user", "-u", service(unit),
                            "-n", str(lines), "--no-pager", "-o", "cat"], timeout=8)
        return r.stdout[-limit:]

    def journal_raw(self, unit, lines=300):
        r = self.shell.run(["journalctl", "--user", "-u", service(unit),
                            "--no-pager", "-n", str(lines)], timeout=6)
        return r.stdout
