# Proposed: Keep task acceptance distinct from final delivery

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Context and current code reality
A task receipt can display a final celebration message. `engine.py` project status and `static/project-status.js` 28 distinguish task and final. `static/off-time.js` 42–46 overwrites either accepted title. `static/delivery-dashboard.js` 14 always requests final review when there is no active task. `static/celebration.js` separately guards confetti.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## First change and regression case
Use an accepted Lumen fixture with the old next milestone still saying “await customer acceptance”. This combination exists in the December room records. In `static/delivery-dashboard.js` include current delivery identity and scope in the render key. Show the accepted build and actions before historical next-step prose when the current final is accepted with no remaining work. In `offTimeStatus`, keep the task-only heading intact. Verify the dashboard, status card and receipt agree before and after a new revision. Never let a historical package hide an active task.

## Proposed direction
Derive room heading, dashboard, tablet and celebration eligibility from scoped accepted state. Explain what was accepted and the next step. Keep a task receipt available without implying final delivery.

## Dependencies, non-goals and ADR status
Follow ADR 0001 and 0070. Keep actual acceptance authority in the engine. Preserve one-shot celebration behavior and avoid replaying effects for older builds.

## Promotion and validation
Test task-only acceptance with no pending work, final acceptance, new work, pause, closed room, reload and stale files. Assert consistent heading, action and dashboard. Count zero task parties and at most one final party per recorded acceptance, with reduced-motion equivalent.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
