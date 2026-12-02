"""HTTP layer: Flask blueprints, the page template and static assets.

Blueprints are thin: they parse the request, call one method on the Rig
(``current_rig()``) and serialise the answer. No OS access happens here.
"""

from flask import current_app


def current_rig():
    return current_app.extensions["rigscope"]
