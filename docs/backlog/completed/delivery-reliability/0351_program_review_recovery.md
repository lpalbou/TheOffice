# Completed: Program QA and bounded recovery

## Metadata
- Created: 2026-11-14
- Status: Completed
- Completed: 2026-11-14

## ADR status
- Governing ADRs: [0001 Delivery execution and recovery](../../../adr/0001_delivery_execution_and_recovery.md)
- ADR impact: Adopted in ADR0001; diagnostics preserve the existing validation authority.

## Context and problem
Floor 3 read-only audit found real implementation progress obscured by stranded program reviews, repeated environment failures and inaccurate workflow feedback. User authorized fixes and up to three recovery retries.

## Current code reality
engine.py finish_review uses only browser failure evidence for repair requests; recover_verification excludes program-only deliveries; escalation caps leave no active recovery.

## Scope and expected outcomes
Recognize program/source evidence without treating startup failures as product defects. Make recovery eligible for programs and previews, with at most three automatic recovery retries per durable recovery episode, preserving explicit stops, pause, source revision and idempotency. Expose exhausted recovery honestly.

## Non-goals
No live room edits, pause/resume, restarts or credential disclosure. No changes to endpoint concurrency limits. No implementation against obsolete backlog assumptions.

## Dependencies and related tasks
Related items: 0030, 0130, 0140, 0160, 0320; delivery-reliability track 0351–0355. Read docs/architecture.md and the current source before implementation.

## Validation
Regression scenarios for program/web evidence, three-attempt ceiling across restart, cancel/pause, independent program identities and stalled visibility.

## Progress
- [x] Current code and incident evidence inspected.
- [x] Implementation and focused tests.
- [x] Adversarial review, docs, completion evidence.

## Completion report

- Completed: 2026-11-14
- Original path: `docs/backlog/planned/delivery-reliability/0351_program_review_recovery.md`
- Final path: `docs/backlog/completed/delivery-reliability/0351_program_review_recovery.md`
- Outcome: Program QA accepts demonstrated program/build or successfully read source defects; checks bind to program declaration. Three automatic recovery attempts persist across internal revisions/restart, program contracts and source changes invalidate stale discussions, and exhausted notices are visible without presenting final approval.
- Validation: tests/test_program_recovery_flow.py; tests/test_recovery_adversarial.py; tests/test_delivery_adversarial_new.py; delivery-reliability-browser.mjs. Initial full suite745passed with one diagram-gate failure. The failure exposed over-redaction of the public verdict word `pass` and a response-string compatibility change; both corrected, diagram+diagnostic focused suite20passed. Lifecycle group51passed; independent adversarial group11passed. See final validation note for later sweep.
- Adversarial findings addressed: cross-project/transient infrastructure cache, direct exit127 misclassification, stale program checks and recovery contracts, source reads that failed, scheduler hold divergence, credential redaction, stale recovery action hints.
- Documentation: docs/team-delivery.md, docs/deliverables.md, CHANGELOG.md and ADR0001; llms-full regenerated.
- Deployment: code/test completion only. Existing Office process intentionally remains running with its current code until separately authorized restart. No live room state changed.
- Residual: empirical throughput benefit is not yet measured; no claim the existing five products are complete. Forge image capability remains item0353; no silent modality downgrade.

## Final validation — 2026-11-14

The finished tree passed the complete Python suite: **751 tests and 125 subtests**, in 135.69 seconds. Two non-failing warnings remain: an existing socket fixture's shutdown thread and AbstractCore's `datetime.utcnow()` deprecation. Dashboard browser checks at two viewport sizes and the recovery-attention browser scenario passed. Independent adversarial checks passed (11 tests). The running Office server was not restarted and no live room state was changed.

## Live-state replay — 2026-11-14

Re-read all five Floor 3 rooms. Luna #3 v10 and Terra #8 v3 remain program-only held reviews without recovery records. Terra runs afc1b750, 23c7ea71 and 0b0b0c2d still show requested changes recorded as blocked. Detached in-memory replay of the real saved states through the new code creates exactly one Theo/Linus verification-recovery meeting for each affected task when simulating resume. All five paused snapshots create zero recovery meetings. No constructor, model call, persistence or live-state transition was used; saved-state SHA-256 hashes match before/after. Replay details: /tmp/office-final-reinspection-replay.json.

## Deployment — 2026-11-14

User explicitly authorized redeployment. Gracefully stopped PID 53162 and started the validated working tree on port 8780 as PID 65191. Live `/api/state` exposes the dependency graph. All 23 rooms retained their pre-restart pause states; Floor 3 rooms 301–304 were already resumed, 305 stayed paused. Endpoint limits remain AIRelays 20, oMLX 3 and Forge Strata 2. Luna #3 and Terra #8 now have verification-recovery meetings. Five runs reached the old server shutdown deadline and were saved for continuation. Receipt: `/tmp/office-redeployment-receipt.json`.

## Post-deployment observation — 2026-11-14, 01:38–01:47 UTC

Eight snapshots over 8 minutes 15 seconds, read-only; no room changes or restart during monitoring. Both Luna #3 and Terra #8 left their held review on recovery attempt 1 and restarted implementation. Terra review b60c3d434e9c4c07bf7e8fa0e8a773a9 requested and recorded changes_requested with source_evidence for five actual files; the old silent verdict conversion did not recur.

Follow-up defect, P1: after a successful handoff, tick's obsolete-meeting cleanup overwrites verification_recovery.status=dispatched with failed because the intended transition changed task version/state. Observed in both rooms: error `Recovery discussion superseded by a task transition.` Implementation nevertheless starts. Preserve a completed/dispatched handoff while retaining the stale-meeting guard for unfinished discussions; add a regression covering completion followed by tick, rather than completion alone. This is an open post-completion defect, not fixed during observation.

## Eight-minute follow-up and isolated simulations — 2026-11-14

Observed 01:56:25–02:04:41 UTC (496 seconds), without live mutations. Luna reached attempts=3/status=exhausted. Its manager's resume call was correctly refused, but revise_task then changed v13→v14 and cleared the hold/queued QA; another revision v14→v15 repeated this. Two extra QA dispatches occurred within the exhausted epoch. This is a P0 enforcement gap: the counter is bounded, but not every scheduling path respects exhaustion.

Temporary-fixture replay confirmed current revise_delivery_task permits pending QA after rejecting resume. A candidate that preserves the exhausted lifecycle while allowing the plan/version edit prevents that dispatch. Separately, dynamically replayed tick with a candidate status condition preserves dispatched after successful handoff while still marking cancelled/superseded unfinished meetings failed. Six current/candidate lifecycle cases passed; attempts and task states were unchanged by the status-only correction. These candidates are simulated only, not deployed. Evidence: /tmp/office-recovery-simulation-results.json and /tmp/office-guard-simulation-results.json.

## Follow-up resolution — 2026-11-14

The observation defects above are addressed in [0356](0356_exhausted_recovery_transitions.md), [0359](0359_explicit_review_submission.md), [0360](0360_atomic_save_collisions.md). Their reports supersede the earlier “candidate only / not fixed” status while retaining the observation history. Forge capability and measured throughput remain unresolved as explicitly recorded.
