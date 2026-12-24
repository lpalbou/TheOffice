# API reference

TheOffice has three surfaces: the command that starts the server, the HTTP routes the office page uses (and scripts may use to administer rooms), and the tools the agents call inside their runs. This page lists each of them. Setup is in [Getting started](getting-started.md); variables, ports and storage in [Configuration](configuration.md); the meaning of the records behind the routes in [Architecture](architecture.md).

The HTTP routes are the office's own interface: they are stable in practice and used by the test suite, but they are not versioned and may change between releases. Scripts that depend on them should pin a release.

## Command line

```sh
theoffice [--port 8766] [--projects ./projects] [--preview-cors any|office|off] [--public-origin ORIGIN] [--drain-seconds 90]
python -m theoffice.server ...   # the same entry point
```

| Option | Default | Meaning |
|---|---|---|
| `--port` | `8766` | the office page and API, bound to `127.0.0.1` |
| `--projects` | `./projects` | the folder that holds the rooms; created on first use |
| `--preview-cors` | `any` | who may read preview sites cross-origin: any page, the office page only, or nobody |
| `--public-origin` | empty | the origin browsers reach the office at behind a reverse proxy |
| `--drain-seconds` | `90` | on SIGTERM or Ctrl+C, how long runs under way may finish before exit |

