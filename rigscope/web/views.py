"""Server-rendered page."""

from flask import Blueprint, render_template

from . import current_rig
from .assets import build_id

bp = Blueprint("views", __name__)


@bp.get("/")
def index():
    s = current_rig().settings
    return render_template(
        "index.html",
        build=build_id(),
        rigscope_home=str(s.home),
        port=s.port,
        default_port=s.default_llama_port,
        threads=s.threads,
        harness_label=s.harness_label,
        interval=s.interval_seconds,
    )
