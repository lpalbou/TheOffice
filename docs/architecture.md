# Architecture

TheOffice is a local web application: a Python server that runs a team of six agents per project, and a browser page that shows the team in a 3D room. This page explains the components and how work flows through them. For the paradigm behind the components (bounded runs, the scheduler, the delivery path, the instruments), see [Orchestration](orchestration.md); for setup, [Getting started](getting-started.md); for the routes, the [API reference](api.md); for what is supported today, [Project status](status.md).

## Package layout

```mermaid
flowchart LR
  subgraph pkg["src/theoffice/ · the package"]
    direction TB
    server["server.py · HTTP routes, the owner's terminal, previews"]
    engine["engine.py · Office and OfficeRooms: tasks, runs, tools, recovery"]
    rules["the rules<br/>collaboration_policy · quality_path · content_plan · customer_delegate · delivery_process"]
    ctx["context<br/>context_packets · context_budget · team_context · model_context · role_history"]
    tools["tool plumbing<br/>tool_arguments · tool_feedback · tool_offer · workfiles · research_tools"]
    pool["capacity<br/>inference_pool · inference_spend · spending_control · pause_control · power"]
    stations["stations<br/>art_station · sound_station · browser_actions · designs · story"]
    ui["static/ · the page (3D office, board, wall, workstations)"]
    kits["kits/ · runtimes a product installs (motion.js)"]
    browser["browser/ · Node runners: browser-check, render-file, check-diagrams, browser-health, browser-launch"]
  end
  tests["tests/ · the suite and its browser checks"]
  scripts["scripts/ · maintenance tools"]
  docs["docs/ · this documentation, the backlog and the decision records"]
  server --> engine --> rules & ctx & tools & pool & stations
  engine -- "node" --> browser
  server -- "serves" --> ui
  tests -. "imports" .-> pkg
```

The package is installed from `src/` (`pip install -e .`) and started with the `theoffice` command or `python -m theoffice.server`. Rooms are written under `projects/` in the directory the office is started from, never inside the package.

## Components

```mermaid
flowchart LR
  subgraph Browser["Your browser"]
    UI["Office UI<br/>static/app.js · 3D room, board, chats"]
    Frames["Preview iframes<br/>one origin per site"]
  end
  subgraph Server["Office server · theoffice.server"]
    API["HTTP API<br/>/api/state · /api/run · /api/history · /api/task …"]
    Rooms["OfficeRooms / Office<br/>engine.py · tasks, runs, recovery"]
    Policy["collaboration_policy.py<br/>tool permissions · issue explanations"]
    Sites["PreviewSites<br/>preview.py · one loopback server per site"]
    Runner["Program runner<br/>programs.py · OS sandbox"]
    QA["Browser QA<br/>browser/browser-check.mjs · headless Chrome"]
  end
  Model[("OpenAI-compatible<br/>model endpoint")]
  Disk[("projects/&lt;id&gt;/<br/>.office.json · work files · accepted-builds · approved-designs · dossier")]

  UI -- "poll the light state, fetch what a view shows, send decisions" --> API
  API --> Rooms
  Rooms --> Policy
  Rooms -- "agent turns (AbstractCore)" --> Model
  Rooms -- "tools: files, search, edits" --> Disk
  Rooms --> Sites
  Rooms --> QA
  Rooms --> Runner
  API --> Runner
  Sites -- "serve site files" --> Disk
  Frames -- "load sites" --> Sites
  QA -- "load sites" --> Sites
  Runner -- "sandboxed copy" --> Disk
```

