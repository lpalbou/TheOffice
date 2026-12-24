# Orchestration: how the office turns a brief into a product

This page explains the paradigm behind TheOffice: what kind of multi-agent system it is, how work is scheduled and bounded, how a product moves from a brief to an accepted build, which instruments replace opinion with measurement, and what the approach costs. It is the conceptual companion to [Architecture](architecture.md) (the components) and [Team delivery](team-delivery.md) (the exact rules). For first steps, see [Getting started](getting-started.md).

## The paradigm in one sentence

TheOffice is a **deterministic process with model-written content**: the office's code decides *who* works, *when*, *on what*, *with which tools and context* and *what counts as done*; the model decides only *what to write* inside each bounded run. The agents never talk freely among themselves. Every exchange is a typed record (a task, a review, a verdict, a message) that the office schedules, stores and checks.

```mermaid
flowchart TB
  Owner["Owner<br/>one brief · decisions at acceptance · administration"]
  subgraph Office["The office · rules in code"]
    Path["Delivery path<br/>discovery → proposal → roadmap → slice → rounds → final"]
    Board["Task board and dashboard<br/>typed records, dependencies, revisions"]
    Sched["Scheduler<br/>runs, check-ins, recovery, pauses"]
    Policy["Tool policy<br/>who may call what, in which phase"]
    Context["Context assembly<br/>profile · role rules · project status · task brief"]
  end
  subgraph Runs["Bounded runs"]
    Run["One run = one fresh conversation<br/>turn cap · tool loop · saved trace"]
  end
  subgraph Instruments["Instruments"]
    Eye["browser runner · eye · ear · print"]
    Stations["art station · sound station · motion kit"]
    Checks["self-check · diagram check · validation"]
  end
  Models[("Model endpoints<br/>any OpenAI-compatible /v1, per seat")]
  Owner --> Office
  Path --> Board --> Sched --> Run
  Policy --> Run
  Context --> Run
  Run -- "turns" --> Models
  Run -- "tools" --> Instruments
  Instruments -- "measurements" --> Board
  Board -- "the room, live" --> Owner
```

Three properties follow from this shape:

