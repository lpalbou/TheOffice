# Completed: The office and its rooms — themes, naming, closing, and low power

## Metadata
- Created: 2026-11-10
- Status: Completed
- Completed: 2026-11-10 (main)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept: the customer decides (close/reopen, pick an endpoint) and is never asked to debug; every automatic hold is explained in the room; no silent fallback.

## Context
Three requests from the product owner on the same day: "create real differentiating themes for each office"; the dock listed the current room as "Office" and the overview as "Rooms" ("office seems more like the whole building"); and there was no way to close a room. Meanwhile TheForge came back from an outage with its model loaded at an 8,192-token window: the server answered, every request exceeded it, Theo's diagnoses failed and were never retried, and the rooms parked with a lit server.

## Current code reality (at completion)
- **Naming**: the building is the *office*, a project's team space is a *room*. Dock: **Office** (overview of all rooms) first, then **Room** (the current one). "Back to the room" on workstations and the tablet. Room settings, Room conversation, Other rooms and Office connected keep their meaning.
- **Themes** (`static/room-themes.js` data, `static/room-decor.js` builder): atelier, midnight, daylight, forge, greenhouse, loft. A theme is a palette, finishes, procedural floor/wall patterns, lighting (hemisphere, sun, fill, exposure, up to three lamps), a window style, a decor list and the backup unit's lamp colour. Functional furniture, walls, boards and the camera framings never move (tested against atelier after each switch); decor stays out of walking routes and sightlines. The overview draws each room in its own light; the sun follows the room in view. `engine.ROOM_THEMES` validates `configure`; a new project takes the least-used theme among open rooms. Draw calls fell from ~676 to ~500–540 per frame (floor seams became a texture; props merged by material).
- **Close / reopen** (`engine.close_project` / `reopen_project`, `POST /api/project {id, action}`): closing stops live runs, refuses new ones, hides the room from the overview and lists it under "Closed rooms (N)" (collapsed) with **Reopen**; `tick`, audits and the power watcher skip closed rooms; status `closed`. Room settings has **Close this room** with an in-page confirmation; a closed room shows "This room is closed" with Reopen.
- **One place for outage actions**: the backup unit's readout carries the two buttons; the top-left card is one line that frames the unit.
- **Low power** (`power.py` `report_low`, kind `brownout`): the server answers but its loaded context window is below what a request needs — detected from LM Studio's `exceed_context_size_error` and from the office's own capacity check when the window the *server reported* is under `WINDOW_MIN` (32,768). Runs wait like in an outage; the probe clears it when the loaded window covers the need (LM Studio's native listing) or on a manual probe for servers that cannot report it; the run then re-discovers capacities and recomputes its budget before retrying. The room dims to ~35 % with screens flickering, the readout says LOW POWER with the reason and the need (input plus the output reserve). A manager diagnosis that failed on the provider is retried after `DIAGNOSIS_RETRY_AFTER` (120 s), bounded; power-class recovery records do not count.

## Scope / Non-goals
Themes, naming, closing, low power. Not: deleting a room's folder (manual); per-agent endpoints on different servers reported separately (the first down endpoint is shown).

## Validation
- `tests/room-themes-browser.mjs`, `tests/office-rooms-browser.mjs`, `tests/power-brownout-browser.mjs`, updated `power-outage-browser.mjs`, `room-theme-browser.mjs`; each feature removed once went red (ten mutations).
- `tests/test_power.py` (15): outage/brownout classification, probes, holds, watcher, forgiveness, diagnosis retry, tiny-window hold with budget refresh; `tests/test_room_close.py` (2); theme defaulting in `test_project_config.py`.
- Full Python suite: 413 passed.
