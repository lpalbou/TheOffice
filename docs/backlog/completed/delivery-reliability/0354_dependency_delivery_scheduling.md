# Completed: Dependency graph for executable delivery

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
Tasks already persist dependencies; engine.py checks readiness and cycles, delivery_process.py exposes rows and enforces output ownership. No unified graph explains live waits and milestone prerequisites.

## Scope and expected outcomes
Use existing task graph as source of truth for ready/waiting work, blockers and integration milestones. Expose it to Theo/dashboard and schedule eligible work consistently, respecting specialist expertise, ownership, approval and pause gates.

## Non-goals
No live room edits, pause/resume, restarts or credential disclosure. No changes to endpoint concurrency limits. No implementation against obsolete backlog assumptions.

## Dependencies and related tasks
Related items: 0030, 0130, 0140, 0160, 0320; delivery-reliability track 0351–0355. Read docs/architecture.md and the current source before implementation.

## Validation
Graph readiness/cycles/missing/cancelled/held inputs, milestone ancestry, independent workers, scheduler consistency, browser/dashboard verification.

## Progress
- [x] Current code and incident evidence inspected.
- [x] Derived graph, dashboard projection, and focused temporary-project tests implemented.
- Focused validation: `PYTHONPATH=. pytest -q tests/test_task_graph.py` (4 passed); dashboard JavaScript syntax checked. Existing delivery suite: 14 passed, one blocked by installed abstractcore tool-description limit for `publish_program`. Scheduler integration and review remain in progress.
- [x] Adversarial review, docs, completion evidence.

## Completion report

- Completed: 2026-11-14
- Original path: `docs/backlog/planned/delivery-reliability/0354_dependency_delivery_scheduling.md`
- Final path: `docs/backlog/completed/delivery-reliability/0354_dependency_delivery_scheduling.md`
- Outcome: One derived task graph feeds scheduler, model dashboard and UI. Dependencies, cycles, missing inputs, shared-output waits and explicit holds govern readiness. Ready milestone prerequisites are preferred within a specialist queue; ownership and pause/approval gates remain.
- Validation: tests/test_task_graph.py (4); test_program_recovery_flow scheduler case; delivery-dashboard-browser.mjs; delivery-reliability-browser.mjs. Initial full suite745passed with one diagram-gate failure. The failure exposed over-redaction of the public verdict word `pass` and a response-string compatibility change; both corrected, diagram+diagnostic focused suite20passed. Lifecycle group51passed; independent adversarial group11passed. See final validation note for later sweep.
- Adversarial findings addressed: cross-project/transient infrastructure cache, direct exit127 misclassification, stale program checks and recovery contracts, source reads that failed, scheduler hold divergence, credential redaction, stale recovery action hints.
- Documentation: docs/team-delivery.md, docs/deliverables.md, CHANGELOG.md and ADR0001; llms-full regenerated.
- Deployment: code/test completion only. Existing Office process intentionally remains running with its current code until separately authorized restart. No live room state changed.
- Residual: empirical throughput benefit is not yet measured; no claim the existing five products are complete. Forge image capability remains item0353; no silent modality downgrade.

## Final validation — 2026-11-14

The finished tree passed the complete Python suite: **751 tests and 125 subtests**, in 135.69 seconds. Two non-failing warnings remain: an existing socket fixture's shutdown thread and AbstractCore's `datetime.utcnow()` deprecation. Dashboard browser checks at two viewport sizes and the recovery-attention browser scenario passed. Independent adversarial checks passed (11 tests). The running Office server was not restarted and no live room state was changed.

## Live-state graph reinspection — 2026-11-14

The graph builds on all five actual room snapshots without cycles. Sol has advanced: #5 is done, #6 is a ready integration task, #15 is ongoing packaging work. The original terminal-task bottleneck diagnosis is historical, not current. Rooms 302, 304 and 305 still have no explicit integration_task_id; the graph can expose dependencies but milestone prioritization requires Theo to identify the integration task. Forge #4 still depends on cancelled #2 without a replacement; its shared outputs also block it. This requires a plan correction by Theo, not silently bypassing the dependency. No live plan was edited.

## Deployment — 2026-11-14

User explicitly authorized redeployment. Gracefully stopped PID 53162 and started the validated working tree on port 8780 as PID 65191. Live `/api/state` exposes the dependency graph. All 23 rooms retained their pre-restart pause states; Floor 3 rooms 301–304 were already resumed, 305 stayed paused. Endpoint limits remain AIRelays 20, oMLX 3 and Forge Strata 2. Luna #3 and Terra #8 now have verification-recovery meetings. Five runs reached the old server shutdown deadline and were saved for continuation. Receipt: `/tmp/office-redeployment-receipt.json`.

## Post-deployment observation — 2026-11-14, 01:38–01:47 UTC

Terra resumed #8 and added 13 passing isolated dispatcher unit tests, but its completed run 3e106f8c5f45499487b7bc5095f0a28f explicitly said the production tool loop remained disconnected. It republished cargo run and entered another full review; QA then correctly sent it back for repair. Graph-based readiness does not prevent premature completion/publication. Follow-up P0: distinguish publishing a runnable checkpoint from submitting a task for acceptance, and require the owner's handoff to identify remaining production integration gaps. Preserve advisory review as an explicit separate intent.

Sol's real-provider permission/terminal journey passed independently (review 350d4c90, 147.38 seconds), but full acceptance was honestly blocked for named coverage gaps including streaming cancellation, provider-error display and genuine pending-approval reconnect. Its repair proceeded with Linus on #6, Ada on #18 and Riley reviewing Mara's #17. #17's later blocked verdict concerned missing slow-client saturation/disconnection coverage. This is observed progress, not proof of final delivery or a causal throughput gain from the graph. Rooms 302/304/305 still lacked an integration-task ID at sampling.

## Eight-minute submission simulation — 2026-11-14

Terra's next task run 0b9b4b03 ended with 16 passing isolated tests and explicitly stated that the published cargo run remained inference-only, with production loop/gateway/controls/UI disconnected. It entered another full review and returned to repair (v6). This is the second observed knowingly incomplete handoff, after 3e106f8c.

An isolated proposed handoff router, with explicitly declared intent and remaining acceptance gaps, keeps both observed cases in implementation. Controls still permit requested advisory review and acceptance review for declared-complete work. The gaps were manually mapped from actual reports into hypothetical structured declarations: this validates routing, not whether agents will reliably declare readiness or whether completion time improves. Existing code already allows report_progress(status=blocked) to defer handoff; these runs did not use that route for their remaining integration work. Evidence: /tmp/office-guard-simulation-results.json.

Sol continued implementation and component QA, with three passing and two failing program results in the second window; no complete product acceptance was observed. M5Max had no program results and one write call during the window. Forge stayed paused.

## Follow-up resolution — 2026-11-14

The observation defects above are addressed in [0359](0359_explicit_review_submission.md). Their reports supersede the earlier “candidate only / not fixed” status while retaining the observation history. Forge capability and measured throughput remain unresolved as explicitly recorded.
