# Proposed: Exercise persistence across sessions and interfaces

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Context and current code reality
A successful save or export can fail on the next visit. Sprint `src/app.js` 5–9, 65–72, 97–100 and `src/persistence.js` 71–104 allow silent stale-tab replacement and compact JSON too large to re-export. Accepted Pocket `pocket_ledger/csvio.py` 15 and 33–40 expands home on export alone. Both fail user-visible round trips.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## First change and regression case
Start with [Sprint Board’s two-tab test](../../../room-review/room-briefs.md). Use two pages in one browser context, open both before the first write, save distinctive cards and compare reloaded content. A pair of “saved” messages alone does not count. Keep the near-limit JSON case and Pocket’s literal-home path as separate test cases so a failed check names one action.

## Proposed direction
Add reusable acceptance scenarios for products promising persistence. Try a stale second writer, close/reopen, accepted input near size limits, a failed save with a recoverable export, and the same path typed into both interfaces. Require visible conflict or safe recovery and comparison of actual reloaded values.

## Dependencies, non-goals and ADR status
Extend the 0362 journey approach via `browser_actions.py`, `browser-check.mjs`, `programs.py` or independent fixtures as needed. No automatic edits to finished products, mandatory cloud sync or new global storage service. No ADR change for a test recipe.

## Promotion and validation
Use isolated browser contexts with two pages sharing one file URL and disposable CLI homes. Reproduce the report cases on frozen samples, then prove corrected controls preserve both edits or flag conflict, support export after import, and reopen the same CSV. Include valid ordinary journeys and failed writes.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
