import importlib.util
from pathlib import Path


def load_helper():
    path = Path(__file__).resolve().parents[1] / "tools" / "nvidia_power.py"
    spec = importlib.util.spec_from_file_location("nvidia_power", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GPU = {"index": 0, "min_w": 100.0, "max_w": 180.0}


def test_watts_within_range():
    helper = load_helper()
    assert helper.watts_error(GPU, 100) is None
    assert helper.watts_error(GPU, 160) is None
    assert helper.watts_error(GPU, 180) is None


def test_watts_outside_range():
    helper = load_helper()
    assert "outside the supported range" in helper.watts_error(GPU, 99)
    assert "outside the supported range" in helper.watts_error(GPU, 181)


def test_watts_without_range():
    helper = load_helper()
    err = helper.watts_error({"index": 1, "min_w": None, "max_w": None}, 120)
    assert "settable" in err


# ------------------------------------------------- unprivileged client side ---
import json  # noqa: E402

from conftest import FakeShell, gpu, make_settings  # noqa: E402
from rigscope.power import PowerControl  # noqa: E402
from rigscope.system.shell import Result  # noqa: E402


def control(tmp_path, answers=None, installed=True):
    helper = tmp_path / "nvidia-power"
    if installed:
        helper.write_text("")
    s = make_settings(tmp_path, power__helper=str(helper),
                      power__state=str(tmp_path / "limits.json"))
    shell = FakeShell(answers)
    return PowerControl(s, shell), shell


def test_apply_requires_helper(tmp_path):
    pc, _ = control(tmp_path, installed=False)
    ok, detail = pc.apply({"0": 120})
    assert not ok and "not installed" in detail


def test_apply_calls_helper_through_sudo(tmp_path):
    pc, shell = control(tmp_path, {("sudo",): Result(0, "GPU 0: 120 W\n", "")})
    ok, detail = pc.apply({"0": "120.4"}, reset=[1])
    assert ok and "GPU 0: 120 W" in detail
    helper = str(tmp_path / "nvidia-power")
    assert shell.calls == [["sudo", "-n", helper, "reset", "1"],
                           ["sudo", "-n", helper, "set", "0", "120"]]


def test_password_prompt_points_at_installer(tmp_path):
    pc, _ = control(tmp_path, {("sudo",): Result(1, "", "sudo: a password is required")})
    ok, detail = pc.apply({"0": 120})
    assert not ok and "install-power-control.sh" in detail


def test_bad_wattage(tmp_path):
    pc, _ = control(tmp_path)
    assert pc.apply({"0": "lots"})[0] is False


def test_annotate_adds_saved_targets(tmp_path):
    pc, _ = control(tmp_path)
    (tmp_path / "limits.json").write_text(json.dumps({"gpus": {"GPU-0": {"limit_w": 150}}}))
    g0, g1 = pc.annotate([gpu(0, "A"), gpu(1, "B")])
    assert g0["target_w"] == 150 and g0["saved"] is True
    assert g1["target_w"] is None and g1["saved"] is False
