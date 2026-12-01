#!/usr/bin/env bash
# Launch the Local AI Rig desktop app (see local_ai_app.py).
#
# WebKitGTK's DMABUF renderer flickers on NVIDIA when scrolling; this is the
# documented workaround. GTK theme is intentionally NOT forced: the window
# menus/popups follow the system theme like every other app.
export WEBKIT_DISABLE_DMABUF_RENDERER=1
exec /usr/bin/python3 "$HOME/llm/local_ai_app.py" "$@"
