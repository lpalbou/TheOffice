# Completed: A light office state: the page polls what it shows, the rest comes when a view needs it, and a room click answers at once

## Metadata
- Created: 2026-11-11
- Status: Completed
- Completed: 2026-11-11 (dev/light-state)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept:
  - Nothing is hidden: every run, history entry and event stays in the room and reaches the view that shows it; the Events feed and the Room conversation load earlier events on request.
  - No silent fallbacks: a run or a history that cannot be loaded says so in its view; a refused room switch puts the label back and the toast says why.
  - The office's records are unchanged on disk (`_save` writes what it wrote before).

## Context
Measured on the live office, Blue room: `GET /api/state` returned **42 MB** of JSON and took **1.5 s** on the server, polled every 800 ms. `agents[].history` was 17.7 MB (1,458 entries for Theo alone: every tool call and result of every run), `runs[].trace` 14.9 MB (207 runs, 4 live), `events` 9.2 MB (4,142). `Office.snapshot()` deep-copied all of it under the office lock on every poll, so the engine's tick and the runs' tool calls waited behind the page; the browser then parsed 42 MB and `renderFeeds`/`renderChat` built `JSON.stringify` keys over every event and history on every poll. The product owner: "when clicking on a room, it's never clear if it's going there or not; sometimes a gigantic lag". A room click did `POST /api/project` and then a full poll, with no feedback meanwhile.

Measured again on a copy of the live `projects/` tree (eight open rooms, the Blue room viewed; `main` at `b2e7ba5`):
- `Office.snapshot()` took 866 ms in process. 728 ms of it was **`projects()`**, the room list: it parsed every room's `.office.json` (about 240 MB for the eight rooms) on every poll to summarise them. `json.dumps` took 121 ms more.
- `public_config()` parsed AbstractCore's model registry file once per endpoint on every poll (15 ms).

## Current code reality (at completion)

### 1. The light state (`light_state.py`, `Office.snapshot`)
- **Runs** without `trace` and without the records only the selected run's views show (`RUN_DETAIL`: `browser_checks`, `program_checks`, `source_files`, `read_paths`, `requested_media`, `delivered_dms`, `result`). Each light run has `trace_length` and `last_step` (`{kind, time, name?, text}`, the text cut to 120 characters), its configuration's `model`, `reasoning`, `turn_limit`, `context_tokens`, `input_context_tokens` (`RUN_CONFIGURATION`) and its context figures (`CONTEXT_FIGURES`). It keeps `result` only when it is the latest completed task run of its task (`result_runs`): the task brief's progress.
- **Teammates** without `history`: `history_length`; `history_tail` (the last 2 entries without `result` and `arguments`, the voice reads new messages from it); `queued_entries` (the ids of the user messages still queued, the conversation's tag); `last_said` (`{text, time}` of the last room message, event kind `agent`, over every event: the name card); `checkins_given` (the newest 8 check-ins they gave, across every run's trace, `{time, text, decision, run_id, to, task_id}`) and `checkins_given_total`. The check-ins are read once per trace length (`_view_cache['checkins']`).
- **Events**: the newest 300 (`STATE_EVENTS`) and `events_total`. A tool event's text is cut to 200 characters (`TOOL_EVENT_TEXT`, `text_length` keeps the length): the Events feed shows its head ("Calling x", "x finished").
- **Tasks** without the records no view reads (`TASK_UNREAD`: recovery and review logs, answers, handoffs, resumed messages, migration and restart markers). `tests/test_light_state.py` fails when `static/` starts reading one.
- **No deep copy of the room**: light records are new dicts (shallow copies without the heavy keys), so changing one changes nothing live; only the small views are copied (`TOOL_META`, the architecture and the designs). The server serializes the state while it holds the office lock (below), so nothing changes under the serializer.
- **The room list** (`Office.projects`, `_room_records`): a room the office holds in memory (the viewed room, or any room of `OfficeRooms`, which shares `loaded_rooms` with every room) is summarised from its live records; any other saved room is parsed once per change of its file's time and size (`saved_rooms`, kept without traces). `project_summary` hashes the working files only when a result waits for the customer.
- **The model registry** is read once (`engine.capability_registry`).

