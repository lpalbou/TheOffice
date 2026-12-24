# Room review proposals

These are uncommitted follow-ups to the [December room review](../../../room-review/README.md). They connect how the team decides it is done, what customers receive, and what the Office shows them. The [overview](../../overview.md) owns lifecycle counts. Priorities express review recommendations only.

## Where to start

- **Office engine** — 0367 → 0366 → 0365. The first protects customer intent, the next invalidates stale decisions, and the third improves what can earn a pass.
- **Office UI** — Start with [0374](0374_blueprint_readability.md). Use 0372 for the actual blocking reason, 0373 for the accepted receipt and 0376 for waiting versus working. Blueprint was removed, retiring [0379](../../deprecated/0379_blueprint_cost.md).
- **Products** — [Three ready-to-use revision briefs](../../../room-review/room-briefs.md) cover the two-tab lost update, CSV paths and collision feedback. 0370 and 0377 are the corresponding reusable QA proposals. Keep accepted packages unchanged.

## Full proposal list

- P0 · [0365 Require evidence for each verified criterion](0365_criterion_evidence.md)
- P0 · [0366 Invalidate stale approvals after dashboard edits](0366_review_contract.md)
- P0 · [0367 Preserve customer stops across every restart path](0367_customer_park.md)
- P1 · [0368 Reconcile automatic recovery renewal with ADR 0001](0368_recovery_renewal.md)
- P1 · [0369 Account for older verification gaps at final review](0369_verification_gaps.md)
- P1 · [0370 Exercise persistence across sessions and interfaces](0370_persistence_round_trips.md)
- P2 · [0371 Keep generated caches out of accepted packages](0371_release_manifest.md)
- P1 · [0372 Show actual ownership and scheduler decisions](0372_task_truth.md)
- P1 · [0373 Keep task acceptance distinct from final delivery](0373_acceptance_signals.md)
- P1 · [0374 Explain blockers inside tasks](0374_blueprint_readability.md)
- P2 · [0375 Keep the selected room visible when the floor resizes](0375_floor_resize.md)
- P1 · [0376 Distinguish working, waiting and stale room activity](0376_activity_motion.md)
- P2 · [0377 Check action feedback and pacing during ordinary play](0377_game_feedback.md)
- P1 · [0378 Measure cross-room stalls during saves](0378_save_latency.md)

## Related work
[ADR 0001](../../../adr/0001_delivery_execution_and_recovery.md), [delivery process](../../../team-delivery.md), [0140 ownership](../../planned/0140_task_module_ownership.md) and [0362 team execution](../../planned/delivery-reliability/0362_evidence_driven_team_execution.md) provide the starting point. Relevant modules include `engine.py`, `delivery_process.py`, `task_graph.py`, `static/app.js` and `static/task-brief.js`. This track makes no implementation or policy decision.
