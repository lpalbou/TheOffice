# Proposed: Show actual ownership and scheduler decisions

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Context and current code reality
Task panels hide file ownership and can contradict dispatch. 52 of 75 lab tasks had `output_paths`. `static/task-brief.js` 10 and 32–51 and `static/workstation-views.js` 57 read `owned_paths` or recalculate readiness. `static/app.js` 517, 927 and 938 use these values. `tests/task-brief.mjs` supplies the wrong field.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## Proposed direction
Read the canonical output list and expose one server-computed eligibility reason per task from `task_graph.py` and the dispatch checks. Make the dashboard, brief, workstation and file list agree. Retain legacy fallback only where needed.

## Dependencies, non-goals and ADR status
Coordinate with planned 0140 and completed 0354. Follow ADR 0001. No ownership schema rename, scheduler rewrite or new client policy.

## Promotion and validation
Feed real serialized task records to `tests/task-brief.mjs` and `tests/room-checkins-browser.mjs`. Cover an owned folder, overlap, supersession, agreed architecture, started-on-delivery, pause and QA. Compare displayed next step and paths with actual scheduler outcomes.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
