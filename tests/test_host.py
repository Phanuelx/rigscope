"""HostProbe against fake /proc and /sys trees: any CPU, any core count."""

import os

from rigscope.system.host import HostProbe, cpu_name, cpu_times, short_cpu_name


def stat_text(n, busy=0, idle=100):
    lines = [f"cpu  {busy * n} 0 0 {idle * n} 0 0 0 0 0 0"]
    lines += [f"cpu{i} {busy} 0 0 {idle} 0 0 0 0 0 0" for i in range(n)]
    return "\n".join(lines) + "\nintr 0\n"


def make_tree(tmp_path, cores=4, cpuinfo="model name\t: Test CPU\n", sensors=()):
    proc, sys_ = tmp_path / "proc", tmp_path / "sys"
    proc.mkdir()
    (proc / "stat").write_text(stat_text(cores))
    (proc / "cpuinfo").write_text(cpuinfo)
    (proc / "loadavg").write_text("0.50 0.40 0.30 1/100 1\n")
    (proc / "uptime").write_text("3600.5 100.0\n")
    (proc / "meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 250 kB\n"
                                  "SwapTotal: 0 kB\nSwapFree: 0 kB\n")
    for i, (name, temps) in enumerate(sensors):
        hw = sys_ / "class/hwmon" / f"hwmon{i}"
        hw.mkdir(parents=True)
        (hw / "name").write_text(name + "\n")
        for j, t in enumerate(temps, 1):
            (hw / f"temp{j}_input").write_text(f"{int(t * 1000)}\n")
    return HostProbe(proc, sys_, disk_path=str(tmp_path))


def test_any_core_count(tmp_path):
    for n in (1, 4, 88, 256):
        d = tmp_path / str(n)
        d.mkdir()
        probe = make_tree(d, cores=n)
        first = probe.cpu()
        assert first["cores"] == n and first["usage"] is None
        (d / "proc/stat").write_text(stat_text(n, busy=50, idle=150))
        cpu = probe.cpu()
        assert len(cpu["per_core"]) == n
        assert cpu["usage"] == 50.0 and set(cpu["per_core"]) == {50.0}


def test_offline_cores_are_skipped(tmp_path):
    probe = make_tree(tmp_path)
    (tmp_path / "proc/stat").write_text(
        "cpu  1 0 0 9 0\ncpu0 1 0 0 9 0\ncpu2 1 0 0 9 0\ncpu10 1 0 0 9 0\n")
    assert probe.cpu()["cores"] == 3


def test_temperature_from_every_socket(tmp_path):
    probe = make_tree(tmp_path, sensors=[("coretemp", [40, 41]), ("coretemp", [55, 50]),
                                         ("nvme", [70])])
    assert probe.cpu()["temp_c"] == 55.0


def test_amd_and_arm_sensors(tmp_path):
    (tmp_path / "amd").mkdir()
    assert make_tree(tmp_path / "amd", sensors=[("k10temp", [61.5])]).cpu()["temp_c"] == 61.5
    (tmp_path / "arm").mkdir()
    assert make_tree(tmp_path / "arm", sensors=[("cpu_thermal", [48])]).cpu()["temp_c"] == 48.0


def test_thermal_zone_fallback(tmp_path):
    probe = make_tree(tmp_path)
    zone = tmp_path / "sys/class/thermal/thermal_zone0"
    zone.mkdir(parents=True)
    (zone / "type").write_text("x86_pkg_temp\n")
    (zone / "temp").write_text("52000\n")
    assert probe.cpu()["temp_c"] == 52.0


def test_no_sensors_no_crash(tmp_path):
    cpu = make_tree(tmp_path).cpu()
    assert cpu["temp_c"] is None and cpu["freq_mhz"] is None


def test_freq_falls_back_to_cpuinfo(tmp_path):
    probe = make_tree(tmp_path, cpuinfo="model name : X\ncpu MHz : 2400.000\n"
                                        "model name : X\ncpu MHz : 3100.2\n")
    assert probe.cpu()["freq_mhz"] == 3100.0


