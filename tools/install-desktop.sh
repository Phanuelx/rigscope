#!/usr/bin/env bash
# Generate .desktop entries for this checkout (paths resolved, nothing hardcoded).
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAUNCH="$SRC/desktop/local-ai-app.sh"
ICON="$SRC/rigscope/web/static/icons/server.svg"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
[ -n "$DESK" ] && [ -d "$DESK" ] || DESK=""

write_entry() {
  cat >"$1" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.0
Name=Local AI Rig
GenericName=Local inference control panel
Comment=Open the rigscope panel; closing the window stops the local AI stack
Exec=$LAUNCH
TryExec=$LAUNCH
Icon=$ICON
Terminal=false
StartupNotify=true
StartupWMClass=local-ai-rig
Categories=Utility;Development;
Keywords=llm;ai;gpu;

[Desktop Action WithModel]
Name=Local AI Rig (load model)
Exec=$LAUNCH --start-model
DESKTOP
  chmod +x "$1"
}

mkdir -p "$APPS"
write_entry "$APPS/local-ai-rig.desktop"
if [ -n "$DESK" ]; then
  write_entry "$DESK/local-ai-rig.desktop"
  gio set "$DESK/local-ai-rig.desktop" metadata::trusted true 2>/dev/null || true
fi
update-desktop-database "$APPS" 2>/dev/null || true
echo "installed: $APPS/local-ai-rig.desktop"
[ -n "$DESK" ] && echo "installed: $DESK/local-ai-rig.desktop"
