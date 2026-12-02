"""Finding and signalling processes by command line, for Stop all."""

import os
import signal
from pathlib import Path


class Procs:
    def __init__(self, proc_root="/proc"):
        self.proc = Path(proc_root)

    def comm(self, pid):
        try:
            return (self.proc / str(pid) / "comm").read_text().strip() or str(pid)
        except OSError:
            return str(pid)

    def matching(self, markers, skip=()):
        """[(pid, label)] of processes whose cmdline or cwd contains a marker."""
        skip = set(skip) | {os.getpid(), os.getppid()}
        hits = []
        for entry in self.proc.iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            if pid in skip:
                continue
            try:
                cmd = (entry / "cmdline").read_bytes().replace(b"\x00", b" ")
                cmd = cmd.decode(errors="replace")
            except OSError:
                continue
            try:
                cwd = os.readlink(entry / "cwd")
            except OSError:
                cwd = ""
            hay = (cmd + " " + cwd).lower()
            if any(m.lower() in hay for m in markers):
                hits.append((pid, cmd.strip()[:80] or cwd))
        return hits

    @staticmethod
    def signal(pid, sig=signal.SIGTERM):
        try:
            os.kill(pid, sig)
            return True
        except OSError:
            return False
