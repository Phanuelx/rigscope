# rigscope

[![tests](https://github.com/Phanuelx/rigscope/actions/workflows/tests.yml/badge.svg)](https://github.com/Phanuelx/rigscope/actions/workflows/tests.yml)

Telemetry and control panel for a local AI rig: live GPU/CPU traces, per-card
watt caps that survive reboots, and llama.cpp model presets — as a Flask app
with a small vanilla-JS frontend.

![rigscope dashboard](docs/screenshot.png)

Built and tested on a 2×RTX 3060 (24 GB) box running llama.cpp with CUDA.

## Features

- **GPU telemetry** — utilisation, VRAM, temperature, fan, clocks, live power
  draw vs. configured cap, per-card 48-sample traces. History is sampled
  server-side every 5 s so the graphs are populated on load.
- **System strip** — CPU per-core load/frequency/temperature, memory, swap,
  disk usage and I/O, network throughput.
- **Model manager** — scans `$RIGSCOPE_HOME/models`, edits llama.cpp presets
  (context, split mode, KV cache, speculation, sampling), launches them through
  `llm@<preset>.service`, and tails the server log inline.
- **GPU power caps** — set watts per card. Values are validated against the
  card's real range, applied through a small privileged helper, persisted by
  **GPU UUID**, and re-applied at boot by `nvidia-powercap.service`.
- **Preset-aware controls** — Start/Stop/Restart follow the active `llm@` preset;
  with nothing running they fall back to a preset or unit named in the config.
- **Stop all** — shuts down every configured AI unit and orphan process in one
  click while keeping the panel up.
- **Desktop shell** — opens the panel in a GTK/WebKit window; closing it stops
  every AI unit it can run.

## Architecture

```
browser / desktop shell
        │  HTTP  127.0.0.1:8090
        ▼
Flask app factory            rigscope/app.py
├── views.py                 Jinja page, icon() helper
├── api.py                   JSON API (/api/*)
├── telemetry.py             cpu / mem / disk / net / nvidia-smi + sampler
├── presets.py               GGUF discovery, preset CRUD, llama.cpp argv
├── services.py              systemd user units, llama.cpp metrics, stop_all
├── power.py                 power-cap client (calls the root helper)
└── actions.py               fixed action allowlist + running state
        │
        ├── web/templates/index.html   Jinja template (bootstraps window.RIGSCOPE)
        └── web/static/                app.css, app.js, icons, fonts
```

Design rules:

- **Backend** is a package, one concern per module; no HTML in Python.
- **Frontend** is plain HTML/CSS/JS served by Flask from `rigscope/web/static`.
  The template only interpolates the build number, home path and inline SVG
  icons via a Jinja `icon()` global.
- `presets.py` is the single source of truth for llama.cpp arguments, shared by
  the API and by `run_preset.py` (the systemd launcher).
- Everything is importable and testable without starting a server.

## Project layout

```
rigscope/
├── rigscope/
│   ├── app.py            create_app() + dev entry point
│   ├── config.py         paths, ports, constants (RIGSCOPE_HOME)
│   ├── views.py          page blueprint + icon() Jinja global
│   ├── api.py            /api blueprint
│   ├── telemetry.py      system + GPU sampling, history thread
│   ├── presets.py        model scan, preset schema, argv builder
│   ├── services.py       systemd/llama.cpp/dsh integration
│   ├── power.py          unprivileged side of GPU power caps
│   ├── actions.py        action allowlist and state
│   ├── util.py
│   └── web/
│       ├── templates/index.html
│       └── static/{app.css,app.js,icons/,fonts/}
├── dashboard.py          compatibility entry point (python -m rigscope is canonical)
├── run_preset.py         systemd launcher for a preset
├── llmcfg.py             compatibility shim over rigscope.presets
├── desktop/              GTK/WebKit shell + .desktop example
├── tools/                privileged power helper + installer
├── examples/             reference Qwen runner and ctx helper
├── systemd/              user + system units
├── tests/                pytest suite
└── pyproject.toml
```

Runtime data lives outside the package, in `RIGSCOPE_HOME` (default `~/llm`):

```
$RIGSCOPE_HOME/
  models/          *.gguf weights
  presets/         one JSON per llama.cpp preset
  bin/llama-b*/    llama-server and libraries
  ctx.sh           optional context helper used by the Fast/Long buttons
```

## Requirements

- Linux with systemd user services.
- Python 3.11+ and `python3-venv`.
- Flask 3 (installed with the package).
- NVIDIA driver with `nvidia-smi` for the GPU cards.
- A llama.cpp build at `$RIGSCOPE_HOME/bin/llama-b<build>/llama-server`.
  Current models need current mainline; `Inkling-2-Mini` needs b12611+.
- Optional: `python3-gi`, GTK 3, WebKit2GTK 4.1 for the desktop shell.

## Install

```bash
git clone https://github.com/Phanuelx/rigscope.git ~/llm
cd ~/llm
python3 -m venv .venv
.venv/bin/pip install -e .          # Flask + the rigscope package
cp rigscope.toml.example rigscope.toml
```

Drop a llama.cpp release into `~/llm/bin/llama-b<build>/` and GGUF files into
`~/llm/models/`. Then run:

```bash
.venv/bin/python -m rigscope        # http://127.0.0.1:8090
```

As a service:

```bash
cp systemd/llm-dashboard.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now llm-dashboard
```

The unit runs `.venv/bin/python -m rigscope` from `~/llm`. If the checkout lives
elsewhere, change `WorkingDirectory`/`ExecStart` and set `RIGSCOPE_HOME`.

Desktop entry (paths resolved at install time, nothing hardcoded):

```bash
tools/install-desktop.sh
```

Presets are created in the **Model manager** and stored as
`$RIGSCOPE_HOME/presets/<name>.json`. A preset may set
`"binary": "/path/to/llama-server"` to use a build other than the default.

### GPU power control (root, once)

```bash
sudo tools/install-power-control.sh
```

Installs:

- `/usr/local/sbin/nvidia-power` — validates the wattage against the card's
  reported range and applies it by UUID;
- `/etc/sudoers.d/99-nvidia-power` — lets the unprivileged panel call only that
  helper, without a password;
- `nvidia-powercap.service` — re-applies `/etc/nvidia-power-limits.json` at boot.

Settings then survive reboots; **Default** restores the factory limit.

### Desktop shell

```bash
desktop/local-ai-app.sh
```

Starts the dashboard, opens it in a GTK3/WebKit2GTK window, and — when the
window closes — runs the panel's `stop_all` action and stops the dashboard.
`--start-model` also loads the model. The launcher sets
`WEBKIT_DISABLE_DMABUF_RENDERER=1` (WebKitGTK flickers while scrolling on
NVIDIA) and does not force a GTK theme, so menus follow the system.

## Configuration

Everything below is optional; copy `rigscope.toml.example` to
`$RIGSCOPE_HOME/rigscope.toml` and override only what you need.

| Section | Keys | Purpose |
| --- | --- | --- |
| `server` | `host`, `port` | panel bind address (default `127.0.0.1:8090`) |
| `llama` | `host`, `default_port`, `binary`, `cudart`, `threads` | endpoint default, preset defaults, llama.cpp discovery |
| `model` | `unit`, `default_preset` | what Start targets when no preset is active |
| `harness` | `unit`, `url`, `label` | optional companion service (dsh, …) |
| `presets` | `unit_prefix` | systemd template for presets (`llm@`) |
| `dashboard` | `unit` | unit the desktop shell starts/stops |
| `paths` | `models`, `presets`, `ctx`, `install` | overrides under `RIGSCOPE_HOME` |
| `power` | `helper`, `state` | privileged helper and its JSON state |
| `telemetry` | `history_points`, `sample_seconds` | trace length and sampling |
| `stop` | `units`, `exclude_units`, `markers` | what **Stop all** may terminate |

Environment overrides: `RIGSCOPE_HOME`, `RIGSCOPE_CONFIG`, `RIGSCOPE_HOST`,
`RIGSCOPE_PORT`. If `llama.binary` is empty, the newest
`bin/llama-b*/llama-server` is used, so upgrading llama.cpp needs no code change.

Start/Stop behaviour:

1. If an `llm@<preset>` unit is active, the action targets that preset.
2. Otherwise Stop takes down `model.unit`; Start prefers `model.default_preset`,
   then falls back to `model.unit`.
3. With neither configured the action returns a clear error instead of guessing.

## API

All endpoints are JSON; mutations are POST with a JSON body.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/build` | build number (frontend reload trigger) |
| GET | `/api/stats` | CPU/GPU/disk/net + runtime + action state |
| GET | `/api/models` | GGUFs, mmproj, allowed modes/cache/spec types |
| GET | `/api/presets`, `/api/preset?name=` | list / load presets |
| GET | `/api/logs?name=` | journal for a preset |
| GET | `/api/active` | active preset, port, VRAM conflicts |
| GET | `/api/power` | helper availability + per-GPU limits |
| POST | `/api/preset` | save a preset |
| POST | `/api/launch` | start (or restart) a preset |
| POST | `/api/stop` | stop a preset |
| POST | `/api/power` | set `{"limits":{"0":120}}` or `{"reset":[0,1]}` |
| POST | `/api/action` | allowlisted action (`model_start`, `stop_all`, …) |

## Security model

- Binds **127.0.0.1** only, no authentication — do not expose it directly. For
  remote access put it behind an authenticating proxy or an SSH tunnel.
- All mutations go through a **fixed allowlist**; there is no endpoint that runs
  arbitrary commands.
- Presets are data: `run_preset.py` builds an argv list and `execv`s it.
- The only privileged surface is `/usr/local/sbin/nvidia-power`: five
  subcommands, wattage clamped to the card's real range, no shell.

## Tests

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q
```

The suite covers preset round-trips and argv construction, the power-helper
range validation, page rendering, static assets, and API shapes. It does not
need a GPU or a running llama.cpp.

## Design notes

- The Flask development server is used deliberately: loopback, single user,
  `threaded=True`, no reloader. Put waitress/gunicorn in front if you ever bind
  it beyond localhost.
- GPU history is sampled by a daemon thread started once in `create_app()`;
  disabled in tests via `create_app(testing=True)`.
- The UI is ink-on-black with one amber accent; fonts (Silkscreen, JetBrains
  Mono, Inter) and icons are bundled under `web/static`, so it works offline.
- `cached_assets`: CSS/JS URLs carry `?v=<build>`.

## Limitations

- `examples/ctx-qwen.sh` must be copied to `$RIGSCOPE_HOME/ctx.sh` if you want
  the Fast/Long buttons; the file is specific to the reference Qwen/Hermes/dsh
  setup. Without it those buttons report the missing path.
- Preset ports are per-model and editable, but remember that llama.cpp's
  traditional 8080 may be taken by another project; change `llama.default_port`
  or the preset's port when that happens.
- The power helper needs `nvidia-smi` with a writable power limit; some laptop
  and vGPU drivers expose none.
- Multi-GPU placement is delegated to llama.cpp (`--split-mode layer|tensor`,
  `--fit`); the reference flags were tuned for a ×1 PCIe link.

## License

MIT — see [LICENSE](LICENSE).
