# Troubleshooting

Symptom first, then the cause and the fix. Setup is in [Getting started](getting-started.md), the options in [Configuration](configuration.md) and the [API reference](api.md), the rules behind a behaviour in [Team delivery](team-delivery.md).

## The office does not start

**`Address already in use`.** Another office, or another program, holds the port. Start with another `--port`, or stop the other process.

**`No module named theoffice`.** The package is not installed in the interpreter you used. Run `.venv/bin/python -m pip install -e .` and start with `.venv/bin/theoffice` or `.venv/bin/python -m theoffice.server`.

**An AbstractCore import or version error.** The office is tested with the AbstractCore release pinned in `pyproject.toml`. Reinstall with `pip install -e .` in a fresh virtual environment.

## Connections lists no models

The endpoint did not answer `/v1/models`. Check the URL ends with `/v1` and that the server is running (`curl http://127.0.0.1:1234/v1/models`). A remote provider that refuses discovery without a key shows **Needs a key**: edit the endpoint and enter it. Keys live in `.endpoint-keys.json` beside the rooms and are bound to the URL they were entered for.

## The room is dark and says "No power"

The room's endpoint cannot be reached and the office's probe failed too. The backup power unit shows what is down, since when and when the next probe is. **Restart the inferencer** probes now; **Pick another endpoint** opens Connections at the room's model. A slow reply or a wait for capacity never darkens a room; only a confirmed outage does. See [Using the office](user-guide.md#no-power-when-the-ai-inferencers-are-unreachable).

## The room is asleep: "quota" in the status

The provider refused for lack of quota and named a retry time; the room sleeps until then and the run that met it resumes where it was, without losing an attempt. Move the room (or the seat) to another endpoint in Connections and it goes on at once. Each seat of the room must have left the held endpoint for the hold to lift.

## Runs queue for an endpoint and never start

The seats say **Queued for <endpoint>** and nothing calls the model. The endpoint's in-flight token cap is lower than what the queued calls need: a call reserves its input tokens plus an output headroom of 16,384, and a run on a long task can carry 50,000 to 100,000 tokens of input. Raise **in-flight input tokens** in **Edit endpoint** to at least twice the largest call (180,000 is a safe value with a 262k-context model), or leave it blank for endpoint-managed concurrency. The change applies to the waiting calls at once. See [Configuration](configuration.md#input-and-memory-budgets).

## A run stops with a context or capacity explanation

The model's window could not hold the task and its instructions. The office lowers its learned ceiling for that endpoint and model and retries when it can reduce the request; a run that cannot fit stops with the explanation. Use a model with a larger window for that seat, raise the model's **Input context** in Connections if the server allows it, or **Reset learned budget** after giving the server more memory.

## The browser runner is unavailable

`browser_test`, `render_file` and the diagram check need Node, the npm dependencies and a browser. Run `npm install` and `npx playwright install chromium` in the repository, then restart the office. The tool reports `diagram check unavailable` or a runner error rather than guessing; a review cannot pass without it.

## The preview is blank or a resource fails to load

Each preview site runs at the root of its own loopback port and may connect only to its own origin and local `blob:`/`data:` URLs; an external request is refused by design. A page that reaches another origin shows a resource error in the browser report. If a third page cannot read the preview, check `--preview-cors` (`any` by default, `office` restricts reads to the office page). A site keeps its port across restarts; if a port is taken, the office assigns another and remembers it.

## A diagram does not render on the wall or in a document

The office draws every Mermaid fence with the wall's own pipeline and names the diagram, the error and its line in the write result; the agreement round and the review wait until all render. Fix the fence's syntax. A fence Mermaid cannot parse shows its source and the error in the file window.

## Theo asked a question and nothing starts

An open question to the customer holds new starts (work under way finishes). Answer it from Theo's raised hand or his chat, or decline it in the same form. Cleo's questions never hold the room.

## The team keeps repeating a round, or a plan is refused

The office refuses plans that do not follow the path (a round of repairs alone before the vertical slice, more items than a focus round allows) and tells the manager what to change; two verdicts of "not enough" in a row make the next round a focus round. These are the rules working. If the builder model cannot reach the bar at its reasoning level, move that seat to a stronger model or a higher reasoning level in Connections. See [Orchestration](orchestration.md#the-delivery-path).

## Slow turns on a local model

Throughput is the endpoint's, and the office's calls are long on both sides: tens of thousands of prompt tokens, and hundreds to thousands of generated tokens when reasoning is on. On most local servers prefill is serialized, so more simultaneous calls do not shorten it; generation is batched, up to the point where the server's batched or speculative decoding degrades. Measure the server's total generation rate at one, two and three simultaneous calls from its own log and keep the number that gives the highest total: on one Apple-silicon server with a 57 GB model it was two (a third call in flight halved every call's rate). Set the token cap to hold that many of the room's largest calls (see above), and give the builders a model whose window holds the task. The footer and Room settings show tokens in and out per seat, so a seat that burns the budget is visible.

## The disk fills up

Rooms keep every accepted build as its own snapshot under `accepted-builds/` and the checks' frames and reports under hidden `.qa/` folders. Archive rooms you are done with (Room settings → Archive) and delete old snapshots and caches from the project folder; the office never deletes a room's files itself.

## Tests fail in a fresh clone

Run `.venv/bin/python -m pip install -e ".[test]"`, `npm install` and `npx playwright install chromium`, then `.venv/bin/python -m pytest -q`. Tests that need a browser or a live endpoint skip when the dependency is absent. One test that measures a lock under load can be sensitive to a busy machine; rerun it alone. See [CONTRIBUTING.md](../CONTRIBUTING.md).

## Reporting a problem

Open an issue with the office's log lines around the failure, the room's event feed excerpt, the endpoint kind (local server or provider, model, reasoning level) and the version or commit. Security issues go through the private path in [SECURITY.md](../SECURITY.md).
