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
