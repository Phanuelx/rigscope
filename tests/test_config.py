from pathlib import Path

from rigscope import config
from rigscope.config import DEFAULTS, Settings, load_config


def test_missing_file_uses_defaults(tmp_path):
    cfg = load_config(tmp_path / "missing.toml")
    assert cfg["server"] == DEFAULTS["server"]
    assert cfg["llama"]["default_port"] == DEFAULTS["llama"]["default_port"]


def test_partial_override_keeps_other_defaults(tmp_path):
    p = tmp_path / "rigscope.toml"
    p.write_text('[server]\nport = 9999\n\n[model]\nunit = "m"\n')
    cfg = load_config(p)
    assert cfg["server"]["port"] == 9999
    assert cfg["server"]["host"] == DEFAULTS["server"]["host"]
    assert cfg["model"]["unit"] == "m"
    assert cfg["harness"] == DEFAULTS["harness"]


def test_invalid_toml_falls_back(tmp_path):
    p = tmp_path / "bad.toml"
    p.write_text("this is not toml [[[")
    assert load_config(p) == DEFAULTS


def test_settings_from_home_file_and_env(tmp_path):
    (tmp_path / "rigscope.toml").write_text('[server]\nport = 9001\n[paths]\nmodels = "/data/m"\n')
    s = Settings.load(environ={"RIGSCOPE_HOME": str(tmp_path), "RIGSCOPE_HOST": "0.0.0.0"})
    assert s.home == tmp_path and s.port == 9001 and s.host == "0.0.0.0"
    assert s.models_dir == Path("/data/m") and s.presets_dir == tmp_path / "presets"
    assert s.server_url == "http://127.0.0.1:9001"     # local clients, not 0.0.0.0
    s = Settings.load(environ={"RIGSCOPE_HOME": str(tmp_path), "RIGSCOPE_PORT": "7000"})
    assert s.port == 7000


def test_newest_llama_build_wins(tmp_path):
    for b in ("llama-b9000", "llama-b12611", "llama-b999"):
        (tmp_path / "bin" / b).mkdir(parents=True)
        (tmp_path / "bin" / b / "llama-server").write_text("")
    s = Settings.load(environ={"RIGSCOPE_HOME": str(tmp_path)})
    assert s.llama_server == tmp_path / "bin/llama-b12611/llama-server"


def test_legacy_constants_still_resolve(monkeypatch, tmp_path):
    monkeypatch.setenv("RIGSCOPE_HOME", str(tmp_path))
    config.default_settings.cache_clear()
    try:
        assert config.RIGSCOPE_HOME == tmp_path
        assert config.PORT == DEFAULTS["server"]["port"]
        assert config.STOP_UNITS == tuple(DEFAULTS["stop"]["units"])
        assert config.BUILD and "server" in config.ICONS
    finally:
        config.default_settings.cache_clear()
