import signal

from conftest import FakeGpus, FakeLlama, FakeProcs, FakeShell, FakeSystemd, make_settings
from rigscope.presets import PresetStore
from rigscope.services import Runtime


def runtime(tmp_path, systemd=None, procs=None, llama=None, **settings):
    s = make_settings(tmp_path, **settings)
    return Runtime(s, shell=FakeShell(), systemd=systemd or FakeSystemd(),
                   presets=PresetStore(s), llama=llama or FakeLlama(),
                   procs=procs or FakeProcs(), gpus=FakeGpus(), sleep=lambda _s: None)


def test_model_action_prefers_active_preset(tmp_path):
    sd = FakeSystemd(active={"llm@demo.service"})
    rt = runtime(tmp_path, systemd=sd)
    assert rt.model_action("restart") == (True, "ok")
    assert sd.acts == [("restart", "llm@demo.service")]


def test_model_action_uses_configured_unit(tmp_path):
    sd = FakeSystemd()
    runtime(tmp_path, systemd=sd, model__unit="my-model").model_action("start")
    assert sd.acts == [("start", "my-model")]


def test_model_action_uses_default_preset(tmp_path):
    sd = FakeSystemd()
    runtime(tmp_path, systemd=sd, model__default_preset="starter").model_action("start")
    assert sd.acts == [("start", "llm@starter.service")]


def test_model_action_unconfigured(tmp_path):
    ok, detail = runtime(tmp_path).model_action("start")
    assert ok is False and "configured" in detail


def test_harness_action_unconfigured(tmp_path):
    assert runtime(tmp_path).harness_action("start")[0] is False


def test_preset_names_with_dots(tmp_path):
    sd = FakeSystemd(active={"llm@qwen3.8-27b.service"})
    assert runtime(tmp_path, systemd=sd).active_preset() == "qwen3.8-27b"


def test_status_uses_preset_port_and_mode(tmp_path):
    sd = FakeSystemd(active={"llm@demo.service"})
    llama = FakeLlama(health=True)
    rt = runtime(tmp_path, systemd=sd, llama=llama)
    rt.presets.save({"name": "demo", "model": "/m.gguf", "port": 9001, "mode": "tensor",
                     "ctx": 8192})
    st = rt.status()
    assert llama.bases == ["http://127.0.0.1:9001"]
    assert st["llm"]["preset"] == "demo" and st["llm"]["mode"] == "tensor"
    assert st["llm"]["unit_ctx"] == 8192 and st["services"]["llm"]["active"] is True


def test_stop_all_stops_units_and_processes(tmp_path):
    sd = FakeSystemd(running=["llm@demo.service", "llm-dashboard.service",
                              "vllm-x.service", "sshd.service"])

    class Procs(FakeProcs):
        def matching(self, markers, skip=()):
            return [(4242, "llama-server --model x")]

    procs = Procs()
    ok, detail = runtime(tmp_path, systemd=sd, procs=procs).stop_all()
    assert ok
    assert sd.acts == [("stop", "llm@demo.service"), ("stop", "vllm-x.service")]
    assert (4242, signal.SIGTERM) in procs.signals and (4242, signal.SIGKILL) in procs.signals
    assert "stopped llm@demo, vllm-x" in detail


def test_ctx_script_missing(tmp_path):
    ok, detail = runtime(tmp_path).ctx("fast")
    assert not ok and "not found" in detail


def test_status_asks_systemd_once(tmp_path):
    calls = []

    class Counting(FakeSystemd):
        def units(self, pattern=None, state="active"):
            calls.append(pattern)
            return super().units(pattern, state)

    runtime(tmp_path, systemd=Counting()).status()
    assert len(calls) == 1


def test_preset_named_like_a_unit_type(tmp_path):
    sd = FakeSystemd()
    rt = runtime(tmp_path, systemd=sd)
    rt.presets.save({"name": "x.path", "model": "/m.gguf"})
    rt.launch("x.path")
    assert sd.acts == [("start", "llm@x.path.service")]
