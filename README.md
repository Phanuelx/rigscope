# rigscope

[![tests](https://github.com/Phanuelx/rigscope/actions/workflows/tests.yml/badge.svg)](https://github.com/Phanuelx/rigscope/actions/workflows/tests.yml)

Telemetry and control panel for a local AI rig: live GPU/CPU traces, per-card
watt caps that survive reboots, and llama.cpp model presets — as a Flask app
with a small vanilla-JS frontend.

![rigscope dashboard](docs/screenshot.png)

Built on a 2×RTX 3060 (24 GB) box running llama.cpp with CUDA, and written to
run on any Linux machine: any CPU vendor or architecture, any number of cores
and any number of GPUs (none included). NVIDIA cards are read through
`nvidia-smi`; AMD cards through the amdgpu driver's sysfs files (read-only).

## Features

- **Rig summary** — the whole machine in one row: average GPU load, VRAM used
  of total, GPU power draw against the sum of caps, the hottest card, CPU and
  memory.
- **GPU telemetry** — one card per detected GPU (NVIDIA, AMD): load, VRAM,
  temperature, fan, clock, power draw against its cap, and a 48-sample
  load/temperature trace. History is sampled server-side every 5 s so the
  graphs are populated on load. Two views: detailed cards with an isometric
  illustration driven by live load (the default), or compact tiles that fit
  many GPUs per row; the choice is remembered per browser.
- **Card illustrations per model** — the RTX 3090, RTX 3060 and RTX 5060 Ti
  each have their own drawing; every other GPU (other NVIDIA models, AMD, …)
  gets a brand-neutral generic card. All are drawn at one scale, so a 3-slot
  3090 looks bigger than a compact 5060 Ti. Fans spin with fan speed and load,
  lights brighten with load, and heat haze and glow follow temperature.
- **Live updates** — one server-side sampler pushes each snapshot to every open
  tab over Server-Sent Events; more tabs cost nothing extra on the machine.
- **System strip** — CPU per-core load (grouped beyond 64 bars, so 4 or 256
  threads both read at a glance), frequency, hottest sensor across all sockets
  (Intel `coretemp`, AMD `k10temp`/`zenpower`, ARM thermal zones), memory,
  swap, disk usage and I/O summed over physical disks, network throughput.
- **Model manager** — scans `$RIGSCOPE_HOME/models`, edits llama.cpp presets
  (context, split mode, KV cache, speculation, sampling), launches them through
  `llm@<preset>.service`, and tails the server log inline.
- **GPU power caps** — type a wattage into a card and press Enter or
  **Apply caps** (Escape reverts; only changed cards are sent). Values are
  validated against the card's real range, applied through a small privileged
  helper, persisted by **GPU UUID**, and re-applied at boot by
  `nvidia-powercap.service`.
- **Preset-aware controls** — Start/Stop/Restart follow the active `llm@` preset;
  with nothing running they fall back to a preset or unit named in the config.
- **Stop all** — shuts down every configured AI unit and orphan process in one
  click while keeping the panel up.
- **Desktop shell** — opens the panel in a GTK/WebKit window; closing it stops
  every AI unit it can run.

## Architecture

```
browser tabs / desktop shell
        │  GET /api/stream (Server-Sent Events) ─ falls back to polling /api/stats
        │  POST /api/*                             HTTP 127.0.0.1:8090 (waitress)
        ▼
web/            Flask blueprints: parse the request, call the Rig, serialise
        │
        ▼
Rig  (rig.py)   composition root: builds every component from one Settings
├── collector   one background sampler; every client shares its snapshots
├── services    Runtime: presets, model/harness units, Stop all
├── actions     fixed allowlist, one action at a time, in the background
├── presets     PresetStore: GGUF scan, preset CRUD, llama.cpp argv (stdlib only)
├── power       power-cap client (calls the root helper)
└── system/     the only code that touches the OS
    ├── shell        argv runner with timeouts (never a shell)
    ├── systemd      systemctl / journalctl for user units
    ├── host         CPU, memory, disk, network from /proc and /sys
    ├── nvidia       nvidia-smi query + parsing
    ├── amdgpu       amdgpu sysfs readings (read-only)
    ├── gpus         all GPUs merged, unique indexes
    ├── llama        llama.cpp /props and /metrics probe
    └── procs        process search and signals for Stop all
```

How a number reaches the screen: the collector samples the host, the GPUs and
the runtime state every 2 s while anyone is watching (every 5 s otherwise),
publishes the snapshot, and every open `/api/stream` sends it as a `stats`
event. `/api/stats` returns the same snapshot without sampling again. Actions
and launches `poke()` the collector, so their effect shows up at once.

Design rules:

- **Layers point down.** `web/` → domain (`services`, `presets`, `power`,
  `actions`, `collector`) → `system/`. Only `system/` spawns processes, sends
  signals or reads `/proc` and `/sys`.
- **No import-time state.** Configuration is a frozen `Settings` object passed
  to each component; tests build a `Rig` with fake adapters.
- **Frontend** is plain HTML/CSS and ES modules served by Flask from
  `rigscope/web/static`; no build step. The template only interpolates the
  build number, home path and inline SVG icons.
- `presets.py` is the single source of truth for llama.cpp arguments, shared by
  the API and by `run_preset.py` (the systemd launcher).

## Project layout

```
rigscope/
├── rigscope/
│   ├── app.py            create_app() + server entry point (waitress)
│   ├── config.py         Settings: defaults + rigscope.toml + environment
│   ├── rig.py            composition root
│   ├── collector.py      background sampler, snapshots, history, watchers
│   ├── services.py       Runtime: presets, model/harness units, Stop all
│   ├── actions.py        action allowlist and state
│   ├── presets.py        PresetStore: model scan, preset schema, argv builder
│   ├── gguf.py           GGUF header reader
│   ├── power.py          unprivileged side of GPU power caps
│   ├── system/           OS adapters (shell, systemd, host, nvidia, amdgpu,
│   │                     gpus, llama, procs)
│   └── web/
│       ├── api.py        /api blueprint
│       ├── stream.py     /api/stream (Server-Sent Events)
│       ├── views.py      page blueprint
│       ├── assets.py     build fingerprint + icon() Jinja global
│       ├── templates/index.html
│       └── static/
│           ├── app.css, icons/, fonts/
│           ├── gpu-designs.html   preview of every GPU illustration
│           └── js/       main, api (live feed), summary, gpus, gpu-art,
│                         trace, system, power, control, presets, util;
│                         designs/ (one file per GPU illustration)
├── dashboard.py          compatibility entry point (python -m rigscope is canonical)
├── run_preset.py         systemd launcher for a preset
├── llmcfg.py             compatibility shim over rigscope.presets
├── desktop/              GTK/WebKit shell + .desktop example
├── tools/                privileged power helper + installer
├── examples/             reference Qwen runner and ctx helper
├── systemd/              user + system units
├── tests/                pytest suite (fake adapters; no GPU needed)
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

- Linux (any distribution, CPU or core count) with systemd user services for
  the controls; telemetry works without them.
- Python 3.11+ and `python3-venv`.
- Flask 3 and waitress (installed with the package).
- For GPU cards: an NVIDIA driver with `nvidia-smi`, or the amdgpu driver
  (read-only). Without a GPU the panel shows CPU, memory, disk and network.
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
.venv/bin/python -m rigscope        # http://127.0.0.1:8090 (waitress)
```

Without waitress installed it falls back to Flask's development server.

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

Settings then survive reboots; **Factory** restores the factory limits.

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
| `server` | `host`, `port`, `max_streams` | panel bind address (default `127.0.0.1:8090`); live connections at once (16) |
| `llama` | `host`, `default_port`, `binary`, `cudart`, `threads` | endpoint default, preset defaults (`threads = 0`: llama.cpp picks), llama.cpp discovery |
| `model` | `unit`, `default_preset` | what Start targets when no preset is active |
| `harness` | `unit`, `url`, `label` | optional companion service (dsh, …) |
| `presets` | `unit_prefix` | systemd template for presets (`llm@`) |
| `dashboard` | `unit` | unit the desktop shell starts/stops |
| `paths` | `models`, `presets`, `ctx`, `install` | overrides under `RIGSCOPE_HOME` |
| `power` | `helper`, `state` | privileged helper and its JSON state |
| `telemetry` | `history_points`, `sample_seconds`, `interval_seconds` | trace length and spacing; snapshot rate while watched (2 s) |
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
| GET | `/api/stats` | CPU/GPU/disk/net + runtime + action state (latest snapshot) |
| GET | `/api/stream` | the same snapshots as Server-Sent Events: `hello` (build), then `stats` |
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

- Binds **127.0.0.1** by default, no authentication — do not expose it
  directly. For remote access put it behind an authenticating proxy or an SSH
  tunnel.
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

The suite builds a `Rig` with fake adapters, so it needs no GPU, systemd or
llama.cpp. It covers settings resolution, preset round-trips and argv
construction, host readings against fake `/proc` and `/sys` trees (1 to 256
cores, Intel/AMD/ARM sensors and names, physical-disk and interface choice),
NVIDIA parsing and AMD sysfs, the collector (shared snapshots, history, failing
probes, watchers), the event stream, the runtime and Stop all, the power
client and helper, page rendering, static assets and API shapes.

## Design notes

- **One sampler.** Before 0.4 every open tab polled `/api/stats` and each poll
  ran `nvidia-smi`, several `systemctl` calls and two HTTP probes, while a
  second thread ran `nvidia-smi` again for the traces. Now one collector does
  it on a schedule and requests are served from its snapshot (about 1 ms
  instead of about 270 ms on a 9-GPU box). CPU % and I/O rates are measured
  over the collector's own interval rather than whatever gap two tabs left.
- **Server-Sent Events** rather than WebSockets: one direction is all the
  panel needs, it reconnects by itself, and it works through plain WSGI. Each
  open stream holds a waitress thread, so streams are capped
  (`server.max_streams`) and a refused tab polls instead. Hidden tabs close
  their stream.
- **Reload on upgrade.** The `hello` event carries the build fingerprint of the
  frontend files; a tab that reconnects to a newer panel reloads itself.
  Static files are served with `Cache-Control: no-cache` so ES modules are
  revalidated.
- The UI is ink-on-black with one amber accent; fonts (Silkscreen, JetBrains
  Mono, Inter) and icons are bundled under `web/static`, so it works offline.
  The masthead shows whether the page is live, polling or paused; destructive
  controls sit in a separate danger zone. The layout holds from phones to wide
  screens. Animations are always on, except when the system asks for
  reduced motion (`prefers-reduced-motion`).
- The screenshot above uses sample data.

## GPU designs

![GPU designs at one scale](docs/gpu-designs.png)

The illustrations are SVG built in the browser by one renderer,
`rigscope/web/static/js/gpu-art.js`, from a small spec per design:

```
rigscope/web/static/js/
├── gpu-art.js            renderer, shared scale, model matching
└── designs/
    ├── rtx3090.js        RTX 3090 (3-slot, triple fan)
    ├── rtx3060.js        RTX 3060 (2-slot, dual fan)
    ├── rtx5060ti.js      RTX 5060 Ti (compact, ring fans)
    └── generic.js        every other GPU
```

A design file exports a spec (card size in drawing units of about 0.62 per mm,
fans, shroud colours, fin spacing, circuit-board start, power sockets,
backplate, bracket, light strip), a `match` regular expression against the
GPU name, and an optional `decorate(k)` that returns extra SVG by layer
(`under`, `front`, `top`, `over`, `bracket`, `defs`) using the projection
helpers in `k`. To add a model, copy a design, change its `match`, import it in
`gpu-art.js` and add it to `DESIGNS` before the generic one. Give your own
gradients and masks a prefix: the renderer's ids are listed at the top of
`gpu-art.js`.

`/static/gpu-designs.html` previews every design side by side and each one
idle, working and at full load while hot (`?only=<key>` for one design). The
drawings are original and carry no vendor logos or marks.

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
  `--fit`; an empty tensor split lets llama.cpp divide by free VRAM); the
  reference flags were tuned for a ×1 PCIe link.
- GPU power caps are NVIDIA-only; AMD cards are shown but their caps are not
  settable from the panel.

## License

MIT — see [LICENSE](LICENSE).
