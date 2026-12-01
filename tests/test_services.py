from rigscope import services


def _record(monkeypatch):
    calls = []

    def fake(unit, verb):
        calls.append((unit, verb))
        return True, "ok"

    monkeypatch.setattr(services, "_svc_action", fake)
    return calls


def test_model_action_prefers_active_preset(monkeypatch):
    monkeypatch.setattr(services, "active_preset", lambda: "demo")
    calls = _record(monkeypatch)
    assert services.model_action("restart") == (True, "ok")
    assert calls == [(f"{services.config.PRESET_UNIT_PREFIX}demo.service", "restart")]


def test_model_action_uses_configured_unit(monkeypatch):
    monkeypatch.setattr(services, "active_preset", lambda: None)
    monkeypatch.setattr(services.config, "MODEL_UNIT", "my-model")
    monkeypatch.setattr(services.config, "DEFAULT_PRESET", "")
    calls = _record(monkeypatch)
    services.model_action("start")
    assert calls == [("my-model.service", "start")]


def test_model_action_uses_default_preset(monkeypatch):
    monkeypatch.setattr(services, "active_preset", lambda: None)
    monkeypatch.setattr(services.config, "DEFAULT_PRESET", "starter")
    calls = _record(monkeypatch)
    services.model_action("start")
    assert calls == [(f"{services.config.PRESET_UNIT_PREFIX}starter.service", "start")]


def test_model_action_unconfigured(monkeypatch):
    monkeypatch.setattr(services, "active_preset", lambda: None)
    monkeypatch.setattr(services.config, "MODEL_UNIT", "")
    monkeypatch.setattr(services.config, "DEFAULT_PRESET", "")
    ok, detail = services.model_action("start")
    assert ok is False and "configured" in detail


def test_harness_action_unconfigured(monkeypatch):
    monkeypatch.setattr(services.config, "HARNESS_UNIT", "")
    assert services.harness_action("start")[0] is False
