# Proposed: Explain blockers inside tasks

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Decision and current code reality

The customer question is “Why is this waiting, who is acting, and do I need to do anything?” A dependency graph alone cannot answer it. The original proposal focused on camera fit. The user identified the more basic problem of understanding what the view represents. Retain the screenshot as a secondary rendering defect in the [review](../../../room-review/README.md).

Blueprint and its background renderer were removed on 2026-12-12. Task details still link directly to prerequisites. `delivery_process.py` 48–74 and 157–160 already supply task names, owners, declared outputs and the graph. `task_graph.py` supplies wait reasons. A dependency by itself is insufficient to infer blocking.

## First implementation slice

1. Use the existing **Depends on** links in the task brief. The earlier suggestion to relocate the graph was superseded by removal.
2. In `static/delivery-dashboard.js` and `static/task-brief.js` show the same short reason and named owner. Use **Why is this waiting?** only when a live reason exists. Open the relevant prerequisite directly. Separate satisfied inputs under **Completed prerequisites**. If several prerequisites block work, expose them all. Show ordinary status when no blocking input exists.
3. For the first shared-output case, use the actual blocking ID and overlapping path. Suggested copy — “Linus is updating js/game.js in #27. Release #23 needs that file.” Link **View #27**. Avoid parsing human text for IDs. If needed, add structured blocking IDs and reason types beside the existing wait strings at their source. Keep customer decision authority in `Office.customer_status`.
4. Clear the reason when the gate opens. Render queued, processing, review or accepted from current state. Clear obsolete milestone text on acceptance and link the exact saved build through 0373. No progress percentages or predictions.

## Test first

Use Lumen’s shape in a disposable fixture. #22 is done. #27 depends on #22 and owns `js/game.js`. Final #23 needs #22 and #27 and shares that output. With #27 ongoing, the isolated graph replay reported “Waiting for prerequisite #27 to finish shared output”. With #27 done and other gates clear, #23 was ready with no wait reasons.

- In `tests/task-links-browser.mjs` reach #27 from #23 by keyboard and pointer from task details. Assert #22 is never presented as blocking, then close #27 and verify the reason disappears without reload. A newly eligible task is not yet a running task.
- Add a nonblocking prerequisite under QA, a missing dependency, two simultaneous blockers, a cycle, a customer stop and an accepted build with stale plan text. Never tell the customer to act on an internal technical task.
- Verify 390 px and desktop layouts, focus return and prerequisite navigation. Run the comprehension exercise in the [decision brief](../../../room-review/README.md). A successful click test alone does not establish comprehension.

## Dependencies, exclusions and ADR status

Coordinate with 0372 for the server reason and 0373 for the accepted state. No change to scheduling policy under [ADR 0001](../../../adr/0001_delivery_execution_and_recovery.md). Avoid camera work, scene redesign, graph optimization or a new dashboard in this slice. 0379 is deprecated. Suggested owners are the task UI and scheduler maintainers. Promotion depends on choosing this navigation change.