The environment variables (`OFFICE_BASE_URL`, `OFFICE_MODEL`, `OFFICE_API_KEY`, the image-model and preview variables) are listed in [Configuration](configuration.md#settings-at-a-glance).

## HTTP routes

All routes are under `/api/`. Reads are `GET` with query parameters; everything else is `POST` with a JSON body. A request about a room carries `project_id`; a request that names a room other than the active one is rejected, and installation-wide routes (endpoints, models, floors, layout) take no room. Mutations from an origin other than the office page are refused.

### Reads

| Route | Parameters | Returns |
|---|---|---|
| `/api/state` | `project_id` | the light state of the room: runs without their traces, teammates without their histories, the newest events, every task; carries an ETag and answers `304` to `If-None-Match` |
| `/api/run` | `id`, `after` | one run with its trace from entry `after` |
| `/api/history` | `agent`, `after` | a teammate's history from entry `after` |
| `/api/events` | `before`, `limit` | older events, newest first |
| `/api/files` | `project_id` | the room's file index |
| `/api/artifact-text` | path | a text file of the room, for the file window |
| `/api/attachment` | name | a file of the dossier |
| `/api/qa-image` | path | a browser frame or screenshot recorded by a check |
| `/api/task-experiments` | `project_id` | the task experiment history |
| `/api/archive` | `project_id` | the room's deliverables as a ZIP (hidden files, histories and links excluded) |
| `/api/office-history` | | the office-wide history read by the archive view |
| `/api/concierge` | `session_id` | the reception agent's activity and answer |
| `/api/concierge-profile` | | the concierge's profile |
| `/api/terminal-session`, `/api/terminal-output` | session | the owner's terminal: metadata and a bounded NDJSON replay of its output |

### Rooms, floors and settings

| Route | Body | Effect |
|---|---|---|
| `/api/project` | `title`, `brief`, `level`, `path`, `model_config`, `floor_id`, `room_slot`, `program_network_enabled`, `initial_attachment_names`, `defer_kickoff` | creates a room and starts its intake and kickoff |
| `/api/project` | `id` | opens (selects) an existing room |
| `/api/project` | `id`, `action`: `pause`, `resume`, `archive`, `restore`, `close`, `reopen` | changes the room's state; a paused room starts no new run, work under way finishes |
| `/api/project` | `id`, `action: "rounds"`, `rounds` | sets the cap on content rounds: a number, `0` for none, `null` for the level's default |
| `/api/settings` | `theme`, `title`, `level`, `floor_id`, `program_network_enabled`, or the model fields | room settings, or the room's model (saved separately) |
| `/api/agent` | `agent`, then any of `endpoint_id`, `model`, `reasoning`, `turn_limit`, `tools`, `profile` | a seat's own endpoint, model, reasoning level, turn cap, tool set or profile; the manager cannot be given implementation tools |
| `/api/endpoint` | `id`, `name`, `base_url`, `api_key`, `max_concurrent_requests`, `max_concurrent_input_tokens`, `model_contexts`, `model_limits`, `reset_budget_model` | creates or edits a shared endpoint; limits apply to waiting calls at once |
| `/api/models` | `id` | discovers the models an endpoint serves, with their context windows |
| `/api/test` | | checks the room's model connection |
| `/api/office-floor` | floor and action | pauses or resumes every room of a floor, or activates every room |
| `/api/office-layout` | layout fields | names and organizes floors; moves rooms |
| `/api/power` | | probes the room's endpoint now, after an outage |
| `/api/project-budget`, `/api/project-budget-ack` | | the room's spending cap and the acknowledgement of a cap reached |
| `/api/open-folder` | | opens the room's folder in the file manager |

### Work and decisions

| Route | Body | Effect |
|---|---|---|
| `/api/kickoff` | | starts the manager's kickoff when creation deferred it |
| `/api/task` | task fields, `action` | creates, edits, moves or cancels a task (a cancellation needs a reason) |
| `/api/chat` | `agent`, `message`, attachments | a message to a teammate: a product question to Theo, an addition to the brief for Cleo, a direct message to anyone |
| `/api/customer-answer` | `id`, `answer`, `assignment_action` | answers a question Theo or Cleo asked |
| `/api/attachments` | `name`, `data` | adds a file to the dossier |
| `/api/review` | `id` | queues QA's independent review of a task |
| `/api/peer-review` | `run_id`, `agents`, `focus`, `artifact` | read-only peer reviews of a run by chosen teammates |
| `/api/presentation` | `id` | prepares the acceptance test of a result (a frozen copy of the reviewed files) |
| `/api/changes` | `id`, `feedback` | requests changes: the feedback becomes the next revision |
| `/api/design` | design fields | accepts a design, or updates its record |
| `/api/screen-feedback` | `project_id`, image, message | a captured preview frame with a comment, sent to the owner of that work |
| `/api/program-run` | `task_id`, `args`, `stdin`, `source` | runs a published program for the owner |
| `/api/stop` | `id` | stops a run: no further tool action; an in-flight model request may finish |
| `/api/clear` | | clears a teammate's conversation |
| `/api/terminal` | session actions | creates, resizes, stops or feeds the owner's terminal |
| `/api/concierge`, `/api/concierge-stop`, `/api/concierge-profile` | question, floor | asks the read-only reception agent, stops it, edits its profile |

### An administration example

```sh
# create a room on the quality path, at the default level
curl -s -X POST http://127.0.0.1:8780/api/project -H 'Content-Type: application/json' \
  -d '{"title":"Tide tables","brief":"A browser tool that ...","path":"quality"}'

# move one seat to another endpoint and reasoning level
curl -s -X POST http://127.0.0.1:8780/api/agent -H 'Content-Type: application/json' \
  -d '{"project_id":"<room id>","agent":"Linus","endpoint_id":"<endpoint id>","model":"<model>","reasoning":"medium"}'

# three simultaneous calls on an endpoint, 180,000 input tokens in flight together
curl -s -X POST http://127.0.0.1:8780/api/endpoint -H 'Content-Type: application/json' \
  -d '{"id":"<endpoint id>","max_concurrent_requests":3,"max_concurrent_input_tokens":180000}'

# pause the room before a restart
curl -s -X POST http://127.0.0.1:8780/api/project -H 'Content-Type: application/json' \
  -d '{"id":"<room id>","action":"pause"}'
```

## The agents' tools

Every run receives the subset of these tools its seat and phase allow (`collaboration_policy.py`); a call outside the policy is refused with the reason. Arguments are coerced to the tool's signature where they have one reading, paths are spelled against the room's listing, results are bounded and paths in results are relative to the room.

| Group | Tools |
|---|---|
| Read the room | `project_info`, `task_details`, `task_experiments`, `read_file`, `list_files`, `search_files`, `render_file` |
| Research | `web_search`, `skim_websearch`, `skim_url`, `fetch_url` |
| Write | `write_file`, `edit_file`, `validate_files`, `execute_command` (off by default; OS sandbox, 30 s) |
| Publish and run | `publish_preview`, `publish_program`, `run_program`, `run_check`, `install_kit` |
| Stations | `make_image` (art station), `make_sound` (sound station) |
| Verify | `browser_test` (steps: `goto`, `press`, `click`, `assert`, `evaluate`, `frames`, `listen`, `print`, …), `finish_review`, `finish_check`, `resolve_review`, `resolve_stall` |
| Plan and coordinate | `create_task`, `revise_task`, `manage_task`, `create_replacement`, `plan_items`, `update_dashboard`, `report_progress`, `whiteboard_write`, `retire_design` |
| Talk | `send_dm`, `consult_specialist`, `go_talk_to`, `ask_customer`, `answer_customer`, `delegate_feedback` |
| The delegate | `record_intent`, `delegate_verdict` |

`browser_test` takes structured steps, for example `{"action":"assert","expression":"document.title","expected":"Tide tables"}`; a step given as a command string is an argument error, not a browser outage. A `frames` step reports what moved between captured frames; a `listen` step reports loudness, silence, sudden events, an eight-band fingerprint and the share of media playing outside the audio graph; a `print` step reports the pages of the printed layout.

## Python

The package can be driven from Python for tests and tools. `theoffice.server.main(argv)` starts the server; `theoffice.engine.OfficeRooms` holds the rooms and `theoffice.engine.Office` one room, with the same operations the routes call (`create`, `select`, `set_agent`, `save_endpoint`, `pause_project`, `resume_project`, `set_rounds`). The test suite under `tests/` shows these in use with an injected deterministic model. The Python surface is internal and changes with the engine; prefer the HTTP routes for scripts.

See [Troubleshooting](troubleshooting.md) for the errors these surfaces report and what to do about them.