- **Reproducible process.** Two rooms given the same brief walk the same road: the same stages, the same gates, the same checks. What differs is the content the model writes.
- **Evidence over claims.** A build is judged by what the instruments observed (frames, loudness, print pages, self-check results, the delegate's own use of the product), never by the builder's report of it.
- **Bounded cost.** A run holds exactly the context it needs and ends at its turn cap; tool results are cut to a size; refusals say what to change. The office measures tokens per room and per seat and shows them in the room.

## The company: six seats, one customer

A room is a project with a fixed cast. Each seat has a responsibility it protects, tools it may use and tools it may not, and a place in the room where the owner can watch it work.

| Seat | Responsibility | Typical tools |
|---|---|---|
| **Theo**, product manager | the brief's intent, the board, the dashboard, check-ins, diagnoses of stopped work, questions to the customer about outcomes only | `create_task`, `plan_items`, `update_dashboard`, `ask_customer`, `manage_task` |
| **Mara**, architect and research | the state of the art, the architecture, alternatives before a choice, escalations when QA and repair loop | research tools, `write_file`, `resolve_review`, `resolve_stall` |
| **Ada**, designer and art director | the design bar, every picture and sound the product shows, the motion | `make_image` (art station), `make_sound` (sound station), `render_file` |
| **Linus**, technical lead and engineer | correctness at the source, the walking skeleton, tools probed before chosen | `edit_file`, `write_file`, `publish_preview`, `install_kit`, `run_check` |
| **Riley**, QA | executed verification, as an engineer and as a first-time user | `browser_test` (eye, ear, print), `run_program`, `finish_review`, `finish_check` |
| **Cleo**, the customer's delegate | the customer's words and nothing of the team's; judges the proposal and every build | `record_intent`, `delegate_verdict` |

```mermaid
flowchart LR
  Customer["Customer (the owner)"]
  Cleo["Cleo · delegate"]
  Theo["Theo · manager"]
  Mara["Mara"]
  Ada["Ada"]
  Linus["Linus"]
  Riley["Riley"]
  Customer -- "brief, pictures, answers" --> Cleo
  Customer -- "decisions at acceptance" --> Theo
  Cleo -- "intent record · verdicts" --> Theo
  Theo -- "tasks, briefs, plans" --> Mara & Ada & Linus
  Mara & Ada & Linus -- "published results" --> Riley
  Riley -- "verdicts, defects" --> Theo
  Riley -. "revisions" .-> Mara & Ada & Linus
  Mara <-. "consultations" .-> Linus
```

Two rules keep the cast honest. **The customer gives the brief once** and is never asked to decide afterwards: Cleo holds their intent, the team delivers, and the owner acts only at acceptance (accept, or request changes). **Cleo speaks to Theo only**: nobody on the team can write to her, her runs hold no team record, and what she says reaches the team through the manager's plans. The owner can always write to her, and her questions never hold the room.

## Runs: the unit of everything

Every piece of work, from a task to a two-line consultation, is a **run**: one fresh conversation with a turn cap, a tool loop and a saved trace. The office assembles its context, filters its tools, bounds its results, watches its progress and saves it at every inference boundary.

```mermaid
sequenceDiagram
  participant O as Office (scheduler)
  participant C as Context assembly
  participant M as Model endpoint
  participant P as Tool policy
  participant T as Tools and instruments
  participant D as Disk (.office.json, work files)
  O->>C: start a run (kind, seat, task)
  C-->>O: profile + role rules + PROJECT STATUS + task brief
  loop up to the turn cap
    O->>M: turn (through the endpoint's FIFO queue)
    M-->>O: text and tool calls
    O->>P: may this seat call this tool in this phase?
    P-->>O: allowed, or a refusal that names what to change
    O->>T: call (arguments coerced, paths spelled, results bounded)
    T-->>O: result, cut to size, relative paths
    O->>D: save the trace (pause and restart resume here)
    O->>O: check-in at turn boundaries (stall, repetition, same error)
  end
  O-->>D: the run's result: files, a publication, a verdict, a message
```

What makes runs cheap and safe:

- **Context is selected, not accumulated.** A run gets the agent's profile, the rules of its role (planning and customer rules for the manager only, QA rules for the tester only), a short PROJECT STATUS digest built from the room's state, its task brief and the exact observations it needs. Earlier input is saved verbatim and read back in pages on demand. A builder's run never carries another task's research or the proposal documents it does not act on.
- **Tools are policy, not trust.** The collaboration policy decides which tools each seat may call in each kind of run; verdict tools exist only in QA runs, architectural resolution only for the architect on an escalation, nothing writes outside the room. Arguments sent under another tool's names are read where they have one reading and the result says so.
- **Results are bounded.** Tool results are cut to fixed sizes, edits echo only the lines they changed, browser reports are compacted; every refusal names the form expected.
- **Progress is watched.** At turn boundaries the office looks for stalls (no file change, publication or passing test within a budget), repetition and the same tool error; the manager answers once with `continue` or a direction; two directions without progress end the run, which then follows the recovery rule.
- **Pauses lose nothing.** A pause, a restart or a quota refusal parks a run at its next inference boundary; it resumes from its saved trace, without repeating completed tools.

## Scheduling: pools, queues and holds

```mermaid
flowchart LR
  subgraph Rooms["Rooms (projects)"]
    R1["Room A runs"]
    R2["Room B runs"]
  end
  Pool["Shared worker pool<br/>20 threads, no lock held during model calls"]
  subgraph E1["Endpoint 1 · FIFO queue"]
    Q1["slots: simultaneous calls<br/>tokens: in-flight input"]
  end
  subgraph E2["Endpoint 2 · FIFO queue"]
    Q2["own limits"]
  end
  M1[("local server")]
  M2[("remote provider")]
  R1 --> Pool
  R2 --> Pool
  Pool --> Q1 --> M1
  Pool --> Q2 --> M2
  M2 -. "quota refused: the room sleeps until the provider's retry time" .-> R2
```

- **One pool, many rooms.** All rooms share a bounded thread pool; the office's state lock is never held during a model call, a browser test or a program run.
- **One queue per endpoint.** Each endpoint has a first-in, first-out queue shared by every room and model that uses it, with two administrator limits: simultaneous calls and in-flight input tokens. A call reserves its input plus an output headroom before it leaves the queue. Limits are edited live and apply to waiting calls at once.
- **Seats route independently.** The room has a model; any seat can override it with its own endpoint, model and reasoning level. A room moved to another provider goes on at once.
- **Holds.** A quota refusal puts the room to sleep until the time the provider names; an unreachable endpoint darkens the room until the office's probe succeeds; a question to the customer holds new starts until it is answered (work under way finishes).

## The delivery path

A new room follows the **quality path**: a semi-deterministic road with a named owner, a written artefact and a gate at each stage. The owner sets the path's level (how many rounds) when the room is created and can change it from the room's settings.

```mermaid
flowchart TB
  Brief["Brief · pictures · level"] --> Intake["Intake<br/>Cleo records the intent in the customer's words"]
  Intake --> Discovery
  subgraph Discovery["Discovery · three documents in parallel"]
    SOTA["Mara · state of the art<br/>the bar to beat, the risks"]
    Tools["Linus · tools and probes<br/>executable probes under probes/"]
    Refs["Ada · design references<br/>the design bar"]
  end
  Discovery --> Proposal["Proposal<br/>Mara's architecture · Ada's design"]
  Proposal --> J1{"Theo: feasible,<br/>plannable?"}
  Proposal --> J2{"Cleo: what the<br/>customer wants?"}
  J1 -- no --> Proposal
  J2 -- off course --> Proposal
  J1 & J2 -- yes --> Signoff["Sign-off · roadmap on the dashboard<br/>walking skeleton → vertical slice → alpha → beta → release"]
  Signoff --> Base["Round 0 · the base<br/>the central journey on a minimal case, with a self-check"]
  Base --> Slice["Round 1 · the vertical slice<br/>one part of the product at the quality the whole must have"]
  Slice --> Rounds["Rounds 2…N · content items<br/>one new file each, a fresh run per item"]
  Rounds --> Check["Check of the whole build<br/>Riley: engineering rows and user rows"]
  Check --> Verdict["Cleo uses the product<br/>on course? enough?"]
  Verdict -- "not yet · changes" --> Rounds
  Verdict -- "enough, or the level's rounds used" --> Final["Final · the owner accepts or requests changes"]
```

- **Discovery before anything is proposed.** The bar to beat is written down from what exists; the tools are probed with numbers; the design references name what quality looks like. The proposal is written from these three documents.
- **A proposal judged twice.** The manager judges feasibility and plannability; the delegate judges it for the customer. Both must accept before the first task is created.
- **Depth before breadth.** The base is a walking skeleton whose content is registered, not hard-coded, with a self-check the office runs. Round 1 is a vertical slice: one part of the product complete in look, sound, pacing and feedback, so that the delegate judges the bar on something real.
- **Items in fresh runs.** A round is a plan of items (a unit, a core change, or a fix), each a new file built in its own run. The self-check is the item's acceptance; no review run per item.
- **Two seats in every check.** After each round, QA checks the whole build as an engineer (tests, errors, performance, size, each with numbers) and as a first-time user (moments of use with a severity). Then the delegate uses the product three times on its ordinary path and says whether the team is on course and whether the build is enough.
- **The loop ends.** When the delegate says the build is enough, or when the level's rounds are used, the last checked build goes to the owner. Two verdicts of "not enough" in a row make the next round a focus round of at most eight items on what she looked at.

## Content rounds up close

```mermaid
sequenceDiagram
  participant Theo
  participant Office
  participant Builders as Ada · Linus · Mara
  participant Riley
  participant Cleo
  Theo->>Office: plan_items(round): units, core items, fixes
  Office-->>Theo: accepted rows, refused rows with the reason
  loop each item, in parallel where files allow
    Office->>Builders: a fresh run with the item's brief
    Builders->>Office: files written, report_progress(ready)
    Office->>Office: run the self-check (selfcheck.json)
    Office-->>Builders: red: the failing unit, to fix in this run
  end
  Office->>Riley: check of the whole build
  Riley->>Office: finish_check: engineering rows, user rows, defects by severity
  Office->>Cleo: use the build (the check's task)
  Cleo->>Office: delegate_verdict: course, enough, up to four changes, what to keep
  Office->>Theo: plan the next round (her section first)
```

## Instruments: measurement instead of opinion

| Instrument | What it does | Who uses it |
|---|---|---|
| **Browser runner** (`browser_test`) | plays the product in headless Chrome: keys, clicks, assertions, screenshots after each step; records console, policy and resource failures | Riley, Cleo, builders checking their own work |
| **The eye** (`frames` step) | captures a short burst of frames and reports what moved, how much and where | Riley on animation claims |
| **The ear** (`listen` step) | taps every AudioContext and media element and reports loudness, silence, sudden events and an eight-band fingerprint | Riley at the title, in each scene, at an event |
| **Print** (`print` step) | prints the page to PDF and reports its pages and layout figures | Riley on books, reports and sheets |
| **Render** (`render_file`) | draws one file (SVG, HTML, Markdown, images) so a teammate can look at it | any seat |
| **Diagram check** | draws every Mermaid diagram the team writes; a diagram that does not render blocks the agreement round | the office, on every write |
| **Self-check** | the product's own registry of units, run by the office when a builder says an item is ready | the office |
| **Art station** (`make_image`) | original pictures from an image model: sprite sheets with their atlas, plates, scenes; the customer's pictures are never sent to the model | Ada |
| **Sound station** (`make_sound`) | a deterministic synthesizer: music loops from a mood or a score, effects from recipes, with a fingerprint beside each clip | Ada |
| **Motion kit** (`install_kit("motion")`) | a runtime the product loads: sprites from atlases, tweens, parallax, particles, shake, flash, slow motion, sequences | Linus, Ada |
| **Program runner** (`run_program`) | runs a published program in the OS sandbox from a disposable copy, with arguments and input | Riley |

The office's own wall shows the result of this: the task board with its columns, the architecture diagrams with their agreement marks, the selected designs with their prints, and a product the owner can try on the project computer.

![The task board of a room in its content rounds](images/task-board.jpg)

![The designs wall, with each design's prints and status](images/designs-wall.jpg)

## Recovery, pauses and restarts

```mermaid
stateDiagram-v2
  [*] --> Running
  Running --> Parked: pause, restart, quota refused
  Parked --> Running: resume · the provider's retry time · another endpoint
  Running --> Stalled: no progress, repetition, same error
  Stalled --> Running: a direction from the manager
  Stalled --> Recovering: two directions without progress
  Running --> Recovering: technical failure (context full, service failed)
  Recovering --> Running: Theo restarts it with a changed approach (three attempts)
  Recovering --> Review: a result is already published: QA tests what is on disk
  Recovering --> Escalated: Mara decides retest, repair or hold
  Running --> Review: the owner publishes
```

Technical problems stay inside the team. The owner sees a plain-language explanation of what happened and what the team is doing, never a request to fix it. An office restart loses no work: a task under way goes back to the board, an interrupted review runs again, a message cut off is read again.

## Pros and cons

The approach has a clear profile. It is a good fit for complete products that must be judged by use (games, tools, books, dashboards) and a poor fit for a one-file script or a chat.

**Strengths**

- **A process you can audit.** Every stage has a written artefact, every claim has a measurement, every run has a trace the owner can open at the workstation. Decisions are records, not messages lost in a chat log.
- **Depth over the model's habit of breadth.** Fresh runs per item and a vertical slice before breadth counter the model's tendency to write one compact pass and declare the work done.
- **A customer who is not a prompter.** One brief, then decisions only at acceptance. The delegate judges with the customer's words, apart from the team's knowledge, so the product is held to the brief rather than to what the team found convenient.
- **Model-agnostic and mixed.** Any OpenAI-compatible endpoint, per seat: a strong remote model for the manager and a local model for the builders, or the reverse, with reasoning levels per seat and live limits per endpoint.
- **Resilient and resumable.** Pauses, restarts and quota holds park runs at inference boundaries; nothing is lost and nothing is repeated.
- **Observable.** The 3D office is a live visualization of the process state: who is working, queued, consulting, waiting for capacity, dark for lack of power; the board, the wall and the dashboard are the records themselves.

**Costs and limits**

- **Tokens and time.** A complete product on the quality path runs through many rounds of many items, each a fresh run with its own context: tens of millions of input tokens and a hundred or more tasks are ordinary for a browser game. The office makes the cost visible and bounded, not small.
- **The model sets the ceiling.** The path cannot make a weak builder model draw or compose well; it can only measure the result and ask for the change. Low reasoning levels and small context windows show as refused plans, stalls and repeated defects.
- **Ceremony on small work.** Discovery, a proposal judged twice and a roadmap are the wrong tools for a script of fifty lines. The path is the default for new rooms; direct tasks from the owner remain possible in any room.
- **The manager is a serial point.** Plans, check-ins and diagnoses go through Theo; an open question to the customer holds new starts.
- **Instruments measure, they do not taste.** The eye counts motion and the ear measures loudness; whether the scene is beautiful is the delegate's judgment from pictures, and the owner's at acceptance.
- **A local, single-owner system.** The office binds to loopback, previews run on loopback ports, and isolation between rooms is a working boundary, not hostile-tenant isolation. Build steps and server-backed applications are not previewed yet.
- **Concurrency is the endpoint's.** Throughput is set by what the server can batch; a local model serving several seats at once gives each a slower turn, and past the server's batching sweet spot the total falls too. The limit is measured per server, not chosen.

### Compared with other paradigms

| Paradigm | What it does well | Where TheOffice differs |
|---|---|---|
| One long-context coding agent | fast on small, well-specified changes; one conversation to read | the office splits work into bounded runs with selected context, and adds independent QA and a delegate, at a higher token cost |
| Free-form multi-agent chat (agents message each other until done) | flexible; emergent division of labour | the office allows no free exchange: every interaction is a typed record scheduled by code, so cost and progress are bounded and auditable |
| Fixed pipelines and workflow graphs | reproducible; cheap when the steps are known | the office is a pipeline whose steps are stages and gates, but each step's content is a tool-using run that can plan, repair and escalate |
| Human software team | judgment, taste, accountability | the office borrows the roles, the board, the reviews and the acceptance test, and replaces trust with instruments |

## Where to read the exact rules

- [Team delivery](team-delivery.md): the complete rules of the quality path, the delegate, the stations, the check-ins and the handoffs.
- [Architecture](architecture.md): the components, the page and its state, the lifecycle of a deliverable, storage.
- [Previewing and running the team's work](deliverables.md): how results are served, run, tested and accepted.
- [Configuration](configuration.md): endpoints, limits, budgets and storage paths.
- [API reference](api.md): the server's routes and the agents' tools.
