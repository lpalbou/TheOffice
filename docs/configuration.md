# Configuration

How to set up the office on your machine: the server port, where projects live, the model endpoint, who may read the team's preview sites from other pages, and how to stop and restart the office without losing work. Start with the [README](../README.md) to install and run; come back here when you need a setting. The [architecture](architecture.md) page explains the pieces these settings control; [previewing and running the team's work](deliverables.md) explains preview sites in depth.

## Settings at a glance

| Setting | Where | Default | What it controls |
|---|---|---|---|
| `--port` | `theoffice` flag | `8766` | the office UI and API (`http://127.0.0.1:<port>/`) |
| `--projects` | `theoffice` flag | `projects/` in the directory the office is started from | the folder holding one workspace per project, settings and preview-site ports |
| `--preview-cors` / `OFFICE_PREVIEW_CORS` | flag or environment | `any` | who may read preview sites from another origin: `any`, `office` or `off` (below) |
| `--drain-seconds` / `OFFICE_DRAIN_SECONDS` | flag or environment | `90` | when the office is stopped (Ctrl-C or SIGTERM), how long the runs under way may finish before it exits ([below](#stopping-and-restarting)) |
| `OFFICE_BASE_URL` | environment | `http://127.0.0.1:8317/v1` | the first OpenAI-compatible endpoint offered in **Connections** |
| `OFFICE_MODEL` | environment | `gpt-5.6-luna` | the model selected for that endpoint until you choose another |
| `OFFICE_API_KEY` | environment | empty | the key for `OFFICE_BASE_URL`; keys entered in **Connections** are saved locally and restored after restart |
| `ABSTRACTCORE_CONFIG_DIR` | environment | `.abstractcore-config/` in the directory the office is started from | where AbstractCore keeps its own configuration for this office |

Flags win over environment variables. Everything else (endpoints, models, context presets, per-agent routing, turn limits) is set in the UI and saved with the projects folder: **Connections** shows this room's model and each teammate's routing at the top and the shared endpoint pool below, and a teammate's own model is set in their profile. You can add or edit shared endpoints at any time, including while rooms are working, paused, or waiting for an answer. Adding an endpoint leaves room model assignments unchanged.

```bash
OFFICE_BASE_URL=http://192.168.1.7:1234/v1 OFFICE_MODEL=qwen/qwen3.8-27b .venv/bin/theoffice --port 8780
```

## Preview sites and cross-origin access

Every preview the team publishes runs on its own loopback origin (`http://127.0.0.1:<random port>`), separate from the office page, so a preview can never read or change office state. By default the office binds to `127.0.0.1` only: nothing is reachable from other machines.

`--preview-cors` decides which *pages* in your browser may read a preview site's files across origins (fetch, canvas, WebGL textures). It never affects the preview's own pages, which always load from their own origin, and it never sends credentials.

| Mode | Who may read a preview site cross-origin | Use it when |
|---|---|---|
| `any` (default) | every page and tool (`Access-Control-Allow-Origin: *`) | testing: your own test pages on other ports, API clients, screenshot tools and the office page all work with no setup |
| `office` | only the office page (`http://127.0.0.1:<port>` and `http://localhost:<port>`) | a shared or long-running machine: the 3D wall can still draw design images; other pages get no access |
| `off` | nobody | you serve the previews only to the team and the browser-test runner |

The 3D room draws the architecture diagrams and the selected designs on its wall; raster design images (PNG, JPEG, WebP) need `any` or `office`. SVG designs and Mermaid diagrams render in either mode.

### Quick setup for testing

```bash
.venv/bin/theoffice --port 8780          # previews readable from anywhere (default)
curl -sI -H 'Origin: http://localhost:3000' http://127.0.0.1:<preview port>/index.html | grep -i access-control
# Access-Control-Allow-Origin: *
```

Find a preview's port in the task's **Open preview** link or in `projects/.preview-sites.json`. Preflight requests (`OPTIONS`) answer `204` with `GET, HEAD, OPTIONS` allowed in `any` mode and for the office page in `office` mode, and `403` otherwise.

### Hardened setup

```bash
OFFICE_PREVIEW_CORS=office .venv/bin/theoffice --port 8780
```

Keep the office on `127.0.0.1`. If you must reach it from another machine, put it behind a reverse proxy that handles authentication and forwards to the office port only; preview ports stay local to the office host and are reached through the office page.

## Hosting the office behind a reverse proxy

The office binds to `127.0.0.1` and gives every preview site its own loopback port. To reach it from another machine, put a reverse proxy with authentication in front of it and tell the office two things: the origin browsers use for the office, and how preview ports are exposed.

| Setting | Flag / environment | Example |
|---|---|---|
| Office origin seen by browsers | `--public-origin` / `OFFICE_PUBLIC_ORIGIN` | `https://host:8443` (lets preview pages send screenshots to the office page) |
| Preview ports the office binds | `OFFICE_PREVIEW_PORTS` | `18800-18831` (one port per preview site, lowest free first; a plain error when the range is full) |
| Preview origin seen by browsers | `OFFICE_PUBLIC_PREVIEW_ORIGIN` | `https://host:{port}` (`{port}` is the public port) |
| Public port = local port + shift | `OFFICE_PUBLIC_PREVIEW_PORT_SHIFT` | `-10000` (local 18800 is public 8800) |

The proxy listens on the public office port and on each public preview port and forwards each to its local counterpart. Each preview keeps its own origin, so root-absolute paths, modules and browser storage behave as on a static host. QA and `render_file` on the office host keep using the loopback origins.

## Stopping and restarting

Stop the office with Ctrl-C in its terminal or with SIGTERM. It does not cut the team off: every room starts nothing new (no task, review, meeting, diagnosis or audit), the runs under way may finish for up to `--drain-seconds` (90 by default), and a teammate carrying a finished task to the board gets there. The office keeps answering the page meanwhile: each room says the office is stopping, and a message you send to a teammate waits in their conversation, marked *queued*, and is read after the restart. When nothing is under way any more, or at the deadline, every room is saved and the office exits. The terminal says how many runs were still under way; each of them continues after the next start from its saved files (its task goes back to To do with a note to continue, its review runs again). A second Ctrl-C or SIGTERM ends the wait at once.

The restart recipe, for an office on port 8780:

```bash
kill -TERM "$(lsof -ti tcp:8780 -sTCP:LISTEN)"                 # graceful stop: runs under way finish, nothing new starts
while lsof -ti tcp:8780 -sTCP:LISTEN >/dev/null; do sleep 2; done  # wait until it has exited (at most the drain time and a few seconds)
.venv/bin/theoffice --port 8780                            # start again: what was cut continues by itself
```

Use a shorter drain when nothing long is running (`--drain-seconds 30`), a longer one before a planned update (`OFFICE_DRAIN_SECONDS=300`). Restarting often still costs the work of every run the deadline cuts, so restart when the rooms are quiet or after pausing them. A crash or `kill -9` stops without the drain: runs under way are interrupted, their in-flight model turn is lost, and their work continues from the saved files at the next start the same way.

What a restart never loses: a task under way goes back to To do for its owner, a review under way runs again, a revision meeting it cut meets again, and a message to a teammate it cut off before the answer is read again.

## Where things are stored

| Path | Contents |
|---|---|
| `projects/<project>/` | the project workspace the team writes into |
| `projects/<project>/.office.json` | project state: tasks, runs, conversations, decisions |
| `projects/<project>/.qa/` | QA screenshots and rendered files (`renders/`) |
| `projects/<project>/accepted-builds/`, `approved-designs/`, `dossier/` | frozen deliverables and your attachments |
| `projects/.office-layout.json` | floor names, specialties, stable room addresses, floor-pause membership and archive notes |
| `projects/.concierge.json` | reception conversations, lookup activity and consulted-room references, separate from team histories |
| `projects/.concierge-profile.json` | the office concierge's profile and optional model and turn-limit overrides |
| `projects/.inference-budgets.json` | effective input ceilings learned from context or prefill-memory rejections |
| `projects/.settings.json` | connections, models and capacities shared by all projects |
| `projects/.endpoint-keys.json` | endpoint keys shared by all rooms; owner-only file permissions (`0600`), stored separately from room state |
| `projects/.preview-sites.json` | the loopback port each preview site keeps across restarts |

Endpoint keys are bound to an endpoint ID and its URL. Editing a name preserves its key; changing the URL requires a key for the new address. Blank Token fields in the editor preserve the existing key. The API reports only whether a key is available; keys are not included in room state or project downloads. The credential file contains the keys, so keep it private when backing up or moving the installation.

Back up the `projects/` folder to keep everything. Deleting `projects/.preview-sites.json` only assigns new preview ports (browser storage tied to the old ports is left behind).

## Input and memory budgets

Connections defaults each endpoint/model to 100,000 input tokens, with 16k response headroom when a total window is known. A lower configured or discovered window wins. Long runs continue using saved, paged history instead of continually resending their entire transcript. Context and memory rejections can lower the effective ceiling, shown next to the model's setting; **Reset learned budget** removes that learned ceiling for future runs. Each endpoint owns an independent FIFO queue across its rooms and models. **Edit endpoint → Simultaneous model calls** accepts a positive whole number without an Office-imposed maximum. Leave it blank to delegate concurrency to the endpoint; there is no implicit one-call limit. Endpoint IDs have independent capacity, even on the same host. Saving a limit immediately wakes existing waiters or holds further admissions after a decrease; in-flight calls finish normally. Connections displays occupied slots, queued requests and the configured limit. Editing capacity alone preserves models and keys and does not perform model discovery. These input controls do not change inferencer allocation, output limits or memory-guard settings. See [model context capacity](../README.md#model-context-capacity).
