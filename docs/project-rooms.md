# Independent project rooms

Decision date: 2026-11-09. Scope: the local Office3D server and browser.

## Decision question

How can customers move between visible rooms while each project's agents continue working independently?

## Current reality and evidence

`Office` owns mutable project, agents, tasks, runs, meetings and workspace paths. Its worker methods use `self` throughout a run. `open_project` replaces those fields and requires an idle team. The server previously held one `Office`, and the scene rendered one room. Removing the idle guard alone would direct existing workers into another project's files and state.

The served process and source were checked separately: the live app still used the single-office implementation when this work began. Existing project data lives in one `.office.json` per project; endpoint definitions are app-wide, and run configurations are captured when runs start.

## Alternatives

| Alternative | Ownership and isolation | Migration cost | User impact | Operations | Reversibility / evidence gaps |
|---|---|---|---|---|---|
| Swap a single office's context around each action | Every tool and asynchronous callback needs a context guard | High despite a small initial patch | Can look seamless until work crosses projects | Difficult to diagnose races | Poor; current worker methods depend on mutable `self` |
| Keep one Office instance per project behind an app manager | Each team retains its files, runs, conversations and lock; manager owns selection and shared connections | Moderate; retain project file format | Navigation never stops active work | One server, bounded worker execution, background ticking | High; compatibility with standalone Office tests |
| Separate server process per room | Strongest process and failure separation | High; new lifecycle, IPC and port allocation | Same desired UI | More processes and operational failure modes | Viable later if untrusted project execution needs process isolation |

## Recommendation

**Recommend:** keep stable Office instances per project. Selection changes the viewed room only. Scoped API requests resolve their destination once; navigation cannot redirect them. Shared endpoint definitions and credentials belong to the app manager, while model defaults and overrides belong to the project. Existing runs retain captured configuration.

The 3D scene uses stable project positions. The selected room has full interactive furnishings; neighboring rooms have separate scene groups, materials, project labels and team snapshots. Camera travel changes position between those rooms. First arrival remains immediate. Themes are per room and never recolor neighboring rooms: each neighboring room is drawn with its own theme's materials, decor and light (`src/theoffice/static/room-themes.js` holds the six themes as data; `src/theoffice/static/room-decor.js` builds them). A new project takes the theme the fewest rooms use.

## Review execution and tensions

Backend and spatial workers proposed implementations independently; an adversarial reviewer checks concurrent execution and stale UI/API responses. Root integrates theme settings and validates the whole flow. No external coordination hub is required; Agora was unavailable with connection refused.

In-process rooms isolate application state, not hostile code or operating-system resources. More rooms also mean more background activity; the manager must bound worker resources and isolate tick failures. Loading persisted work must preserve restart interruption semantics rather than silently treating old active runs as still running.

## Acceptance evidence

- Two delayed model runs continue concurrently across room selection and creation.
- Tool writes, histories, approvals, credentials and run configuration stay in the originating project.
- A stale request cannot mutate the room that happens to be selected later.
- Each project's previews run on their own origins; downloads retain explicit project identity.
- Distinct rooms remain visible and independently themed; selection travels between stable positions.
- Theme controls are discoverable from the header and changes persist only to that room.

Process-per-room isolation should be reconsidered if projects execute mutually untrusted code or resource limits cannot be enforced adequately in one server.

## Implemented contracts and checks

`OfficeRooms` retains project instances and shares one reentrant lock and a pool of 20 workers. Network model calls run outside that lock. Each request captures its project instance; changing the viewed project does not redirect an in-flight request. A run captures its credential in memory alongside its saved non-secret configuration. A room tick failure is reported in that room while other rooms continue.

The browser serializes room selection and creation through one navigation coordinator. Intermediate or stale polling responses cannot override the latest destination. Neighboring rooms clone static furnishings with independent theme materials; task cards, conversation notes and live monitor content are not copied across projects.

