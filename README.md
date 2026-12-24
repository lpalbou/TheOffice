# TheOffice

**Administer a swarm of agents.** TheOffice runs a small company of language-model agents from one brief to a delivered product, and gives its owner the controls of an administrator rather than the seat of a prompter. Each room is a project with a cast of six seats: a manager who plans and keeps the dashboard, an architect, a designer and art director, an engineer, a tester who measures, and the customer's delegate who judges every build in the customer's own words. The office is the rules between them: who may write what, what counts as proven, when a round ends, when the product is done.

[![CI](https://github.com/lpalbou/TheOffice/actions/workflows/ci.yml/badge.svg)](https://github.com/lpalbou/TheOffice/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Docs](https://img.shields.io/badge/docs-index-teal.svg)](docs/README.md)

![A room at work: six seats, the task board, the architecture and the designs on the wall, the room conversation beside them](docs/images/room.jpg)

## What you control

- **Models and endpoints.** Any OpenAI-compatible `/v1` endpoint, local or remote, per room and per seat, with its reasoning level; simultaneous-call and in-flight-token limits per endpoint, edited live; the office measures each server's context window and reports tokens per room and per seat.
- **Work and spending.** Pause and resume a room, a floor or the whole office; caps on rounds and on spending; a quota refusal puts a room to sleep until the provider's retry time, and a room moved to another provider goes on at once.
- **The delivery path.** A semi-deterministic road from discovery (state of the art, tools probed, references) to a proposal judged twice (by the manager for feasibility, by the delegate for the customer), a roadmap, a walking skeleton, a vertical slice, content rounds built item by item in fresh runs, a check of the whole build after every round, and a final the delegate accepts.
- **Instruments, not opinions.** A browser runner that plays the product (keys, frames, sound, print), an eye that measures motion between frames, an ear that measures loudness and bands, a sound station that synthesizes music and effects, an art station for original pictures, a motion kit the products load. Checks report measurements and name defects.
- **Memory and cost.** Each run gets the contracts and the exact observations it needs and nothing else; tool results are bounded; every refusal names what to change.

You give the brief once and decide only at acceptance. The team builds original products: references set density and mood, never content.

## How it works

TheOffice is a **deterministic process with model-written content**. The office's code decides who works, when, on what, with which tools and context, and what counts as done; the model decides only what to write inside each bounded run. Agents never chat freely: every exchange is a typed record the office schedules, stores and checks.

```mermaid
flowchart LR
  Brief["Brief"] --> Intake["Intake<br/>the delegate records the intent"]
  Intake --> Discovery["Discovery<br/>state of the art · tools probed · design references"]
  Discovery --> Proposal["Proposal<br/>architecture + design, judged twice"]
  Proposal --> Base["Base and vertical slice"]
  Base --> Rounds["Content rounds<br/>one fresh run per item"]
  Rounds --> Check["Check of the whole build<br/>engineer rows · user rows"]
  Check --> Verdict{"Delegate:<br/>enough?"}
  Verdict -- "not yet" --> Rounds
  Verdict -- "yes" --> Final["Acceptance test<br/>you accept or request changes"]
```

Read [Orchestration](docs/orchestration.md) for the paradigm, the scheduler, the instruments and an honest list of pros and cons, with diagrams.

## Quick start

Python 3.10 or newer, Node 18 or newer, Git, and one OpenAI-compatible `/v1` endpoint.

```sh
git clone https://github.com/lpalbou/TheOffice.git
cd TheOffice
python3 -m venv .venv
.venv/bin/python -m pip install -e .
npm install && npx playwright install chromium
.venv/bin/theoffice --port 8780
```

Open **http://127.0.0.1:8780/**, add an endpoint in **Connections**, pick a model, then **New project** with your brief. Rooms are written under `projects/` where you started the office. [Getting started](docs/getting-started.md) walks through each step; [Troubleshooting](docs/troubleshooting.md) covers what can go wrong.

## A tour

| | |
|---|---|
| ![The floor: every room at a glance](docs/images/office-floor.jpg) | ![The task board of a room in its content rounds](docs/images/task-board.jpg) |
| **The floor.** Rooms on floors with corridors, a reception with a read-only concierge, an archive, and a power station per floor. Paused rooms are unlit; a room whose endpoint is down goes dark. | **The task board.** Backlog, To do, In progress, Review, Done, Cancelled; dependencies, revisions and the team's notes. Drag a post-it, click a column, find a task. |
| ![The designs wall](docs/images/designs-wall.jpg) | ![The architecture wall](docs/images/architecture-wall.jpg) |
| **The designs wall.** One framed print per picture, page and document of each design, with its status: proposal, approved, superseded, retired, rejected. | **The architecture wall.** One print per Mermaid diagram of the architecture, marked agreed, changed since agreement or awaiting agreement. |
| ![Connections: the room's model and each seat's own](docs/images/connections.jpg) | |
| **Connections.** The room's model, and under it what each seat actually runs on: endpoint, model, reasoning, turns. Shared endpoints with their limits and discovered models. | |

What comes out: products the office delivered on this path, played here by its own browser runner.

| ![An original side-scrolling action-adventure, built on the quality path](docs/images/product-hollow-crown.jpg) | ![An original vertical shooter with painted plates from the art station](docs/images/product-aurora.jpg) |
|---|---|
| An original action-adventure: painted plates from the art station, music from the sound station, animation from the motion kit. | An original shooter: title screen, sectors, a how-to-play guide the delegate asked to keep. |

## Documentation

- [Documentation index](docs/README.md): every page, with when to read it.
- [Getting started](docs/getting-started.md): install, connect a model, open a room, where the files are.
- [Orchestration](docs/orchestration.md): the paradigm, roles, runs, scheduling, the delivery path, instruments, recovery, pros and cons.
- [Architecture](docs/architecture.md): components, the page and its state, the lifecycle of a deliverable, storage.
- [API reference](docs/api.md): the command line, the HTTP routes, the agents' tools.
- [Using the office](docs/user-guide.md): every view, control and decision as the owner sees them.
- [FAQ](docs/faq.md) and [Troubleshooting](docs/troubleshooting.md).
- [CHANGELOG.md](CHANGELOG.md), [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md).

## Repository layout

```text
src/theoffice/      the package: engine, server, rules, context, stations, tool policies
  static/           the page: 3D office, board, wall, workstations
  kits/             runtimes a product installs (motion.js)
  browser/          Node runners: browser-check, render-file, check-diagrams
tests/              the suite (about two thousand tests) and the browser checks
scripts/            maintenance tools (llms-full.txt generator, campaign scripts)
docs/               documentation, backlog, decision records, room reviews, images
experiments/        recorded collaboration campaigns
```

## Development

```sh
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m pytest -q      # the Python suite
npm run test:browser               # the browser-side checks
```

Every tool the agents can call was reviewed adversarially by script (argument coercion, path spelling, concurrency, result sizes, retries). See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and [Project status](docs/status.md) for what is supported today.

## License

MIT, see [LICENSE](LICENSE). TheOffice runs on [AbstractCore](https://github.com/lpalbou/abstractcore); other credits are in [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md).
