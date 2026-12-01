"""Filesystem paths and shared constants.

Everything else imports paths from here, so relocating the runtime is one
environment variable: RIGSCOPE_HOME (defaults to ~/llm).
"""

import os
from pathlib import Path

HOME = Path.home()
RIGSCOPE_HOME = Path(os.environ.get("RIGSCOPE_HOME") or (HOME / "llm"))

PACKAGE_DIR = Path(__file__).resolve().parent
WEB_DIR = PACKAGE_DIR / "web"
STATIC_DIR = WEB_DIR / "static"
TEMPLATE_DIR = WEB_DIR / "templates"

LLAMA = "http://127.0.0.1:8080"
DSH = "http://127.0.0.1:3080"
PORT = int(os.environ.get("PORT", "8090"))
BUILD = "19"

POWER_HELPER = Path("/usr/local/sbin/nvidia-power")
POWER_CONF = Path("/etc/nvidia-power-limits.json")

UNIT_QWEN = HOME / ".config/systemd/user/qwen3.8.service"
CTX_SCRIPT = RIGSCOPE_HOME / "ctx.sh"
INSTALL_SCRIPT = RIGSCOPE_HOME / "tools" / "install-power-control.sh"

ICONS = ("gear", "chart-pie", "folder", "globe", "server", "laptop", "chat")
HIST_LEN = 48
