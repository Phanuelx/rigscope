"""Server-rendered pages."""

from flask import Blueprint, render_template
from markupsafe import Markup

from . import config

bp = Blueprint("views", __name__)


def icon(name):
    """Inline an SVG from web/static/icons (trusted, shipped files)."""
    if name not in config.ICONS:
        return ""
    try:
        return Markup((config.STATIC_DIR / "icons" / f"{name}.svg").read_text().strip())
    except OSError:
        return ""


@bp.get("/")
def index():
    return render_template(
        "index.html",
        build=config.BUILD,
        rigscope_home=str(config.RIGSCOPE_HOME),
        port=config.PORT,
        default_port=config.DEFAULT_LLAMA_PORT,
        harness_label=config.HARNESS_LABEL,
    )