def test_cpu_names_across_architectures():
    assert cpu_name("model name\t: AMD Ryzen 9 7950X 16-Core Processor\n") == \
        "AMD Ryzen 9 7950X 16-Core Processor"
    arm = "processor\t: 0\nBogoMIPS\t: 108.00\nCPU part\t: 0xd0b\nModel\t: Raspberry Pi 5\n"
    assert cpu_name(arm) == "Raspberry Pi 5"
    assert cpu_name("cpu\t\t: POWER9 (raw), altivec supported\n").startswith("POWER9")
    assert cpu_name("processor\t: 0\nuarch\t\t: sifive,u74-mc\n") == "sifive,u74-mc"
    assert short_cpu_name("Intel(R) Xeon(R) Gold 6152 CPU @ 2.10GHz") == "Xeon Gold 6152"
    assert short_cpu_name("AMD Ryzen 9 7950X 16-Core Processor") == "Ryzen 9 7950X"
    assert short_cpu_name("13th Gen Intel(R) Core(TM) i5-13400F") == "13th Gen i5-13400F"


def test_cpu_times_ignores_garbage():
    t = cpu_times("cpu 1 2 3 4\ncpu0 x y\nintr 5\n")
    assert t == {"cpu": (4, 10)}


def test_memory_and_uptime(tmp_path):
    probe = make_tree(tmp_path)
    mem = probe.memory()
    assert mem["percent"] == 75.0 and mem["swap_total"] == 0
    assert probe.uptime() == 3600.5


def test_disk_counts_physical_devices_only(tmp_path):
    probe = make_tree(tmp_path)
    block = tmp_path / "sys/block"
    for name, physical in (("nvme0n1", True), ("vda", True), ("mmcblk0", True),
                           ("loop0", False), ("dm-0", False), ("zram0", False)):
        (block / name).mkdir(parents=True)
        if physical:
            (block / name / "device").mkdir()
    rows = ["259 0 nvme0n1 1 0 100 0 1 0 200 0 0 0 0",
            "259 1 nvme0n1p1 1 0 100 0 1 0 200 0 0 0 0",       # partition: not counted
            "253 0 vda 1 0 10 0 1 0 20 0 0 0 0",
            "179 0 mmcblk0 1 0 1 0 1 0 2 0 0 0 0",
            "7 0 loop0 1 0 999 0 1 0 999 0 0 0 0",
            "253 1 dm-0 1 0 999 0 1 0 999 0 0 0 0"]
    (tmp_path / "proc/diskstats").write_text("\n".join(rows) + "\n")
    assert probe.disk_counters() == (111 * 512, 222 * 512)


def test_net_picks_busiest_interface(tmp_path):
    probe = make_tree(tmp_path)
    net = tmp_path / "sys/class/net"

    def nic(name, rx, tx, state="up"):
        d = net / name / "statistics"
        d.mkdir(parents=True, exist_ok=True)
        (d / "rx_bytes").write_text(f"{rx}\n")
        (d / "tx_bytes").write_text(f"{tx}\n")
        (net / name / "operstate").write_text(state + "\n")

    nic("lo", 0, 0)
    nic("eth0", 0, 0)
    nic("wlan0", 0, 0)
    nic("docker0", 0, 0, state="down")
    probe.disk()
    nic("eth0", 1000, 0)
    nic("wlan0", 50_000, 10_000)
    nic("docker0", 10**9, 0, state="down")
    d = probe.disk()
    assert d["iface"] == "wlan0" and d["rx_bps"] > 0


def test_missing_proc_and_sys(tmp_path):
    probe = HostProbe(tmp_path / "nope", tmp_path / "nope", disk_path=os.sep)
    cpu = probe.cpu()
    assert cpu["per_core"] == [] and cpu["usage"] is None
    assert probe.memory()["total"] == 0
    assert probe.disk()["iface"] == ""
    assert probe.uptime() == 0.0
