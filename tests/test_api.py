import pytest

from rigscope import create_app


@pytest.fixture()
def client():
    return create_app(testing=True).test_client()


def test_index_renders(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"Local inference rig" in r.data


def test_static_assets(client):
    css = client.get("/static/app.css")
    assert css.status_code == 200 and b"--ink" in css.data
    js = client.get("/static/app.js")
    assert js.status_code == 200 and b"RIG_HOME" in js.data


def test_build_and_versions(client):
    assert client.get("/api/build").get_json()["build"]


def test_stats_shape(client):
    data = client.get("/api/stats").get_json()
    for key in ("cpu", "mem", "disk", "gpus", "gpu_hist",
                "llm", "services", "action", "power_installed"):
        assert key in data
    assert {"model", "harness", "llm"} <= data["services"].keys()


def test_models_and_presets(client):
    models = client.get("/api/models").get_json()
    assert {"models", "mmproj", "modes", "spec_types", "cache_types"} <= models.keys()
    presets = client.get("/api/presets").get_json()
    assert "presets" in presets and "active" in presets


def test_unknown_api_returns_json(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.is_json
