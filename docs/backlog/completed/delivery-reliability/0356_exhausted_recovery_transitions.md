# Completed: Preserve exhausted recovery across task transitions

## Metadata
- Created: 2026-11-14
- Status: Completed
- Completed: 2026-11-14

## ADR status
- Governing ADR: [0001 Delivery execution and recovery](../../../adr/0001_delivery_execution_and_recovery.md)
- ADR impact: Extend enforcement and clarify evidence/handoff rules before closure.

## Context and current code reality
Luna exhausted three retries but revise_task cleared its hold and opened QA. Successful recovery handoffs were mislabeled failed by obsolete-meeting cleanup.

## Scope and expected outcomes
Centralize the exhausted predicate across task edits, scheduler and dispatch. Preserve the hold on plan edits; explicit customer restart alone opens another recovery epoch. Preserve successful recovery handoff status.

## Non-goals
No live project-file edits, automatic room pause/resume, endpoint changes or product completion claims. Forge image capability remains 0353.

## Dependencies
Follow-up to 0351–0355 and both Floor 3 monitoring windows. Consider Sol’s useful independent integration checks and preserve them.

## Validation
Exercise edits, scheduler, direct dispatch, restart, cancellation and completed meeting cleanup.

## Completion report

- Completed: 2026-11-14
- Original path: `docs/backlog/planned/delivery-reliability/0356_exhausted_recovery_transitions.md`
- Final path: `docs/backlog/completed/delivery-reliability/0356_exhausted_recovery_transitions.md`
- Outcome: One exhaustion predicate now protects task edits, graph/dependency readiness, direct dispatch, inference guards, messages, architect retests and rescue. Explicit customer restart opens one epoch; plan edits and cancellation remain possible. Startup restores legacy missing holds; successful handoffs are not marked failed.
- Governing policy: ADR0001; user-facing process in docs/team-delivery.md, CHANGELOG.md and regenerated llms-full.txt.

Validation used the actual Office virtual environment and AbstractCore 2.35.0. The full run passed 785 tests and 125 subtests; three remaining shutdown/usage fixtures still assumed implicit submission. After updating those mock completions while preserving their assertions, that group passed 25 tests and 5 subtests. The final restart/observation/adversarial group passed 28 tests, including the additional startup regression. Other updated protocol fixture groups passed (architecture 12, check-ins 18, diagram 15, orchestration/parallel 40, queue/pause/power 67 with 15 subtests). Actual-runtime dashboard and recovery-attention browser checks passed. Independent adversarial review found no remaining concrete blocker in the inspected new paths. Two known full-run warnings: socket fixture shutdown and AbstractCore utcnow deprecation.

Real AIRelays/gpt-6-luna test with AbstractCore 2.35.0: seeded CLI product contract, Linus completed in six turns with one passing program check and explicit ready; Riley independently completed in three turns with two passing program checks and a pass verdict. This proves that small implementation-to-QA path, not general project completion or throughput. Report: test-results/live-program-handoff.json.

Validation environment finding: adding global site-packages through PYTHONPATH accidentally selected AbstractCore 2.31.1. Those runs are not production-runtime proof. Corrected runner appends the shared pytest location after the venv packages and asserts the imported AbstractCore path/version. The earlier 180-second browser test reached a passing owner check but no final QA; the 300-second browser test reached independent QA but timed out before a final verdict and encountered provider timeouts. Both remain incomplete evidence, never delivery passes.

## Residual risks and follow-up

Model declarations are not proof of product quality; independent QA and the final-delivery guard remain necessary. No measured end-to-end speedup is claimed. Directory ACL-only changes with unchanged mode bits are not fingerprinted by the permission cache; process restart clears it. Forge image capability remains 0353 and its room remains paused. The read-only audit covered all 23 rooms (four active, nineteen paused), with deeper traces from all five Floor 3 rooms; none were manually rewritten.

## Deployment verification — 2026-11-14

Deployed on port 8780 as PID 34061 after a graceful drain of PID 65191; seven unfinished runs were saved for restart. The live API exposes the new checkpoint and remaining-gaps fields. All 23 rooms retain their exact pause timestamps (19 paused, four active) and closed/archived semantics. Endpoint capacities and credential-store SHA-256 are unchanged; deployed source hashes match the pre-restart receipt. Luna #3 is blocked with its three-attempt exhausted hold restored and no queued/running task run; Forge remains paused. No room pause/resume controls or project files were manually changed. Receipt: `/tmp/office-followup-deployment-receipt.json`. This establishes activation and state preservation, not long-term delivery improvement.


### Post-deployment observation — 2026-11-14 02:51–02:59 UTC

Nine snapshots over 489 seconds covered all 23 rooms. All 19 paused rooms remained quiet and pause timestamps unchanged. No additional task reached Done. Terra’s explicit ready handoff reached independent QA; controlled PTY verification passed, but its published entry could not select the required real-provider probe, so QA correctly blocked and the three-attempt exhausted hold remained. Luna’s exhausted #3 stayed held; existing repair #8 consumed 23 coordination turns and no implementation writes during the window while ownership was transferred, then Linus restarted just after cutoff (02:59:45). Sol made four write attempts and recorded one passing component run and one product failure, continuing implementation. M5 recorded six turns, six capacity waits, four explicit remaining gaps and two tool errors (unpublished program / out-of-scope write). No repeated launch-denial sequence exercised the new cache. Follow-ups: selectable verification contract, atomic ownership transfer with repair-lineage limits, and logical handoffs independent of avatar travel. No further source/configuration/deployment changes made. Full report: /tmp/office-postfix-eight-minute-report.md; metrics: /tmp/office-postfix-eight-minute-summary.json.


## Policy correction — 0361

The customer clarified that technical repairs must never require customer supervision. The previous customer-only exhaustion restart policy is superseded by 0361 and updated ADR0001: bounded retries remain, while Theo revises the repair plan and resumes through existing team tools. Exhaustion no longer raises customer attention.
