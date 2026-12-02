import threading
import time

from conftest import FakeGpus, FakeHost, FakeLlama, FakeProcs, FakeShell, FakeSystemd, gpu
from rigscope.rig import Rig


def test_one_sample_serves_every_reader(rig, fakes):
    rig.collector.start()
    deadline = time.time() + 2
    while rig.collector.latest().get("seq", 0) < 1 and time.time() < deadline:
        time.sleep(0.01)
    reads = fakes["gpus"].reads
    for _ in range(20):                      # twenty tabs polling
        rig.stats()
    assert fakes["gpus"].reads <= reads + 1  # no nvidia-smi per request


def test_history_is_capped_and_follows_cards(tmp_path):
    from conftest import make_settings
    s = make_settings(tmp_path, telemetry__history_points=3)
    gpus = FakeGpus([gpu(0, "A"), gpu(1, "B")])
    r = Rig(s, shell=FakeShell(), systemd=FakeSystemd(), gpus=gpus, host=FakeHost(),
            procs=FakeProcs(), llama=FakeLlama())
    for _ in range(5):
        snap = r.collector.sample()
    assert [len(h) for h in snap["gpu_hist"]] == [3, 3]

    gpus.list = [gpu(1, "B")]               # card 0 disappeared
    snap = r.collector.sample()
    assert len(snap["gpu_hist"]) == 1 and len(snap["gpu_hist"][0]) == 3


def test_history_only_records_when_due(rig):
    rig.collector.sample(record_history=True)
    rig.collector.sample(record_history=False)
    snap = rig.collector.sample(record_history=False)
    assert [len(h) for h in snap["gpu_hist"]] == [1, 1]


def test_failing_probe_does_not_break_snapshot(rig, fakes):
    def boom():
        raise RuntimeError("nvidia-smi exploded")
    fakes["gpus"].read = boom
    snap = rig.collector.sample()
    assert snap["gpus"] == [] and snap["cpu"]["cores"] == 4


def test_wait_wakes_on_new_snapshot(rig):
    rig.collector.sample()
    got = {}

    def reader():
        got["v"] = rig.collector.wait(1, timeout=2)

    t = threading.Thread(target=reader)
    t.start()
    time.sleep(0.05)
    rig.collector.sample()
    t.join(2)
    assert got["v"][0] == 2


def test_wait_times_out(rig):
    rig.collector.sample()
    assert rig.collector.wait(1, timeout=0.01) is None


def test_watchers_switch_to_fast_schedule(rig):
    c = rig.collector
    assert not c.watched()
    with c.subscription():
        assert c.watched() and c.subscribers == 1
    assert c.subscribers == 0
    c.latest()                              # an /api/stats reader
    assert c.watched()


def test_action_change_pokes_collector(rig):
    rig.collector._wake.clear()
    rig.actions.run("model_stop")
    rig.actions.join(5)
    assert rig.collector._wake.is_set()


def test_stop_ends_waiters(rig):
    rig.collector.start()
    rig.collector.stop()
    assert rig.collector.stopped
    assert rig.collector.wait(10**9, timeout=1) is None


def test_failed_read_keeps_traces(rig, fakes):
    for _ in range(4):
        rig.collector.sample()
    fakes["gpus"].list = []                 # nvidia-smi timed out once
    rig.collector.sample()
    fakes["gpus"].list = [gpu(0, "A"), gpu(1, "B")]
    snap = rig.collector.sample()
    assert [len(h) for h in snap["gpu_hist"]] == [5, 5]


def test_missing_card_dropped_after_a_few_beats(rig, fakes):
    from rigscope.collector import MISSING_BEATS
    rig.collector.sample()
    fakes["gpus"].list = [gpu(1, "B")]
    for _ in range(MISSING_BEATS - 1):
        rig.collector.sample()
    assert "GPU-0" in rig.collector._hist
    rig.collector.sample()
    assert "GPU-0" not in rig.collector._hist


def test_stream_slots_are_capped_atomically(rig):
    c = rig.collector
    c.max_streams = 2
    a, b = c.try_subscribe(), c.try_subscribe()
    assert a and b and c.try_subscribe() is None
    a.release()
    a.release()                              # idempotent
    assert c.subscribers == 1
    assert c.try_subscribe() is not None


def test_idle_beat_reads_only_gpus(rig, fakes):
    rig.collector.record_gpus()
    assert fakes["host"].calls == 0 and fakes["gpus"].reads == 1
    assert fakes["llama"].bases == []


def test_first_reader_after_idle_gets_fresh_snapshot(rig, fakes):
    clock = [100.0]
    c = rig.collector
    c.clock = lambda: clock[0]
    c.sample()
    c._thread = threading.Thread(target=lambda: None)   # pretend the loop is running
    c._thread.is_alive = lambda: True
    seq = c.latest()["seq"]
    assert seq == 1                          # recent: served from the cache
    clock[0] += 60                           # nobody watched for a minute
    assert c.latest()["seq"] == 2
    c._thread = None
