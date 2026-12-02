"""rigscope — telemetry and control panel for a local AI rig."""

__all__ = ["create_app"]
__version__ = "0.4.0"


def create_app(*args, **kwargs):
    """Import the Flask app factory lazily.

    Keeping this lazy means stdlib-only consumers (run_preset.py, llmcfg shim)
    can import rigscope.presets without Flask installed in that interpreter.
    """
    from .app import create_app as factory

    return factory(*args, **kwargs)
