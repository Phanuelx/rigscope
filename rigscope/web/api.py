"""JSON API used by the frontend (and the desktop shell)."""

from flask import Blueprint, jsonify, request

from .. import presets as preset_mod
from . import current_rig
from .assets import build_id

bp = Blueprint("api", __name__, url_prefix="/api")


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@bp.get("/build")
def build():
    return jsonify(build=build_id())


@bp.get("/stats")
def stats():
    return jsonify(current_rig().stats())


@bp.get("/models")
def models():
    store = current_rig().presets
    found = store.scan_models()
    return jsonify(
        models=found,
        mmproj=store.find_mmproj(found),
        modes=preset_mod.MODES,
        spec_types=preset_mod.SPEC_TYPES,
        cache_types=preset_mod.CACHE_TYPES,
        reasoning=preset_mod.REASONING,
    )


@bp.get("/presets")
def presets_list():
    rig = current_rig()
    return jsonify(presets=rig.presets.list(), active=rig.runtime.active_preset())


@bp.get("/preset")
def preset_get():
    name = request.args.get("name", "")
    try:
        return jsonify(current_rig().presets.load(name))
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 404


@bp.get("/logs")
def logs():
    runtime = current_rig().runtime
    name = request.args.get("name") or runtime.active_preset() or ""
    return jsonify(log=runtime.server_log(name))


@bp.get("/active")
def active():
    runtime = current_rig().runtime
    preset = runtime.active_preset()
    return jsonify(preset=preset, port=runtime.active_port(preset),
                   conflicts=runtime.vram_conflicts())


@bp.get("/power")
def power_state():
    rig = current_rig()
    return jsonify(installed=rig.power.installed(),
                   gpus=rig.power.annotate(rig.gpus.read()))


@bp.post("/preset")
def preset_save():
    try:
        saved = current_rig().presets.save(_body())
    except ValueError as e:
        return jsonify(ok=False, detail=str(e)), 400
    return jsonify(ok=True, preset=saved)


@bp.post("/launch")
def launch():
    rig = current_rig()
    body = _body()
    cfg = body.get("cfg") if isinstance(body.get("cfg"), dict) else None
    status, payload = rig.runtime.launch(body.get("name"), cfg, bool(body.get("force")))
    rig.collector.poke()
    return jsonify(payload), status


@bp.post("/stop")
def stop():
    rig = current_rig()
    ok, detail = rig.runtime.stop_preset(_body().get("name"))
    rig.collector.poke()
    if detail == "no preset running" and not ok:
        return jsonify(ok=False, detail=detail), 400
    return jsonify(ok=ok, detail=detail), (200 if ok else 500)


@bp.post("/power")
def power_set():
    rig = current_rig()
    body = _body()
    limits = body.get("limits") or {}
    reset = body.get("reset") or []
    if not isinstance(limits, dict) or not isinstance(reset, (list, tuple)):
        return jsonify(ok=False, detail="bad power request"), 400
    ok, detail = rig.power.apply(limits, reset)
    rig.collector.poke()
    gpus = rig.power.annotate(rig.gpus.read())
    return jsonify(ok=ok, detail=detail, gpus=gpus), (200 if ok else 500)


@bp.post("/action")
def action_run():
    rig = current_rig()
    key = _body().get("action")
    if key in ("harness_url", "dsh_url"):
        return jsonify(ok=True, url=rig.runtime.harness_url())
    if key not in rig.actions:
        return jsonify(ok=False, detail="unknown action"), 400
    ok, detail = rig.actions.run(key)
    return jsonify(ok=ok, detail=detail), (200 if ok else 409)
