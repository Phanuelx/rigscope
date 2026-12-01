#!/usr/bin/env python3
"""Local AI Rig - a one-window desktop app for the local AI stack.

Opening it starts the dashboard and shows it in a native window. Closing the
window stops everything the rig can run (model server, ComfyUI, dsh, the
dashboard itself) so nothing keeps listening in the background.

Flags:
    --start-model   also start the Qwen model server on launch
"""

import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HOME = Path.home()
RIGSCOPE_HOME = Path(os.environ.get("RIGSCOPE_HOME") or (HOME / "llm"))
DASH = "http://127.0.0.1:8090"
HELPER = Path("/usr/local/sbin/nvidia-power")
REPO = Path(__file__).resolve().parent.parent
PKG = RIGSCOPE_HOME / "rigscope"
if not PKG.is_dir():
    PKG = REPO / "rigscope"
INSTALL = RIGSCOPE_HOME / "tools" / "install-power-control.sh"
ICON = PKG / "web/static/icons/server.svg"
START_MODEL = "--start-model" in sys.argv[1:]


def log(msg):
    print(f"local-ai-app: {msg}", file=sys.stderr, flush=True)


def sh(*cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (subprocess.SubprocessError, OSError) as e:
        log(f"{' '.join(cmd)}: {e}")
        return None


def api(path, payload=None, timeout=2.0):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(DASH + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def dashboard_active():
    p = sh("systemctl", "--user", "is-active", "--quiet", "llm-dashboard.service")
    return bool(p and p.returncode == 0)


def wait_dashboard(seconds=15.0):
    end = time.time() + seconds
    while time.time() < end:
        try:
            api("/api/build", timeout=1.0)
            return True
        except Exception:
            time.sleep(0.25)
    return False


def start_dashboard():
    if not dashboard_active():
        sh("systemctl", "--user", "start", "llm-dashboard.service", timeout=45)
    if not wait_dashboard():
        log("dashboard did not come up on " + DASH)
        return False
    return True


def install_power_helper(win=None):
    """One-time privileged setup for the GPU watt controls (polkit prompt)."""
    if HELPER.exists() or not INSTALL.exists():
        return
    if os.environ.get("LOCAL_AI_SKIP_PROMPT") == "1" or not sh("which", "pkexec"):
        return
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except Exception:
        return
    dlg = Gtk.MessageDialog(
        message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
        text="Enable GPU power control?",
        secondary_text="The dashboard can cap each card's wattage and keep it "
                       "after reboot. This needs a one-time administrator setup.")
    if win is not None:
        dlg.set_transient_for(win)
    dlg.add_button("Not now", Gtk.ResponseType.CANCEL)
    dlg.add_button("Install", Gtk.ResponseType.OK)
    answer = dlg.run()
    dlg.destroy()
    if answer == Gtk.ResponseType.OK:
        p = sh("pkexec", str(INSTALL), timeout=180)
        if p and p.returncode == 0:
            log("power control installed")
        else:
            log("power control install cancelled or failed")


def stop_everything():
    """Ask the dashboard to stop all AI services, wait, then stop it too."""
    # 1. stop the AI stack through the dashboard's own allowlisted action
    try:
        api("/api/action", {"action": "stop_all"}, timeout=3.0)
        end = time.time() + 10
        while time.time() < end:
            try:
                if not api("/api/stats", timeout=1.5)["action"]["running"]:
                    break
            except Exception:
                break
            time.sleep(0.35)
    except Exception:
        pass

    # 2. belt and braces: stop any AI unit that is somehow still up
    units = [u[:-8] for u in sh("systemctl", "--user", "list-units", "--type=service",
                                "--state=running", "--no-legend", "--plain").stdout.split()
             if u.endswith(".service")]
    ai = [u for u in units if u.split("@")[0].startswith(
        ("llm@", "comfyui", "qwen", "dsh-web", "ollama", "vllm"))]
    if ai:
        sh("systemctl", "--user", "stop", *ai, timeout=30)
        log("stopped: " + ", ".join(ai))

    # 3. take the dashboard down last
    sh("systemctl", "--user", "stop", "llm-dashboard.service", timeout=20)


def run_browser_fallback():
    """If WebKitGTK is missing, use Chrome/Chromium app mode instead."""
    for browser in ("google-chrome", "google-chrome-stable", "chromium",
                    "chromium-browser", "brave-browser"):
        if subprocess.run(["which", browser], capture_output=True).returncode == 0:
            proc = subprocess.Popen(
                [browser, f"--app={DASH}/", "--new-window",
                 "--window-size=1240,940", "--class=local-ai-rig"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            proc.wait()
            return True
    return False


def run_gtk():
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gtk, WebKit2, GLib, Gdk

    GLib.set_prgname("local-ai-rig")
    GLib.set_application_name("Local AI Rig")

    win = Gtk.Window(title="Local AI Rig")
    win.set_default_size(1240, 940)
    win.set_wmclass("local-ai-rig", "Local AI Rig")
    try:
        win.set_icon_from_file(str(ICON))
    except Exception:
        pass
    win.set_position(Gtk.WindowPosition.CENTER)

    view = WebKit2.WebView()
    try:
        s = view.get_settings()
        s.set_property("enable-developer-extras", False)
        s.set_property("enable-smooth-scrolling", False)
        s.set_property("enable-page-cache", False)
    except Exception:
        pass
    view.load_uri(DASH + "/")
    win.add(view)
    win.show_all()

    state = {"closing": False, "signal": False}

    def cleanup():
        log("closing: stopping local AI stack")
        stop_everything()
        GLib.idle_add(Gtk.main_quit)

    def on_close(*_a):
        if state["closing"]:
            return True
        state["closing"] = True
        win.hide()
        threading.Thread(target=cleanup, daemon=False).start()
        return True

    def on_py_signal(signum, _frame):
        state["signal"] = True

    def watchdog():
        if state["signal"] and not state["closing"]:
            on_close()
        return True

    win.connect("delete-event", on_close)
    signal.signal(signal.SIGTERM, on_py_signal)
    signal.signal(signal.SIGINT, on_py_signal)
    signal.signal(signal.SIGHUP, on_py_signal)
    GLib.timeout_add(200, watchdog)
    GLib.idle_add(lambda: (install_power_helper(win), False)[1])
    return win


def main():
    if not start_dashboard():
        return 1

    if START_MODEL:
        try:
            api("/api/action", {"action": "model_start"}, timeout=3.0)
        except Exception as e:
            log(f"could not start model: {e}")

    try:
        run_gtk()
    except Exception as e:
        log(f"native window unavailable ({e}); falling back to browser app mode")
        if not run_browser_fallback():
            stop_everything()
            return 1
        stop_everything()
        return 0

    from gi.repository import Gtk
    Gtk.main()
    stop_everything()          # in case the window was closed without the hook
    return 0


if __name__ == "__main__":
    sys.exit(main())
