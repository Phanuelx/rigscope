import json

import pytest

from conftest import make_settings
from rigscope import presets
from rigscope.presets import PresetStore


@pytest.fixture()
def store(tmp_path):
    return PresetStore(make_settings(tmp_path))


def test_valid_name():
    assert presets.valid_name("qwen3.8-27b")
    assert not presets.valid_name("../etc/passwd")
    assert not presets.valid_name("")


def test_preset_roundtrip(store, tmp_path):
    cfg = {"name": "demo", "model": "/models/x.gguf", "port": 8080,
           "ctx": 8192, "reasoning": "low"}
    saved = store.save(cfg)
    assert saved["name"] == "demo"
    assert json.loads((tmp_path / "presets" / "demo.json").read_text())["ctx"] == 8192
    loaded = store.load("demo")
    assert loaded["model"] == "/models/x.gguf"
    assert loaded["reasoning"] == "low"
    assert [p["name"] for p in store.list()] == ["demo"]


def test_unknown_fields_are_dropped(store):
    store.save({"name": "demo", "model": "/m.gguf", "nonsense": 1})
    assert "nonsense" not in store.load("demo")


def test_build_argv_basics(store):
    argv = store.build_argv({"model": "/models/x.gguf", "ctx": 4096, "port": 8080})
    assert argv[0] == str(store.settings.llama_server)
    assert argv[argv.index("--model") + 1] == "/models/x.gguf"
    assert argv[argv.index("--ctx-size") + 1] == "4096"
    assert "--split-mode" in argv and "layer" in argv


def test_threads_and_split_default_to_auto(store):
    argv = store.build_argv({"model": "/m.gguf", "mode": "tensor"})
    assert "--threads" not in argv           # llama.cpp picks for this CPU
    assert "--tensor-split" not in argv      # llama.cpp splits across every GPU
    argv = store.build_argv({"model": "/m.gguf", "mode": "tensor", "threads": 24,
                             "tensor_split": "1,1,1,1"})
    assert argv[argv.index("--threads") + 1] == "24"
    assert argv[argv.index("--tensor-split") + 1] == "1,1,1,1"


def test_build_argv_per_preset_binary(store):
    argv = store.build_argv({"model": "/m.gguf", "binary": "/opt/llama-server"})
    assert argv[0] == "/opt/llama-server"


def test_env_for_uses_binary_dir(store):
    env = store.env_for({"binary": "/opt/llama/llama-server"})
    assert "/opt/llama" in env["LD_LIBRARY_PATH"].split(":")


def test_default_port_comes_from_settings(tmp_path):
    store = PresetStore(make_settings(tmp_path, llama__default_port=9123))
    assert store.defaults()["port"] == 9123


def test_scan_models_caches_headers(store, tmp_path, monkeypatch):
    models = tmp_path / "models"
    models.mkdir()
    (models / "a.gguf").write_bytes(b"GGUF" + b"\0" * 32)
    calls = []
    real = presets.model_info
    monkeypatch.setattr(presets, "model_info", lambda p: calls.append(p) or real(p))
    assert [m["name"] for m in store.scan_models()] == ["a.gguf"]
    store.scan_models()
    assert len(calls) == 1


def test_legacy_module_api(monkeypatch, tmp_path):
    monkeypatch.setenv("RIGSCOPE_HOME", str(tmp_path))
    presets.default_settings.cache_clear()
    presets.default_store.cache_clear()
    try:
        assert presets.PRESET_DIR == tmp_path / "presets"
        presets.save_preset({"name": "old", "model": "/m.gguf"})
        assert presets.load_preset("old")["model"] == "/m.gguf"
        assert presets.build_argv({"model": "/m.gguf"})[0] == str(presets.LLAMA_SERVER)
    finally:
        presets.default_settings.cache_clear()
        presets.default_store.cache_clear()


def test_llmcfg_shim_names(monkeypatch, tmp_path):
    monkeypatch.setenv("RIGSCOPE_HOME", str(tmp_path))
    presets.default_settings.cache_clear()
    try:
        import llmcfg
        assert llmcfg.PRESET_DIR == tmp_path / "presets"
        assert llmcfg.MODEL_DIRS == [tmp_path / "models"]
        assert callable(llmcfg.build_argv)
    finally:
        presets.default_settings.cache_clear()
