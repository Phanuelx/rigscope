"""JSON API used by the frontend."""

from flask import Blueprint, jsonify, request

from . import actions, power, presets, services, telemetry
from .config import BUILD

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.get("/build")
def build():
    return jsonify(build=BUILD)


@bp.get("/stats")
def stats():
    payload = telemetry.snapshot()
    payload.update({
        "power_installed": power.installed(),
        "llm": services.llm_info(),
        "services": services.services_state(),
        "action": actions.snapshot(),
    })
    return jsonify(payload)


@bp.get("/models")
def models():
    return jsonify(
        models=presets.scan_models(),
        mmproj=presets.find_mmproj(),
        modes=presets.MODES,
        spec_types=presets.SPEC_TYPES,
        cache_types=presets.CACHE_TYPES,
        reasoning=presets.REASONING,
    )


@bp.get("/presets")
def presets_list():
    return jsonify(presets=presets.list_presets(), active=services.active_preset())


@bp.get("/preset")
def preset_get():
    name = request.args.get("name", "")
    try:
        return jsonify(presets.load_preset(name))
    except (ValueError, OSError) as e:
        return jsonify(error=str(e)), 404


@bp.get("/logs")
def logs():
    name = request.args.get("name") or services.active_preset() or ""
    return jsonify(log=services.server_log(name))


@bp.get("/active")
def active():
    return jsonify(preset=services.active_preset(),
                   port=services.active_port(),
                   conflicts=telemetry.gpu_conflicts())


@bp.get("/power")
def power_state():
    return jsonify(installed=power.installed(), gpus=telemetry.gpu_info())


@bp.post("/preset")
def preset_save():
    try:
        saved = presets.save_preset(request.get_json(silent=True) or {})
    except ValueError as e:
        return jsonify(ok=False, detail=str(e)), 400
    return jsonify(ok=True, preset=saved)


@bp.post("/launch")
def launch():
    body = request.get_json(silent=True) or {}
    cfg = body.get("cfg")
    name = body.get("name") or (cfg or {}).get("name") or ""
    try:
        if cfg:
            presets.save_preset(cfg)
        if not presets.valid_name(name):
            raise ValueError("bad preset name")
        presets.load_preset(name)
    except (ValueError, OSError) as e:
        return jsonify(ok=False, detail=str(e)), 400

    busy = telemetry.gpu_conflicts()
    if busy and not body.get("force"):
        return jsonify(ok=False, detail="VRAM is in use by another process",
                       conflicts=busy), 409

    current = services.active_preset()
    if current and current != name:
        services._svc_action(f"{services.preset_unit(current)}.service", "stop")
    verb = "restart" if current == name else "start"
    ok, detail = services._svc_action(f"{services.preset_unit(name)}.service", verb)
    return jsonify(ok=ok, detail=detail, preset=name), (200 if ok else 500)


@bp.post("/stop")
def stop():
    name = (request.get_json(silent=True) or {}).get("name") or services.active_preset()
    if not presets.valid_name(name or ""):
        return jsonify(ok=False, detail="no preset running"), 400
    ok, detail = services._svc_action(f"{services.preset_unit(name)}.service", "stop")
    return jsonify(ok=ok, detail=detail), (200 if ok else 500)


@bp.post("/power")
def power_set():
    body = request.get_json(silent=True) or {}
    limits = body.get("limits") or {}
    reset = body.get("reset") or []
    if not isinstance(limits, dict) or not isinstance(reset, (list, tuple)):
        return jsonify(ok=False, detail="bad power request"), 400
    ok, detail = power.power_apply(limits, reset)
    return jsonify(ok=ok, detail=detail, gpus=telemetry.gpu_info()), (200 if ok else 500)


@bp.post("/action")
def action_run():
    body = request.get_json(silent=True) or {}
    key = body.get("action")
    if key in ("harness_url", "dsh_url"):
        return jsonify(ok=True, url=services.harness_url())
    if key not in actions.ACTIONS:
        return jsonify(ok=False, detail="unknown action"), 400
    ok, detail = actions.run_action(key)
    return jsonify(ok=ok, detail=detail), (200 if ok else 409)
