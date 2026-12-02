"""One background sampler whose snapshots every client shares.

Before, every open tab polled /api/stats and every poll ran nvidia-smi,
several systemctl calls and two HTTP probes, so the cost grew with the number
of tabs, CPU % was measured over whatever gap two tabs happened to leave, and a
second thread ran nvidia-smi again for the traces. Now one thread samples:

* every ``interval_seconds`` (2 s) while someone is watching (a live stream is
  open or /api/stats was read recently),
* while nobody watches, only the GPUs are read, every ``sample_seconds`` (5 s,
  the spacing of the trace points), so the traces are populated on page load
  without probing systemd and llama.cpp around the clock,
* at once after ``poke()`` (an action started or finished).

Readers get the latest snapshot (``latest()``) or block until a newer one
exists (``wait()``), which is what the /api/stream endpoint does.
"""

import contextlib
import logging
import threading
import time

log = logging.getLogger(__name__)

EMPTY_CPU = {"name": "", "short_name": "", "cores": 0, "usage": None, "per_core": [],
             "freq_mhz": None, "temp_c": None, "load": []}
EMPTY_MEM = {"total": 0, "used": 0, "available": 0, "percent": 0,
             "swap_total": 0, "swap_used": 0, "swap_percent": 0}
EMPTY_DISK = {"total": 0, "used": 0, "free": 0, "percent": 0, "read_bps": 0.0,
              "write_bps": 0.0, "rx_bps": 0.0, "tx_bps": 0.0, "iface": ""}
EMPTY_STATUS = {
    "llm": {"health": False, "ctx": None, "model": None, "metrics": {}, "mode": None,
            "unit_ctx": None, "preset": None, "endpoint": ""},
    "services": {"model": {"active": False, "enabled": False},
                 "harness": {"active": False, "enabled": False},
                 "llm": {"active": False}},
}
WATCH_SECONDS = 10.0     # /api/stats readers count as watching for this long
MISSING_BEATS = 3        # history beats a card may be absent before its trace is dropped


class StreamSlot:
    """One counted live connection; release() is safe to call more than once."""

    def __init__(self, collector):
        self._collector = collector
        self._released = False
        self._lock = threading.Lock()

    def release(self):
        with self._lock:
            if self._released:
                return
            self._released = True
        self._collector._release()


