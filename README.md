# rigscope

Real-time telemetry and control panel for a local AI rig: live GPU/CPU traces,
per-card power caps that survive reboots, and one-click control of llama.cpp
model presets.

![rigscope dashboard](docs/screenshot.png)

It is a single Python file with **no dependencies** (standard library only) that
serves a dark, keyboard-friendly page on `127.0.0.1:8090`. There is also an
optional desktop shell that opens the same page in a native window and stops the
whole stack when you close it.

Built and tested on a 2×RTX 3060 (24 GB) box running llama.cpp with CUDA.

## What it does

- **GPU telemetry** — utilisation, VRAM, temperature, fan, clocks, live power
  draw vs. configured cap, per-card 48-sample traces. History is sampled
  server-side every 5 s so the graphs are already populated on page load.
- **System strip** — CPU per-core load/frequency/temperature, memory, swap,
  disk usage and I/O, network throughput.
- **Model manager** — scans `$RIGSCOPE_HOME/models` for GGUF files, edits llama.cpp
  launch presets (context, split mode, KV cache, speculation, sampling) and
  starts/stops them through `llm@<preset>.service`, with the server log inline.
- **GPU power caps** — set watts per card from the page. Values are validated
  against each card's real min/max, applied with `nvidia-smi -pl`, persisted by
  **GPU UUID**, and re-applied at every boot by `nvidia-powercap.service`.
- **Stop all** — shuts down ComfyUI, llama.cpp, dsh and the model server in one
  click, keeping the panel itself alive.
- **Desktop app** — `local-ai-app.sh` opens the panel in a GTK/WebKit window.
  Closing the window stops every AI unit it can run.

## Files

| Path | Role |
| --- | --- |
| `dashboard.py` | HTTP server, telemetry sampling, page and JSON API |
| `llmcfg.py` | Model discovery, preset schema, llama.cpp argv builder |
| `run_preset.py` | Executes a preset; used by `llm@.service` |
| `nvidia_power.py` | Privileged power-cap helper (installed as `/usr/local/sbin/nvidia-power`) |
| `install-power-control.sh` | One-time root setup: helper, sudoers rule, boot unit |
| `local_ai_app.py` | GTK3 + WebKit2GTK desktop shell |
| `local-ai-app.sh` | Launcher for the desktop shell |
| `ctx.sh` | Reference helper that switches context/split mode on a Qwen unit |
| `examples/start-qwen.sh` | Reference llama.cpp server command (layer/tensor split) |
| `systemd/` | User and system units used by the reference setup |
| `static/fonts/`, `static/icons/` | Bundled Silkscreen, JetBrains Mono, Inter and isometric icons |

## Requirements

- Linux with systemd (user services) — the panel controls `systemctl --user` units.
- Python 3.11+ (3.13/3.14 also fine). No pip packages.
- NVIDIA driver with `nvidia-smi` for the GPU cards.
- A llama.cpp build at `$RIGSCOPE_HOME/bin/llama-b<build>/llama-server`.
  Newer models need newer builds: Qwen3-Coder and Qwen3.6-class models need
  current mainline; `Inkling-2-Mini` needs **b12611 or newer**.
- Optional for the desktop shell: `python3-gi`, GTK 3 and WebKit2GTK 4.1
  (`gir1.2-webkit2-4.1`).

## Layout

`RIGSCOPE_HOME` defaults to `~/llm`. Everything the panel touches lives there:

```
$RIGSCOPE_HOME/
  dashboard.py  llmcfg.py  run_preset.py  nvidia_power.py
  static/{icons,fonts}/
  models/                  # *.gguf weights
  presets/                 # llama.cpp presets, one JSON per model
  bin/llama-b12728/        # llama-server + libraries
```

Set `RIGSCOPE_HOME=/some/other/path` to relocate it (both the dashboard and the
units read it). `PORT` overrides the listen port (default `8090`).

## Install

```bash
git clone https://github.com/Phanuelx/rigscope.git ~/llm
cd ~/llm

# dashboard + preset launcher
mkdir -p ~/.config/systemd/user
cp systemd/llm-dashboard.service systemd/llm@.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now llm-dashboard.service
```

Then open <http://127.0.0.1:8090>.

Point the panel at a llama.cpp build and some weights:

```bash
mkdir -p ~/llm/bin ~/llm/models
# untar a llama.cpp release into bin/llama-b<build>/, drop GGUF files in models/
```

Presets are created from the **Model manager** and saved as
`~/llm/presets/<name>.json`; launching one runs it as `llm@<name>.service`.
A preset may set `"binary": "/path/to/llama-server"` to use a build different
from the default.

### GPU power control (needs root, once)

```bash
sudo ./install-power-control.sh
```

That installs:

- `/usr/local/sbin/nvidia-power` — validates the requested wattage against the
  card's reported range and applies it by UUID;
- `/etc/sudoers.d/99-nvidia-power` — lets the unprivileged dashboard call only
  that helper, no password;
- `nvidia-powercap.service` — re-applies `/etc/nvidia-power-limits.json` at boot.

After that, the **GPU power** row in the control panel works and the values
survive reboots. `Default` restores each card's factory limit.

### Desktop app

```bash
cp local-ai-app.sh ~/.local/bin/  # optional
~/llm/local-ai-app.sh
```

The launcher is `local_ai_app.py` in a GTK3/WebKit2GTK window. Closing the window
runs the panel's `stop_all` action and then stops the dashboard, so nothing is
left listening. `--start-model` also loads the model on launch; there is a
matching `Actions=WithModel` entry in the example desktop file.

It sets `WEBKIT_DISABLE_DMABUF_RENDERER=1` because WebKitGTK's DMABUF renderer
flickers while scrolling on NVIDIA. GTK theme is intentionally not forced, so
menus follow the system theme.

## Security model

- The server binds **127.0.0.1 only** and has no authentication; do not expose it.
- All mutations go through a **fixed allowlist** (`model_start`, `stop_all`,
  `ctx_fast`, …). There is no endpoint that runs arbitrary commands.
- Presets are data, not shell: `run_preset.py` builds an argv list and `execv`s it.
- The only privileged surface is `/usr/local/sbin/nvidia-power`, which accepts
  five subcommands, clamps wattage to the card's range and never invokes a shell.
  The sudoers rule grants exactly that binary.

## Design notes

- Python standard library only; no build step, no virtualenv, no Node.
- Telemetry is collected server-side on a 5 s loop; the page polls `/api/stats`
  every 2 s. A failed `nvidia-smi` degrades to empty cards instead of an error.
- The UI is plain HTML/CSS/JS embedded in `dashboard.py`, themed ink-on-black
  with a single amber accent. Fonts are bundled and served from `/fonts/*`, so
  the page works offline.
- Assets are inline SVG; animations are CSS transforms/opacity and respect
  `prefers-reduced-motion`.

## Limitations

- Service names are part of the reference setup: the **Start** button targets
  `qwen3.8.service`, and `ctx.sh` knows about a specific Qwen unit, Hermes and
  dsh. Adjust them for your own stack; the preset path is generic.
- The power helper needs `nvidia-smi` with a writable power limit; some laptop
  and vGPU drivers expose none.
- Multi-GPU placement is delegated to llama.cpp (`--split-mode layer|tensor`,
  `--fit`). The reference flags were tuned for a ×1 PCIe link.

## License

MIT — see [LICENSE](LICENSE).
