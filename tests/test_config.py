from rigscope.config import DEFAULTS, load_config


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