class Collector:
    def __init__(self, settings, *, host, gpus, power, runtime, clock=time.monotonic):
        self.interval = settings.interval_seconds
        self.sample_seconds = settings.sample_seconds
        self.idle_interval = max(settings.sample_seconds, settings.interval_seconds)
        self.history_points = settings.history_points
        self.max_streams = settings.max_streams
        self.host, self.gpus, self.power, self.runtime = host, gpus, power, runtime
        self.clock = clock

        self._cond = threading.Condition()
        self._seq = 0
        self._snap = None
        self._hist = {}                  # gpu uuid -> [[util, temp], ...]
        self._missing = {}               # gpu uuid -> beats it has been absent
        self._snap_at = None             # clock() of the last full snapshot
        self._sample_lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._subscribers = 0
        self._touched = None

    # ------------------------------------------------------------ sampling ---
    @staticmethod
    def _safe(fn, default):
        try:
            return fn()
        except Exception:                # one failing probe must not stop the rest
            log.exception("probe %s failed", getattr(fn, "__qualname__", fn))
            return default

    @staticmethod
    def _key(g):
        return g.get("uuid") or f"#{g.get('index')}"

    def _record_history(self, gpus):
        if not gpus:
            return                       # a failed read is not "every card is gone"
        seen = set()
        for g in gpus:
            key = self._key(g)
            seen.add(key)
            self._missing.pop(key, None)
            ring = self._hist.setdefault(key, [])
            ring.append([g.get("util") or 0.0, g.get("temp_c") or 0.0])
            del ring[:-self.history_points]
        for key in list(self._hist):     # cards that went away (for a while)
            if key not in seen:
                self._missing[key] = self._missing.get(key, 0) + 1
                if self._missing[key] >= MISSING_BEATS:
                    del self._hist[key]
                    del self._missing[key]

    def record_gpus(self):
        """Idle beat: read the GPUs for the traces only."""
        with self._sample_lock:
            self._record_history(self._safe(self.gpus.read, []))

    def sample(self, record_history=True):
        """Take one snapshot now and publish it. Returns the snapshot."""
        with self._sample_lock:
            host = self.host
            snap = {
                "time": time.time(),
                "host": self._safe(host.hostname, ""),
                "uptime": self._safe(host.uptime, 0.0),
                "cpu": self._safe(host.cpu, EMPTY_CPU),
                "mem": self._safe(host.memory, EMPTY_MEM),
                "disk": self._safe(host.disk, EMPTY_DISK),
            }
            gpus = self._safe(self.gpus.read, [])
            gpus = self._safe(lambda: self.power.annotate(gpus), gpus)
            if record_history or not self._hist:
                self._record_history(gpus)
            snap["gpus"] = gpus
            snap["gpu_hist"] = [list(self._hist.get(self._key(g), [])) for g in gpus]
            snap["power_installed"] = self._safe(self.power.installed, False)
            snap.update(self._safe(self.runtime.status, EMPTY_STATUS))
            with self._cond:
                self._seq += 1
                snap["seq"] = self._seq
                self._snap = snap
                self._snap_at = self.clock()
                self._cond.notify_all()
            return snap

    # ------------------------------------------------------------- reading ---
    @property
    def stopped(self):
        """True once stop() was called (open streams should end)."""
        return self._stop.is_set()

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def latest(self):
        """The newest snapshot; a fresh one if the last is older than two intervals.

        Without the background thread every call samples (tests, scripts).
        """
        now = self.clock()
        self._touched = now
        if not self.running:
            return self.sample()
        with self._cond:
            snap, at = self._snap, self._snap_at
        if snap is None or at is None or now - at > 2 * self.interval:
            snap = self.sample(record_history=False)   # first reader after an idle spell
            self.poke()                                # and switch to the fast schedule
        return snap

    def wait(self, after_seq, timeout):
        """Block until a snapshot newer than ``after_seq`` exists.

        Returns (seq, snapshot), or None on timeout or shutdown.
        """
        with self._cond:
            ok = self._cond.wait_for(
                lambda: self._seq > after_seq or self._stop.is_set(), timeout)
            if not ok or self._stop.is_set() or self._snap is None:
                return None
            return self._seq, self._snap

    def try_subscribe(self):
        """Claim a live-connection slot, or None when ``max_streams`` are open.

        Checked and counted in one step, so clients reconnecting together after
        a restart cannot overshoot the cap.
        """
        with self._cond:
            if self._subscribers >= self.max_streams:
                return None
            self._subscribers += 1
            first = self._subscribers == 1
        if first:
            self.poke()                  # switch to the fast schedule now
        return StreamSlot(self)

    def _release(self):
        with self._cond:
            self._subscribers = max(0, self._subscribers - 1)

    @contextlib.contextmanager
    def subscription(self):
        """A slot for the duration of a ``with`` block (ignores the cap)."""
        with self._cond:
            self._subscribers += 1
        slot = StreamSlot(self)
        self.poke()
        try:
            yield slot
        finally:
            slot.release()

    @property
    def subscribers(self):
        return self._subscribers

    # ---------------------------------------------------------- scheduling ---
    def watched(self):
        if self._subscribers > 0:
            return True
        t = self._touched
        return t is not None and self.clock() - t < WATCH_SECONDS

    def poke(self):
        """Sample as soon as possible (after an action changed something)."""
        self._wake.set()

    def start(self):
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="rigscope-collector",
                                        daemon=True)
        self._thread.start()

    def stop(self, timeout=5.0):
        self._stop.set()
        self._wake.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    def _loop(self):
        next_hist = self.clock()
        while not self._stop.is_set():
            now = self.clock()
            due = now >= next_hist
            if self.watched():
                self._safe(lambda: self.sample(record_history=due), None)
            elif due:
                self._safe(self.record_gpus, None)
            if due:
                next_hist += self.sample_seconds
                if next_hist <= now:          # fell behind (slow probe): restart the beat
                    next_hist = now + self.sample_seconds
            interval = self.interval if self.watched() else self.idle_interval
            deadline = min(now + interval, next_hist)
            self._wake.wait(max(0.0, deadline - self.clock()))
            self._wake.clear()