- **Office server** (`server.py`, started by the `theoffice` command) serves the UI and a JSON API bound to `127.0.0.1`. It refuses cross-origin mutations and refuses to be framed.
- **What the page polls** (`light_state.py`, `static/office-data.js`; see [The page and the state](#the-page-and-the-state)): a light state every 800 ms, the rest on demand.
- **Rooms** (`engine.py`): each project is a room with its own tasks, runs, events and agents. A shared thread pool runs agent turns; the state lock is never held during model calls, browser tests, program runs or the code workspace's file listing.
- **Agents** call the configured model through AbstractCore. Their tools read, search and edit project files, publish previews or programs, test them, and coordinate with teammates. Which tools an agent may use in each kind of work is decided in `collaboration_policy.py`.
- **Internet research** (`research_tools.py`) wraps AbstractCore's web search, search skim, URL skim and GET fetch for all roles, including read-only collaboration phases. Fetch responses are preserved under the room's hidden `.research/` directory and content is paged into context. Network IO runs outside the room state lock; program sandbox networking remains a separate permission.
- **What an agent reads** (`context_packets.py`, `role_history.py`). The system prompt of every run has three parts:
  - the agent's own profile (`You are <name>, <role>. <profile>`);
  - the rules for their role (`team_rules`): shared rules for everyone, planning and customer rules for Theo only, the engineering and browser-test rules for the teammates who build and test, the QA rules for Riley only;
  - the selected context (`project_packet`): the project brief, where the architecture stands, the shared live delivery dashboard, a detailed task index scoped to the run and its dependencies, and the team roster. Theo maintains the product contract and next usable milestone; task and QA status are projected from the actual board. The roster gives each teammate's role, what they own and when to ask them, Theo included.

  The first message of a task, review, peer review, message, meeting or consultation run starts with a **PROJECT STATUS** block (`status_digest`, at most 1,200 characters) built from the room's state and one walk of the working folder. A message or a consultation then gets the brief of its task, and finally the request. The run's request entry keeps these parts apart (`text`, `project_status`, `task_brief`; `request_message` rebuilds what was sent). Profiles follow the office default unless someone changed them (`personality_default_hash`, `reconcile_profile`). What each teammate owns is `ROLE_SCOPES`.
- **Preview sites** (`preview.py`): every runnable web site (the live project, each accepted build, each approved design) is served at the root of its own loopback port.
- **Program runner** (`programs.py`) runs non-web deliverables in AbstractCore's OS sandbox, from a disposable copy of the site.
- **Owner terminals** (`terminals.py`, `static/terminal-panel.js`, `static/computer.js`) own real POSIX pseudo-terminals outside the agent/QA sandbox. A fresh helper process acquires its controlling TTY before entering the user's shell; no threaded-server `preexec_fn` is used. The installation shares one broker, with immutable project ownership per session, a 32-live-session limit, a 120-second disconnected lease and shutdown cleanup. Explicitly scoped `/api/terminal` mutations create, resize, stop and deliver sequenced input. `/api/terminal-output` streams bounded byte-cursor replay as NDJSON without holding an Office state lock; xterm consumption applies backpressure. Input retries verify payload hashes and resume partially written packets at their byte offset. Shell output never enters polled state or saved room history. The Project computer reuses the existing file index, artifact-text reader and sandboxed file viewer.
- **Working files** (`workfiles.py`): one definition of a project's working files (regular, non-hidden files outside the saved snapshots and the dossier; symlinks never followed), shared by QA verdicts, snapshots, deliveries, program runs and the code workspace. It also follows what a page or program loads (`references`: the files its code, styles and data name, transitively, and a Python file's imports), which binds a QA verdict or a diagnosis to the task's own files instead of the whole workspace.
- **Usage statistics** (`usage_stats.py`): pure functions over a room's records: the tokens of each model turn added to its run and to the room's running totals per teammate as the turn arrives, the tasks created and solved counted from the board, and the room's elapsed time without its pauses and closed periods.
- **Browser QA** (`browser/browser-check.mjs`, with `browser/browser-health.mjs` shared by the file renderer) records console, policy and resource failures as well as assertions, and drives headless Chrome against a preview site for Riley's declarative tests; `browser/render-file.mjs` draws one project file (HTML from its site, SVG, or Markdown through the office's own viewer) so any teammate can look at it with `render_file`; `browser/check-diagrams.mjs` draws every Mermaid diagram the team writes with the wall's own pipeline, so the engine knows which one does not render (`Office.check_diagrams`).

## The page and the state

```mermaid
sequenceDiagram
  participant P as Page (app.js)
  participant D as office-data.js
  participant S as Server (theoffice.server)
  participant R as Room (engine.py)
  loop every 800 ms (5 s while the tab is hidden)
    P->>S: GET /api/state · If-None-Match
    S->>R: snapshot() under the lock: light records
    S-->>P: 304, or the light state (gzipped, ETag)
  end
  P->>D: a view shows a chat, a run, earlier events
  D->>S: GET /api/history?after= · /api/run?after= · /api/events?before=
  S-->>D: the entries after the copy it has
  D-->>P: repaint that view
```

- **The light state** (`Office.snapshot`, `light_state.py`): every run without its trace (with `trace_length` and `last_step`), every teammate without their history (with `history_length`, the last two entries, the queued messages, what they last said in the room and the check-ins they gave), the newest 300 events and `events_total`, and every task without the records no view reads. It is built from shallow copies of the live records, never a copy of the room, and serialized while the office lock is held; compressing and sending happen after the lock is released. The room list summarises the rooms the office holds from memory and reads a saved room's file only when it changed.
- **On demand** (`static/office-data.js`): the chat fetches a teammate's history (`/api/history`), the workstation fetches the selected run with its trace (`/api/run`), and **Load earlier** fetches older events (`/api/events`). Each keeps what it fetched for the room being viewed and asks only for what is new: a history or a trace only grows, so the next fetch starts where the copy ends. The polled state says when a copy is stale (`history_length`, `trace_length`, a run's `status`; a live run at every new state).
- **The wire**: `/api/state` carries an ETag and answers 304 to the page's `If-None-Match`; the state and the three routes are gzipped when the client accepts it. They are scoped like the rest of the API (`project_id`).

