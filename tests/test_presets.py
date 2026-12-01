import json

import pytest

from rigscope import presets


def test_valid_name():
    assert presets.valid_name("qwen3.8-27b")
    assert not presets.valid_name("../etc/passwd")
    assert not presets.valid_name("")


def test_preset_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(presets, "PRESET_DIR", tmp_path)
    cfg = {"name": "demo", "model": "/models/x.gguf", "port": 8080,
           "ctx": 8192, "reasoning": "low"}
    saved = presets.save_preset(cfg)
    assert saved["name"] == "demo"
    assert json.loads((tmp_path / "demo.json").read_text())["ctx"] == 8192
    loaded = presets.load_preset("demo")
    assert loaded["model"] == "/models/x.gguf"
    assert loaded["reasoning"] == "low"


def test_unknown_fields_are_dropped(tmp_path, monkeypatch):
    monkeypatch.setattr(presets, "PRESET_DIR", tmp_path)
    presets.save_preset({"name": "demo", "model": "/m.gguf", "nonsense": 1})
    assert "nonsense" not in presets.load_preset("demo")


def test_build_argv_basics():
    argv = presets.build_argv({"model": "/models/x.gguf", "ctx": 4096, "port": 8080})
    assert argv[0] == str(presets.LLAMA_SERVER)
    assert argv[argv.index("--model") + 1] == "/models/x.gguf"
    assert argv[argv.index("--ctx-size") + 1] == "4096"
    assert "--split-mode" in argv and "layer" in argv


def test_build_argv_per_preset_binary():
    argv = presets.build_argv({"model": "/m.gguf", "binary": "/opt/llama-server"})
    assert argv[0] == "/opt/llama-server"


def test_env_for_uses_binary_dir():
    env = presets.env_for({"binary": "/opt/llama/llama-server"})
    assert "/opt/llama" in env["LD_LIBRARY_PATH"].split(":")


def test_default_port_comes_from_config(monkeypatch):
    monkeypatch.setattr(presets.config, "DEFAULT_LLAMA_PORT", 9123)
    assert presets._defaults()["port"] == 9123
