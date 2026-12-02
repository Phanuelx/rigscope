"""Flask application factory and entry point."""

import logging

from flask import Flask, jsonify, request

from .config import STATIC_DIR, TEMPLATE_DIR, default_settings
from .rig import Rig
from .web import api, stream, views
from .web.assets import icon

log = logging.getLogger(__name__)


def create_app(settings=None, *, testing=False, rig=None):
    """Build the Flask app around a Rig.

    ``testing=True`` leaves the background collector stopped; /api/stats then
    samples on demand. Pass ``rig`` to supply one built with fake adapters.
    """
    rig = rig or Rig(settings or default_settings())
    app = Flask(
        __name__,
        static_folder=str(STATIC_DIR),
        static_url_path="/static",
        template_folder=str(TEMPLATE_DIR),
    )
    app.config.update(TESTING=testing, RIGSCOPE_PORT=rig.settings.port)
    app.json.sort_keys = False
    app.extensions["rigscope"] = rig

    app.register_blueprint(views.bp)
    app.register_blueprint(api.bp)
    app.register_blueprint(stream.bp)
    app.jinja_env.globals["icon"] = icon

    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api/"):
            return jsonify(error="not found"), 404
        return err

    @app.after_request
    def revalidate_static(resp):
        # ES modules import each other without the ?v= build suffix, so make
        # browsers revalidate (cheap 304s) instead of trusting a stale copy.
        if request.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-cache"
        return resp

    if not testing:
        rig.start()
    return app


def serve(app, settings):
    """Serve with waitress when available, else Flask's development server.

    Every open /api/stream holds a worker thread, so waitress gets one per
    allowed stream plus headroom for ordinary requests.
    """
    try:
        import waitress
    except ImportError:
        log.warning("waitress is not installed; using Flask's development server")
        app.run(host=settings.host, port=settings.port, threaded=True, use_reloader=False)
        return
    threads = settings.max_streams + 8
    print(f"rigscope on http://{settings.host}:{settings.port} "
          f"(waitress, {threads} threads)", flush=True)
    waitress.serve(app, host=settings.host, port=settings.port, threads=threads,
                   ident="rigscope")


def main():
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = default_settings()
    serve(create_app(settings), settings)
    return 0