## How a deliverable moves through the office

```mermaid
stateDiagram-v2
  [*] --> Todo: Theo or you create a task
  Todo --> Ongoing: owner starts a run
  Ongoing --> Review: owner publishes a preview or a program
  Review --> Ongoing: QA finds defects (revision)
  Review --> Decide: QA passes · result is ready for you
  Decide --> Ongoing: you request changes
  Decide --> Done: you accept · build is saved
  Ongoing --> Recovering: run stops (technical or other failure)
  Ongoing --> Review: technical stop, result already published
  Recovering --> Ongoing: Theo restarts it with a new plan
  Done --> [*]
```

- **Todo → Ongoing** needs every dependency ready: done, passed by QA, delivered while Mara settles its verification, an internal module or document whose files are on disk while Riley's review of it is queued or under way (a failed verdict afterwards does not stop work already started; its next run is told), or, for the architecture, agreed by Linus, Ada and Riley (Riley's review of the document then runs alongside the implementation and reads only the architecture's files). Dependencies reflect actual inputs in either direction. New implementation tasks have no implicit architecture gate; explicit architecture dependencies retain their agreement behavior.
- **Review** requires real evidence: a passing browser test with interactions and assertions for web results, a passing program run for non-web results, or for a design (Ada's visual work) a render of every delivered visual and, with an HTML presentation, a passing browser test of it. The architecture, a document or a design passes only when every Mermaid diagram in it renders; the architecture's agreement round starts only then. A review that stops before its verdict runs once more with the team's direction, then goes to Mara; its file dependents may start meanwhile.
- **Decide** shows you a frozen snapshot of the reviewed files, so what you accept is exactly what was tested. Feedback from the prototype on a result in Review, or on one you accepted (reopened, its build kept), is the owner's next revision at once, like **Request changes**; on work still in progress it joins the brief. Riley reviews your corrections first, then the work that has waited longest. Accepting saves it under `accepted-builds/` as its own site.
- **Recovering** stays inside the team. For technical failures (the model's context filled, a turn produced too much, the model service failed, the run kept going without converging), Theo restarts the work with a changed approach, up to three attempts. If the task already has a published preview or program, or a document or design whose files are written, it goes to **Review** instead: Riley tests what is on disk, and no attempt is counted. Theo's diagnosis is bound to the task's own files (`Office.review_sources`), like QA's verdict; a diagnosis stopped by an unrelated cause (the task's files changing, an office restart, an outage) restarts without counting, six times per version; a run interrupted by an office restart resumes without a diagnosis. A task whose recovery failed with no automatic path left is rescued once (`rescue_stranded`: a fresh diagnosis, then a resume, then a `stuck` event). You see a plain-language explanation; you are never asked to fix it.
- **Check-ins** happen at turn boundaries of an owner's run: when the run stops making progress (no file change, publication, passing test or new look-up within the read budget, five turns since the last change, ten for a document or design; for QA, no new read, look, test or verdict), repeats itself or keeps hitting the same tool error, and every six turns, Theo (Mara for technical signals) answers in one model call with `continue` or a short direction to the owner, seeing the last ten tool calls and the deliverable's delivery rule. Two directions on stall signals (the routine check-in's do not count) without progress since the last one end the run, which then follows the rule above. Limits are constants in `collaboration_policy.py`.

## Preview sites

```mermaid
flowchart TB
  Office["Office UI · 127.0.0.1:8780"]
  Live["Live project site · 127.0.0.1:&lt;port A&gt;<br/>projects/&lt;id&gt;/"]
  Build["Accepted build · 127.0.0.1:&lt;port B&gt;<br/>projects/&lt;id&gt;/accepted-builds/&lt;key&gt;/"]
  Design["Approved design · 127.0.0.1:&lt;port C&gt;<br/>projects/&lt;id&gt;/approved-designs/&lt;key&gt;/"]
  Office -- "iframe (own origin)" --> Live
  Office -- "iframe (own origin)" --> Build
  Office -- "iframe (own origin)" --> Design
  Build -. "/dossier/ read from the project" .-> Live
```

Each site is served at its own origin, so modules, root-absolute paths, own-origin requests and browser storage work as on any static host, and nothing mixes between projects or saved builds. Ports are remembered across restarts. See [Previewing and running the team's work](deliverables.md) for the exact rules.

## Storage

Each project lives in `projects/<id>/`:

| Path | Contents |
|---|---|
| `.office.json` | tasks, runs with full traces, events, agent profiles and histories (the page polls a light view of it, see [The page and the state](#the-page-and-the-state)) |
| work files | everything the team writes (code, data, assets, documents) |
| `accepted-builds/<key>/` | immutable snapshots of results you accepted or are deciding on |
| `approved-designs/<key>/` | immutable snapshots of approved visual designs |
| `dossier/` | files you attached to the project |
| `feedback/` | screenshots captured with your comments |

`projects/.preview-sites.json` remembers each preview site's port.


## Spatial navigation

The installation owns persistent floor and room-address metadata in `office_layout.py`; a room remains the authority for tasks, runs, files and model settings. The selected floor filters rendering only. `office-building.js` draws shared corridors and destinations, `office-navigation.js` provides reception and archive views, and `agent-motion.js` supplies the articulated actor poses.

`concierge.py` owns an office-wide reception agent. It uses the shared agent worker pool, model-assignment validation and inference reservations, with an independently configurable profile that inherits installation defaults. Its model-turn limit is the configured agent limit; tool batches have no separate count cap. Each question carries the visitor’s selected floor. `POST /api/concierge` starts a question and returns a conversation id; `GET /api/concierge?session_id=…` polls its activity and answer. Its only tools are `search_projects`, `inspect_room` and `read_project_file`, enforced by a separate dispatcher. It reads live records under the shared lock and saved closed-room records directly, without loading, migrating or scheduling rooms. Model calls run outside the room lock. Conversation messages and consulted-room references persist in `projects/.concierge.json`, separate from project histories; the browser tab keeps the conversation id.

```mermaid
flowchart LR
    Layout["Office layout · floors and addresses"] --> View["Selected floor"]
    Rooms["All project rooms · work continues"] --> Status["Recorded project status"]
    Status --> Reception["Reception · read-only concierge"]
    Reception --> Model["Installation model · shared inference pool"]
    Rooms --> ReadTools["Search, room records and text files · reads only"]
    ReadTools --> Reception
    Rooms --> Archive["Archive · events, decisions, source lessons"]
    Notes["Saved archive notes"] --> Archive
    View --> Geometry["Rooms, corridors, signs and shared spaces"]
```

## Inference budgets and floor controls

`model_context.py` resolves the lower of discovered capacity and a configured ceiling, with a finite 100,000-token default input budget. `context_packets.py` measures estimated input before each generation. `context_budget.py` preserves prior input as paged run records and selects complete recent tool turns for continuation. Capacity rejections lower a persistent server/model ceiling; the immutable record remains available. `inference_pool.py` maintains an independent FIFO call queue per endpoint ID, shared across that endpoint’s rooms and models, then reserves any reported model context window. Endpoint concurrency is a positive user-defined integer with no fixed ceiling; unset means endpoint-managed. Saved limits notify current waiters immediately, and stale run snapshots cannot overwrite them. Queue callbacks execute outside pool locks to avoid lock inversion with configuration saves. Queued requests are cancellable and FIFO; an oversized reservation cannot enter an empty pool. Archived context is excluded from the light polled state.

`OfficeRooms.floor_control` owns bulk scheduling actions under the shared room lock. Layout metadata records the floor-pause token; only rooms changed by that pause receive it. Explicit room pause/resume overrides remove the token. Resume matches the token and current floor, skips closed rooms, and leaves independent pauses intact. The floor snapshot derives aggregate statistics from project summaries and live endpoint status.

`static/office-building.js` builds the common-space wing, human-scale furnishings, signs, elevator panels and doors. `static/office-navigation.js` presents their recorded information and accessible controls. Camera movement changes the viewed space without changing model assignments or stopping rooms. Room lighting distinguishes scheduling pauses from endpoint failures.

## Delivery coordination and inference pauses

[Team delivery](team-delivery.md) describes the shared dashboard, Theo’s accountability, specialist workstreams, explicit task transitions, meeting proposals and final product acceptance. `delivery_process.py` owns the small coordination layer; existing task versions and QA authority remain in `engine.py`. `pause_control.py` parks runs at inference boundaries, preserving their conversations and loop counters across restart without holding worker threads. Ordinary implementation and pending QA proceed without managerial polling.

Room occupancy is separate from durable project identity: archiving keeps `closed_at` and the project folder but releases the layout reservation, and restoration allocates a free address. `protected_office_ports()` derives owner API and preview ports for sandboxed code. macOS network-enabled program/build/agent-command processes append outbound TCP denials for those ports; unsupported port-filtering sandboxes refuse these runs. This is a local single-user boundary, not a promise of hostile-tenant isolation. See [room isolation](project-rooms.md#what-isolation-guarantees).