The concurrent execution and scoped HTTP checks are in `tests/test_parallel_rooms_adversarial.py`; browser checks cover `tests/room-navigation-races-browser.mjs`, `tests/rooms-browser.mjs`, and `tests/room-theme-browser.mjs`. These use isolated temporary projects and deterministic providers, never the customer's live model or project files.

Room settings also lets you rename a room (1–120 characters). The room keeps its project ID, folder and history. The program network toggle is per room and off by default; see [program runs](deliverables.md#programs-and-other-non-web-results). Overview strips show only the current working-agent count, room time (hours:minutes, excluding paused and closed periods), and the pause/resume control. A hand and pending count appear whenever the room needs your attention. Hover over a room or its strip, or focus its controls with the keyboard, to see the full project name.

## Floors, reception and archive

The office opens in the floor overview, showing one floor at a time with nine permanent room addresses per floor. Click a room to enter it. The office adds a floor when all addresses are occupied. Archiving a project releases its address while preserving its folder, team history, tasks and artifacts. Other projects keep their addresses. The floor selector changes only your view: teams on other floors keep working. Hand markers on floors and reception keep pending decisions visible across floors. The overview supports rotation (left-drag), panning (right-drag) and bounded zoom. Nine room addresses and a separate common-space wing keep the floor readable.

Use **Organize floors** to name a floor, describe its specialty in at most three words and choose the theme of its shared spaces. Use **Room settings → Floor** to move a project to a free address. Project folders, histories, models and tasks stay with the project.

Shared corridors connect signed project entrances to a furnished **Reception**, **Archive**, **Lift** and physical **Floor dashboard**. Click a destination in the world or navigation bar to travel there. At Reception and the floor dashboard, drag to orbit or scroll to zoom; the reception view follows the concierge as they move. At the Archive and Lift, drag to look; W/S or up/down arrows walk and A/D or left/right arrows turn at eye level, with walls and furnishings blocking movement. Escape or the **Office** button returns to the overview. Lift doors open and close; electronic panels show the floor number and short specialty. Use a physical floor button or the navigation bar's **Choose a floor** icon to travel. The archive and floor dashboard also have accessible controls in the navigation bar.

At Reception, click the concierge to open a fixed conversation panel in place of the workspace sidebar, using the installation's configured endpoint, model and reasoning level. Ask “Which projects need my attention, and why?”, describe a project you want to find, or follow up about a room. Each question includes the floor you are viewing, so the concierge can interpret “this floor”. The concierge chooses read-only tools to search all floors, inspect project briefs, tasks, questions, activity and archive notes, and read visible project text files such as `docs/lessons.md`. Closed rooms are available without reopening them. **Rooms consulted** links to the rooms and their histories; **Explore projects** opens the directory; navigating to a room is your action. The concierge cannot edit files, change tasks, pause or resume projects, or assign work to the team.

The concierge wanders behind the desk, pauses, spends time at the computer and faces you when hovered. Reception uses the same orbit controls as a teammate view. Press Escape to return to the floor overview. The conversation survives closing Reception, reloading the same browser tab and restarting the server. **New conversation** starts with a clean context. Reception displays model or connection failures and lets you ask again. The concierge shares the office's agent workers and inference capacity. Its profile lets you set its role, working style, model assignment and maximum turns, inheriting installation defaults when unset. Changes apply at the next model turn. The conversation shows its current step and allows you to stop after the current model call. Its tools remain fixed and read-only. If the conversation exceeds the configured context budget, start a new focused conversation. **Explore projects** also provides an instant local filter by name or recorded status without calling a model.

The archive includes closed projects, activity records, answered customer questions, current task errors and saved lessons. It opens with the latest 100 activity records; **Load earlier activity** retrieves older records without changing the selected room. Lessons come from notes you save there and from project files named `docs/lessons.md`, `LESSONS.md` or `docs/retrospective.md`. Long source documents appear as labeled excerpts. A recorded error is shown as a setback, not presented as a lesson the team has learned.

The couch is a seated viewpoint: click it, or choose **Couch**, then drag to look around without leaving the seat. **Stand up** returns to the room. Agents use articulated legs and elbows, with seated desk/couch poses and smooth transitions into movement.

The dashboard aggregates all open rooms on its floor: agents working, solved/open tasks, pending decisions, paused/active rooms, unavailable inferencers and all-time input/output tokens. It also shows tasks solved and runs completed today (the server’s local day) and over the last seven days. Period figures use recorded completion times; older tasks without one are omitted. The plasma tube glows when the floor has active rooms, and the corridor feeds illuminate for individual rooms that are not paused. Click the lever or drag it down to pause the floor; drag it up to resume only the rooms the lever paused. Rooms already paused, or explicitly paused again by you, stay paused. The red **ALL ON** button activates every open room, including those paused individually. The lever can be on while all rooms are individually paused; the tube is then dim. Pausing saves each run before its next LLM call. A request already dispatched may return; subsequent requests, retries and check-ins park until resume. Closed rooms stay closed. Membership survives a server restart. Controls remain disabled while the server acknowledges the action.

Paused rooms use dim, unlit rendering and keep a play control. An inferencer outage is separately indicated by an amber lightning symbol in the strip and backup-power details in the room. An outage does not change the room's pause setting.


Unused addresses are rendered as empty studios, with a large floor plus and **Commission a project** marking. Click the studio to open project creation with its exact room selected. The form reminds you of the floor's specialty and includes an address selector for keyboard access. The project inherits that floor's visual theme. A room claimed while the form is open is rejected before creation; your draft stays available. Archived projects release their addresses, which immediately become available studios for new work.


## Archive and reuse a room

Open **Room settings → Archive project**. The team stops, the project leaves the active office, and its studio becomes available for commissioning. Files, tasks, conversation history, lessons, artifacts and saved continuations remain in the original project folder. Archiving does not delete the project or its accepted builds. **Archived projects** in the project menu and office overview lists saved projects with **Restore**; the Archive room also retains their history.

A replacement project gets a new project ID, folder and team state even when it occupies the same room number. Restoring an archived project reuses its previous address when vacant, otherwise another available address on that floor or elsewhere. If every studio is occupied, Office adds a floor. Existing occupants are never moved or overwritten. Old closed projects also release their former reservations when the layout is next reconciled. The stored `closed_at` field and the `close`/`reopen` API actions remain compatible; `archive`/`restore` are accepted aliases.

## What isolation guarantees

An agent’s context and tools address its own project: task IDs, run IDs, colleague names, file paths, research source IDs, histories and conversations resolve within that project. Filesystem tools refuse parent paths and symlinks escaping the workspace. Room addresses are visual locations; they do not select an agent’s data. Regression tests cover overlapping task IDs, foreign run IDs, sibling file/symlink access, foreign research records and archive/reuse/restore.

This is a local, single-user application, not a security boundary for mutually hostile tenants. Room teams share the server process, inference resources and connection catalog. Agent programs use an OS file sandbox and network access is off by default. On macOS, network-enabled program runs, their build steps and opt-in agent commands deny outbound TCP to the Office API and all preview ports allocated when the process starts (including retired ports and a configured preview range). Other LAN/internet destinations remain available. If an OS sandbox cannot enforce the port restriction, these network-enabled runs are refused. Agent commands also use a minimal environment rather than inheriting host secrets. This closes the demonstrated cross-room API path; it is still not a tenant-authenticated or process-per-project service. Dynamic ports allocated after a process starts and externally proxied/public Office deployments require stronger isolation before running mutually hostile code. The owner’s Expert terminal has host privileges. Reception intentionally has read-only cross-project tools for the owner, and those tools are never given to room agents.

## Visible program network choice

**New project** and **Room settings** both show a labelled **Program network access** switch with visible **ON**/**OFF** text and a description of the selected mode. New projects default to OFF and save the explicit choice before work starts. Changing the switch in Room settings takes effect on the next program/test/build or agent-command run after saving. Each room keeps its own choice.

Web research is separate: `web_search`, `skim_websearch`, `skim_url` and `fetch_url` remain available in either mode. Turning program networking OFF does not remove internet research. The form states this directly beside the switch.
