"""Running external commands: one place, one result type, never a shell."""

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class Result:
    code: int            # -1 when the command could not run or timed out
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self):
        return self.code == 0

    def detail(self, limit=600):
        """Combined output for a UI note, or a short status when there is none."""
        out = (self.stdout + self.stderr).strip()
        if not out:
            out = "done" if self.ok else f"exit code {self.code}"
        return out[-limit:]


class Shell:
    """Runs argv lists with a timeout. Substitute a fake in tests."""

    def run(self, argv, timeout=10):
        try:
            p = subprocess.run([str(a) for a in argv], capture_output=True,
                               text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            return Result(-1, _text(e.stdout), _text(e.stderr) + f"\ntimed out after {timeout} s")
        except (subprocess.SubprocessError, OSError) as e:
            return Result(-1, "", str(e))
        return Result(p.returncode, p.stdout, p.stderr)


def _text(value):
    if value is None:
        return ""
    return value.decode(errors="replace") if isinstance(value, bytes) else value
