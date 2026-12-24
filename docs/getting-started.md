# Getting started

This page takes you from a clone to a first room that builds something. For what the office is, read the [README](../README.md); for how the delivery works, [Orchestration](orchestration.md); when a step fails, [Troubleshooting](troubleshooting.md).

## Requirements

- Python 3.10 or newer.
- Node 18 or newer, for the browser runner that plays, listens to and renders what the team builds.
- Git.
- One OpenAI-compatible `/v1` endpoint: a local server (LM Studio, Ollama, vLLM, oMLX, llama.cpp) or a remote provider with a key. Image generation is optional and needs an endpoint that serves an image model.

## Install

```sh
git clone https://github.com/lpalbou/TheOffice.git
cd TheOffice
python3 -m venv .venv
.venv/bin/python -m pip install -e .
npm install
npx playwright install chromium
```

`pip install -e .` installs the `theoffice` package from `src/` with its pinned AbstractCore release, the inference and tools layer the agents run on. `npm install` brings the browser runner's dependencies; Playwright downloads a Chromium it drives headless. Google Chrome, when installed, is used instead.

## First run

```sh
.venv/bin/theoffice --port 8780
```

`python -m theoffice.server --port 8780` is the same command. Open **http://127.0.0.1:8780/**. The office binds to loopback; rooms are written under `projects/` in the directory you start from. Keep the terminal open and stop with Ctrl+C: runs under way may finish for up to 90 seconds, then the office exits and resumes them at the next start.

## Connect a model

Open **Connections** (the network icon in the header), **Add an endpoint**, and enter a name, the base URL (for example `http://127.0.0.1:1234/v1`) and a key if the server needs one. **Refresh** lists the models the endpoint serves with their context windows. Under **This room's model** (or **Default for new rooms** when no room is open) choose the endpoint, a model and a reasoning level, then **Save & test**.

![Connections: the room's model and each seat's own endpoint, model and reasoning](images/connections.jpg)

Two limits on each endpoint matter for throughput: **Simultaneous model calls** (how many runs may call the endpoint at once) and the in-flight input-token cap. A call reserves its input tokens plus an output headroom before it starts; set the cap to hold as many of the largest calls as you allow at once (a room's calls run up to about 100,000 tokens), or leave it blank for endpoint-managed concurrency. The number of simultaneous calls that gives the most work per hour is the server's own: see [Troubleshooting](troubleshooting.md#slow-turns-on-a-local-model). See [Configuration](configuration.md#input-and-memory-budgets).

Alternatively, set `OFFICE_BASE_URL`, `OFFICE_MODEL` and `OFFICE_API_KEY` in the server's environment before starting. Keys are stored in `.endpoint-keys.json` beside the rooms, never in the room files.

## Open a room

**New project** asks for a title, your brief, optional pictures or documents, the room's model and its **level**: how many rounds the team may spend before the last checked build goes to you. Write the brief as you would to a studio: what the product is, who it is for, what the first ten minutes should feel like, what would disappoint you. References you attach set density and mood; the team builds original content.

What happens next, without you:

1. **Intake.** Cleo, the customer's delegate, records your intent in your own words.
2. **Discovery.** Mara writes the state of the art, Linus probes the tools, Ada writes the design references.
3. **The proposal.** Mara's architecture and Ada's design, judged by Theo for feasibility and by Cleo for you.
4. **The build.** A base, a vertical slice, then content rounds; after each round a check of the whole build and Cleo's verdict.
5. **The final.** When Cleo finds the build enough, or the level's rounds are used, it opens for you as an acceptance test: try it, tick what works, **Accept** or **Request changes**.

![A room at work: the team at their desks, the board and the wall behind them](images/room.jpg)

You can watch any seat at its workstation (click the monitor), read the room conversation and events in the sidebar, open the **Task board**, the **Architecture** and **Designs** walls and the **Prototype** on the project computer. Write to Theo for a product question, to Cleo to add to your brief, or use **＋ Task** to assign work directly. Pause the room, a floor or the whole office at any time; nothing is lost.

## Where things are

| Path | Contents |
|---|---|
| `projects/<room>/` | the team's files: code, assets, documents |
| `projects/<room>/.office.json` | tasks, runs with their traces, events, profiles |
| `projects/<room>/accepted-builds/` | immutable snapshots you accepted or are deciding on |
| `projects/<room>/dossier/` | the files you attached |
| `projects/.settings.json`, `.endpoint-keys.json` | endpoints, selections and keys |

## Next steps

- [Using the office](user-guide.md): every view, control and decision, room by room.
- [Orchestration](orchestration.md): the paradigm, the delivery path, the instruments, the pros and cons.
- [Configuration](configuration.md): ports, folders, CORS modes, budgets, reverse proxies.
- [API reference](api.md): the server's routes and the agents' tools, for scripts that administer the office.
- [Troubleshooting](troubleshooting.md): when the office does not start, no model is listed, a room goes dark or runs queue without end.