### 2. On-demand routes and the wire (`server.py`)
- `GET /api/run?id=<run>[&after=<n>]`: the whole run with its trace and `trace_length`; with `after`, only the trace entries from that index on (`trace_after`). A trace only grows; an `after` beyond it returns the whole trace.
- `GET /api/history?agent=<name>&after=<n>`: `{agent, total, after, entries}`, the teammate's history from index `after`.
- `GET /api/events?before=<index>&limit=<n>&kinds=<k,…>`: up to `limit` (300 at most) events older than `before`, oldest first, each with its `index`, optionally only of `kinds`: `{total, start, start_time, events, more}`.
- All three are scoped like `/api/state`: `project_id` names the room (another room's run is 404; in a single-room server another project is 409). JSON, `no-store`.
- `Handler._send_state`: the records are built and serialized under the office lock, then compressed and sent without it (`UNLOCKED_GETS`: a slow client never holds the lock). `/api/state` carries an `ETag` (sha1 of the body) and answers **304** with no body to a matching `If-None-Match` (also in the weak form `W/"…"` a compressing reverse proxy gives it). Every one of these answers is gzipped (level 1) when the client accepts gzip (`Vary: Accept-Encoding`).

### 3. The page reads through `static/office-data.js`
- `runFull(id)`: the light run's fields over the fetched record (`loaded`, `error`); fetched when the light run's `trace_length` or `status` changes, and at every new state while the run is queued or running, asking only for the entries after the copy it has (an answer that does not continue the copy brings the whole run; the copy stays shown meanwhile). Used by the workstation: Session (`renderSessionPane`, `renderTrace`, the Now block of `workstation-activity.js`), Inputs, Desk (`qaDesk`, `designDesk`, `architectDesk`, `managerDesk`, the IDE's `runFileActivity`) and Ships. Until the record is here, the views say "Loading this run…".
- `history(name)`: fetched from the first missing entry whenever `history_length` grew; a copy as long as the state's that does not end with `history_tail` is fetched again whole (and shown until then). The "queued" tag follows `queued_entries`. Used by the chat (`renderChat` → `renderChatHistory`), which shows "Loading the conversation…" until it is here.
- `events(key, kinds)` and `olderEvents(key, kinds)`: a feed's events are the state's newest ones preceded by the pages **Load earlier** fetched; once a page is here, events sliding out of the state's window stay, so the feed has no hole. A page that cannot load turns the button into "Earlier events could not load · Try again".
- `checkinsGiven` (`workstation-views.js`) reads `checkins_given`. A chat tool call recorded without its run reads as finished (it can only come from a run long over); it was matched against every run's trace.
- `renderFeeds`: both feeds take the state's newest events and the earlier pages; the Room conversation shows the direct messages from its oldest event on; the repaint key is counts, last ids and statuses (no `JSON.stringify` of events). `event-feed.js` keeps nodes in the events' order (older ones above) and keeps the event the reader was looking at in place when older ones arrive. The Events count is `events_total`.
- `pollOnce` sends the ETag of its state (`If-None-Match`); on 304 it downloads and parses nothing and runs its repaint pass with the state it has (the views are key-guarded, and local changes such as a pause button's wheel settle). The name card's last words are the newest room message among the state's events, else the teammate's `last_said`. `poll` polls every 800 ms while the tab is visible, every 5 s while it is hidden, and at once when it shows again.

### 4. A room click answers at once
- `navigateRoom` calls `enteringRoom(id)` first: the room's label says **Entering…** with the pause button's spinning wheel (`rooms-scene.js` `entering(id)`, `SPIN_ICON`), the camera starts toward the room's place in the office, and the help line says "Entering <title>…". The navigation keeps its serialisation; when the room's state arrives the room is there. When the switch fails the label is put back, the office view returns and the toast says why (`handle`).

| Constant | Value | Meaning |
|---|---|---|
| `STATE_EVENTS` | 300 | the newest events in the polled state |
| `EVENTS_PAGE` | 300 | the most events one `/api/events` page returns |
| `TOOL_EVENT_TEXT` | 200 | a tool event's text in the state and the pages |
| `HISTORY_TAIL` | 2 | history entries per teammate in the state |
| `CHECKINS_SHOWN` | 8 | check-ins a desk lists |

## Scope / Non-goals
- **In scope**: the brief's six points: the light snapshot, the three routes with ETag/304 and gzip, `office-data.js` and the rewired views, the room click, the poll cadence, and `_save` measured.
- **Not done**:
  - `_save` is unchanged: it writes the whole room (43.5 MB for Blue) on most changes, under the office lock. Measured below; a separate item.
  - The tasks' evidence (140 KB for Blue, mostly browser and program reports the task dialog shows raw) and the direct messages (145 KB) stay in the state: the task dialog, the QA desk and the DM panel read them on every poll. Fetching them on demand would bring Blue's state from about 0.9 MB to about 0.6 MB.
- No new flag: the routes and the cadence need no configuration.

## Validation
- **Measured on a copy of the live `projects/` tree** (eight open rooms, Blue viewed; `scratchpad/ls/measure.py`, `copy-measure.mjs` with a server that never ticks and has no model; the live office and `projects/` untouched), `main` at `b2e7ba5` → this branch:

| | before | after |
|---|---|---|
| `/api/state` body (Blue) | 42.5 MB | 0.93 MB (263 KB gzipped on the wire; 304 with no body when unchanged) |
| `Office.snapshot()` in process | 866 ms (of which `projects()` 728 ms) | 8 ms (`projects()` 2 ms) |
| `json.dumps` of the state | 121 ms | 5 ms |
| office lock held per poll | 866 ms (the snapshot and its deep copy) | 12 ms (snapshot and serialization) |
| server time per poll, gzip and ETag included | about 1 s | 21 ms |
| `GET /api/state` over loopback | 1.2–1.3 s | 13–15 ms |
| first room shown after loading the page | 2.8 s | 0.96 s |
| click on Blue in the Office view → Blue there | 2.1–2.8 s | 114–148 ms |
| click on a small room → there | 1.0–1.6 s | 28–41 ms |

  What Blue's light state still carries: tasks 298 KB (their evidence 140 KB), runs 249 KB (207 light runs), direct messages 145 KB, events 97 KB (the newest 300), the room list 61 KB, teammates 37 KB.
- **On the `--heavy` fixture** (`tests/serve_fixture.py --heavy`, same click script on both trees):

| | before | after |
|---|---|---|
| `/api/state` | 19.7 MB, 286–354 ms | 0.21 MB, 8–27 ms |
| click → the heavy room there | 627–727 ms | 66–82 ms |
| click → the light room there | 133–184 ms | 36–53 ms |
| click → **Entering…** on the label | (nothing) | 0–1 ms |
| first room shown | 1.35 s | 0.54 s |

- **`_save` is unchanged**: on the Blue copy it takes 180–250 ms for the 43.5 MB file (medians of 3 and 5 runs; serializing the whole room and writing it, under the office lock). `task_transaction`'s copy of the room's events, the other whole-room copy on the engine's path, is 9 ms for Blue's 4,154 events.
- **`tests/test_light_state.py`** (13):
  - on a synthetic heavy room (150 runs of 200 entries, 1,000 history entries per teammate, 4,000 events; 30 MB+ of records): the state under 300 KB, no trace, no history, `trace_length` and `last_step`, the configuration summary, `history_length` and a tail without payloads, the newest 300 events and `events_total`;
  - no deep copy of the room (only small views copied), and a light record changed changes nothing live;
  - a tool event's head and length, another event's whole text, the room's event untouched; `result` only on the latest completed task run of a task;
  - `queued_entries`, `last_said` over every event, `checkins_given` newest first, bounded to 8, with its total and run;
  - no `TASK_UNREAD` field read in `static/` (the check itself finds fields the page reads), and dropped from the state;
  - the room list: a saved room parsed once until its file changes, the viewed room summarised from memory;
  - through the real HTTP server with two rooms: a run whole and from an index (`trace_after`, an index beyond the trace), another room's run 404, an unknown room 404; a history from an index, per room, an unknown teammate 404, a bad index 400; older events from an index with their indexes, a kinds filter, the first page (`start` 0, `more` false, `start_time`); the state 304 to its ETag (and to its weak form) and 200 to another, gzipped when accepted (`Vary`), not when `q=0`, and `/api/run` and `/api/history` gzipped; another room's state scoped as before.
- **`tests/light-state-browser.mjs`** on `serve_fixture.py --heavy`: `/api/state` under 300 KB and gzipped, no traces or histories, 300 events; nothing heavy fetched before a view shows it; Linus's conversation fetched from its first entry and showing its oldest and newest entries (500+ entries); a sent message arriving with the entries after the 1,000 already there; the queued tag following `queued_entries` both ways; the workstation's Session of `heavy-run-147` with its 200 entries and 66 tool calls; Theo's desk listing "latest 8 of 30" check-ins from the state; Events with 300 items, **Load earlier** giving 600 with the older ones above in order and the newest last, a failed page saying so on the button and the retry giving 900; the event count being `events_total`; a click on a room: **Entering…** after 0–1 ms, the room there after 41–53 ms (light room) and 78–82 ms (heavy room), both under the 2 s bound; the label's spinner and the help line while the switch is held; a refused switch putting the label and the office view back with the toast; every poll sending the ETag of a state it received; a 304 keeping the room; a hidden tab polling every 5 s and polling at once when shown, then every 800 ms.
- **`tests/event-feed-browser.mjs`**: now on the fixture, plus Load earlier (shown while older events remain, older events above in order, the reader's event kept in place).
- **Mutations** (each an exact replacement in the source, run against its guarding test in a separate worktree):
  - 20 in the engine and the server, all red against `test_light_state.py`: traces kept, histories kept, every event, tool texts whole, every result, check-ins unbounded, no queued entries, no last said, task records kept, the room list parsing loaded rooms, saved rooms parsed every poll, no 304, a weak tag not matched, no gzip, `q=0` ignored, `after` ignored for runs and for histories, a run found in another room, kinds ignored, the room deep-copied.
  - 20 in the page, all red (the unmutated control green): the history never fetched, the Session reading the light run, Load earlier doing nothing, no **Entering…** label, no help line, the label kept after a failure, no `If-None-Match`, a 304 not handled, a hidden tab polling every 800 ms, showing the tab not polling, the event count of the window, the queued tag not followed, the history fetched whole every time, a failed page silent, check-ins read from the traces (`light-state-browser.mjs`); older events appended below, the reader's event moved (`event-feed-browser.mjs`); a history copy not checked against the state's tail (`chat-dock-browser.mjs`); a live run not fetched again (`workstation-activity-browser.mjs`); the name card from `last_said` only (`room-ui-browser.mjs`).
- **Full Python suite**: 573 passed (560 on `main` and the 13 of `test_light_state.py`).
- **Browser suites** (every `tests/*.mjs`, on this branch's final code and on `main` at `b2e7ba5`): the same 11 fail on both, all known (blueprint, browser, conversation-scene, delivery, feedback-version-tools, project-config, project-status, projects, room-opacity, table, workstation); the 47 others pass on both, and `light-state-browser.mjs` passes. Spot-checked in WebKit on the `--heavy` fixture: the conversation loads, the label says **Entering…**, no page error.

## Completion report
- **Outcome**: the brief's six points, with these choices:
  - **The room list was most of the cost, and is fixed too.** `projects()` parsed every room's `.office.json` on every poll (728 of the 866 ms on the Blue copy; 245 MB of JSON for eight rooms). The brief did not name it; without it the server could not get under 50 ms. Loaded rooms are summarised from memory, other saved rooms parsed once per change of their file. The model registry, parsed once per endpoint on every poll (15 ms), is read once.
  - **Blue's state is 0.93 MB, not under 300 KB.** What remains is what the views read on every poll: the tasks (298 KB, of which the evidence 140 KB: browser and program reports the task dialog shows raw and the QA desk parses), 207 light runs (about 240 KB), the direct messages (145 KB), the newest 300 events (about 90 KB) and the room list (61 KB). On the wire it is 263 KB gzipped, and nothing when unchanged (304). On the `--heavy` fixture it is 212 KB. Fetching the evidence and the direct messages on demand is the next step (about 0.6 MB left).
  - **Tasks lose only what no view reads** (`TASK_UNREAD`), guarded by a test that reads `static/`. Runs keep `result` only where the task brief reads it (the latest completed task run of each task).
  - **A tool event's text is cut to 200 characters** in the state and the pages: the Events feed shows only its head ("Calling x", "x finished"). A long `ERROR:` text in the Events feed shows its first 200 characters; the conversation and the session keep the whole text.
  - **The Room conversation has Load earlier too**: it is built from the same events, so it would otherwise have shown only the messages among the newest 300 events. It shows the direct messages from its oldest event on (all of them stay in the Direct messages panel).
  - **"Re-fetched at the poll cadence while live"** is: at every new state (not on a 304, when nothing changed), asking only for the trace entries after the copy (`after=`). A trace and a history only grow, so the page never downloads a whole trace or history twice; a copy that does not continue (a test that rewrites a history) is fetched whole, shown until the new one is here.
  - **On a 304 the page skips the download and the parse, not the repaint pass**: it brings the page up to date with the state it has, so local changes settle as on any poll. Skipping the pass left the pause button's wheel spinning in a paused room, whose state no longer changes (`office-navigation-browser.mjs`).
  - **The name card's last words** come from the state's newest events, as before, else from `last_said` (computed over every event) for a teammate who has not spoken among the newest 300.
  - **A chat tool call recorded without its run reads as finished.** It was matched against every run's trace to find a live one; only conversations saved before the office recorded runs have such calls, and their runs are long over.
  - **Python callers get shallow records**: `snapshot()` is no longer a deep copy. Top-level records are new dicts (`tests/test_parallel_rooms_adversarial.py`'s "do not mutate live state" holds); nested values are the live ones, which the server serializes under the lock.
- **Tests changed** (no assertion weakened):
  - `tests/event-feed-browser.mjs` opened the live office on port 8780 and tested that office's own `event-feed.js`; it now runs on the fixture, tests this tree's module and covers Load earlier. (The baseline run of the browser suite on `main` loaded the live office's page once through it, read only, before this was seen.)
  - The 17 suites that rewrite `/api/state` fetch it with `fetchState(route)` (`tests/light-routes.mjs`: without the page's `If-None-Match`, so they always get a body to edit); the 8 that add runs with traces or histories pass the state through `serveLight(page)`, which serves them on `/api/run` and `/api/history` as the office does.
  - `tests/workstation-files-browser.mjs` marked each poll in a finished run's request text, which the office never rewrites; the mark is now in the task's context, which the Inputs view also shows.
  - `tests/light-state-browser.mjs` closes its page before the browser: closing Chrome with a page that has shown the office (the overview and two rooms, in software rendering) took 25 to 80 s; the page alone closes at once.
- **Found, not changed**:
  - `_save` writes the whole room on most changes, under the office lock: 180–250 ms for Blue's 43.5 MB, most of it serializing traces and histories the room no longer sends anywhere else. Splitting the saved room (traces and histories in their own append-only files) is the separate topic the brief named.
  - `Office.task_transaction` copies every event of the room to roll back (9 ms for Blue): not worth an item now.
  - The live office's 1.5 s (1.2–1.3 s on the idle copy) included waiting for the lock; the state now holds the lock for about 13 ms and never while it is compressed or sent.
- **Residual**: the tasks' evidence and the direct messages on demand (Blue's state from 0.93 MB to about 0.6 MB); `_save` (a separate item).
