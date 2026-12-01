"""Server-rendered pages."""

from flask import Blueprint, current_app, render_template
from markupsafe import Markup

from .config import BUILD, ICONS, RIGSCOPE_HOME, STATIC_DIR

bp = Blueprint("views", __name__)


def icon(name):
    """Inline an SVG from web/static/icons (trusted, shipped files)."""
    if name not in ICONS:
        return ""
    try:
        return Markup((STATIC_DIR / "icons" / f"{name}.svg").read_text().strip())
    except OSError:
        return ""


@bp.get("/")
def index():
    return render_template(
        "index.html",
        build=BUILD,
        rigscope_home=str(RIGSCOPE_HOME),
        port=current_app.config.get("RIGSCOPE_PORT", 8090),
    )
