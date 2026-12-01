"""Flask application factory and development entry point."""

import threading

from flask import Flask, jsonify, request

from . import api, telemetry, views
from . import config

_sampler = None
_sampler_lock = threading.Lock()


def _start_sampler():
    global _sampler
    with _sampler_lock:
        if _sampler is None:
            _sampler = threading.Thread(target=telemetry.sample_forever,
                                        name="gpu-sampler", daemon=True)
            _sampler.start()


def create_app(testing=False):
    app = Flask(
        __name__,
        static_folder=str(config.STATIC_DIR),
        static_url_path="/static",
        template_folder=str(config.TEMPLATE_DIR),
    )
    app.config.update(TESTING=testing, RIGSCOPE_PORT=config.PORT)
    app.json.sort_keys = False

    app.register_blueprint(views.bp)
    app.register_blueprint(api.bp)
    app.jinja_env.globals["icon"] = views.icon

    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api/"):
            return jsonify(error="not found"), 404
        return err

    if not testing:
        _start_sampler()
    return app


def main():
    app = create_app()
    app.run(host=config.HOST, port=config.PORT, threaded=True, use_reloader=False)
    return 0
