import os

from conftest import FakeShell
from rigscope.system.amdgpu import AmdSysfs
from rigscope.system.gpus import Gpus
from rigscope.system.nvidia import parse_apps, parse_gpus
from rigscope.system.shell import Result

NVIDIA = ("0, GPU-aaa, NVIDIA GeForce RTX 3090, 35, 1000, 24576, 55, 120.5, 300.00, 350.00, "
          "100.00, 350.00, 40, 1695, 9751\n"
          "1, GPU-bbb, NVIDIA GeForce RTX 5060 Ti, [N/A], 10, 16311, 33, [N/A], 150.00, 180.00, "
          "150.00, 180.00, [Not Supported], 180, 405\n")


def test_parse_nvidia_rows():
    gpus = parse_gpus(NVIDIA)
    assert [g["index"] for g in gpus] == [0, 1]
    assert gpus[0]["name"] == "NVIDIA GeForce RTX 3090" and gpus[0]["power_w"] == 120.5
    assert gpus[1]["util"] is None and gpus[1]["fan"] is None
    assert parse_gpus("garbage\n") == []


def test_parse_compute_apps():
    assert parse_apps("123, 8000\nbad\n456, x\n") == [(123, 8000)]


def amd_card(root, n, busy=20, vram_used=2 << 30, vram_total=16 << 30, name="AMD Radeon RX 7800 XT"):
    dev = root / f"devices/card{n}"
    hw = dev / "hwmon/hwmon9"
    hw.mkdir(parents=True)
    amdgpu = root / "drivers/amdgpu"
    amdgpu.mkdir(parents=True, exist_ok=True)
    os.symlink(amdgpu, dev / "driver")
    (dev / "gpu_busy_percent").write_text(f"{busy}\n")
    (dev / "mem_info_vram_used").write_text(f"{vram_used}\n")
    (dev / "mem_info_vram_total").write_text(f"{vram_total}\n")
    (dev / "product_name").write_text(name + "\n")
    (dev / "uevent").write_text(f"DRIVER=amdgpu\nPCI_SLOT_NAME=0000:0{n}:00.0\n")
    (hw / "temp1_input").write_text("47000\n")
    (hw / "power1_average").write_text("85000000\n")
    (hw / "power1_cap").write_text("263000000\n")
    (hw / "pwm1").write_text("128\n")
    (hw / "pwm1_max").write_text("255\n")
    (hw / "freq1_input").write_text("2124000000\n")
    drm = root / "class/drm"
    drm.mkdir(parents=True, exist_ok=True)
    (drm / f"card{n}").mkdir()
    os.symlink(dev, drm / f"card{n}" / "device")
    (drm / f"card{n}-DP-1").mkdir()                  # a connector, not a card


def test_amd_sysfs(tmp_path):
    amd_card(tmp_path, 0)
    gpus = AmdSysfs(tmp_path).gpus()
    assert len(gpus) == 1
    g = gpus[0]
    assert g["name"] == "AMD Radeon RX 7800 XT" and g["util"] == 20.0
    assert g["mem_used"] == 2048.0 and g["mem_total"] == 16384.0
    assert g["temp_c"] == 47.0 and g["power_w"] == 85.0 and g["power_limit"] == 263.0
    assert g["fan"] == 50 and g["clock_sm"] == 2124.0
    assert g["uuid"] == "amdgpu-0000:00:00.0"


def test_no_gpus_anywhere(tmp_path):
    gpus = Gpus(FakeShell(), sys_root=tmp_path)
    assert gpus.read() == [] and gpus.compute_apps() == []


def test_mixed_vendors_get_unique_indexes(tmp_path):
    amd_card(tmp_path, 0)
    amd_card(tmp_path, 1, name="AMD Radeon Graphics")
    shell = FakeShell({("nvidia-smi",): Result(0, NVIDIA, "")})
    gpus = Gpus(shell, sys_root=tmp_path).read()
    assert [(g["index"], g["vendor"]) for g in gpus] == [
        (0, "nvidia"), (1, "nvidia"), (2, "amd"), (3, "amd")]
    assert [g["power_settable"] for g in gpus] == [True, True, False, False]


def test_amd_only_is_numbered_from_zero(tmp_path):
    amd_card(tmp_path, 1)
    gpus = Gpus(FakeShell(), sys_root=tmp_path).read()
    assert [g["index"] for g in gpus] == [0]


def test_lost_card_keeps_the_healthy_ones():
    # nvidia-smi exits non-zero when a card is inaccessible but lists the rest
    out = "Unable to determine the device handle for GPU0000:D8:00.0: Unknown Error\n" + \
        NVIDIA.splitlines()[0] + "\n"
    shell = FakeShell({("nvidia-smi",): Result(15, out, "")})
    gpus = Gpus(shell, sys_root="/nonexistent").read()
    assert [g["uuid"] for g in gpus] == ["GPU-aaa"]
