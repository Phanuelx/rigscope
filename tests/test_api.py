import pytest

from rigscope import create_app


@pytest.fixture()
def client(rig):
    return create_app(testing=True, rig=rig).test_client()


def test_index_renders(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"Local inference rig" in r.data
    assert b'type="module" src="/static/js/main.js' in r.data
    assert b'id="gpus"' in r.data          # cards are built per detected GPU
    for el in (b'class="summary"', b'id="view-compact"', b'id="pl-apply"', b'class="danger-zone"'):
        assert el in r.data


def test_static_assets(client):
    css = client.get("/static/app.css")
    assert css.status_code == 200 and b"--ink" in css.data
    js = client.get("/static/js/main.js")
    assert js.status_code == 200 and b"live(" in js.data
    assert js.headers["Cache-Control"] == "no-cache"
    for name in ("api", "util", "gpus", "gpu-art", "trace", "summary", "system", "power",
                 "control", "presets", "fx"):
        assert client.get(f"/static/js/{name}.js").status_code == 200, name
    for design in ("rtx3090", "rtx3060", "rtx5060ti"):
        r = client.get(f"/static/js/designs/{design}.js")
        assert r.status_code == 200 and b"decorate" in r.data, design
    assert client.get("/static/gpu-designs.html").status_code == 200


def test_build_and_versions(client):
    assert client.get("/api/build").get_json()["build"]


def test_stats_shape(client):
    data = client.get("/api/stats").get_json()
    for key in ("cpu", "mem", "disk", "gpus", "gpu_hist",
                "llm", "services", "action", "power_installed", "seq"):
        assert key in data
    assert {"model", "harness", "llm"} <= data["services"].keys()
    assert [g["index"] for g in data["gpus"]] == [0, 1]
    assert len(data["gpu_hist"]) == 2
    assert data["gpus"][0]["saved"] is False


def test_models_and_presets(client):
    models = client.get("/api/models").get_json()
    assert {"models", "mmproj", "modes", "spec_types", "cache_types"} <= models.keys()
    presets = client.get("/api/presets").get_json()
    assert "presets" in presets and "active" in presets


def test_preset_save_and_launch(client, rig, fakes):
    r = client.post("/api/preset", json={"name": "demo", "model": "/m.gguf"})
    assert r.status_code == 200 and r.get_json()["preset"]["name"] == "demo"
    r = client.post("/api/launch", json={"name": "demo"})
    assert r.status_code == 200
    assert fakes["systemd"].acts == [("start", "llm@demo.service")]


def test_launch_refuses_busy_vram(client, fakes):
    fakes["gpus"].apps = [(4242, 8000)]
    fakes["procs"].names = {4242: "python3"}
    client.post("/api/preset", json={"name": "demo", "model": "/m.gguf"})
    r = client.post("/api/launch", json={"name": "demo"})
    assert r.status_code == 409
    assert r.get_json()["conflicts"][0]["process"] == "python3"
    assert fakes["systemd"].acts == []


def test_bad_bodies_are_rejected(client):
    assert client.post("/api/preset", data="nope").status_code == 400
    assert client.post("/api/action", json={"action": "rm -rf"}).status_code == 400
    assert client.post("/api/power", json={"limits": [1]}).status_code == 400
    assert client.post("/api/stop", json={}).status_code == 400


def test_action_runs_in_background(client, rig):
    r = client.post("/api/action", json={"action": "model_start"})
    assert r.status_code == 200
    rig.actions.join(5)
    action = client.get("/api/stats").get_json()["action"]
    assert action["running"] is False and action["label"] == "model_start"
    assert action["ok"] is False and "configured" in action["detail"]


def test_unknown_api_returns_json(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.is_json
