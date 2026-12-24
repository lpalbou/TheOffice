# Completed: Prevent atomic-save temporary file collisions

## Metadata
- Created: 2026-11-14
- Status: Completed
- Completed: 2026-11-14

## ADR status
- Governing ADR: [0001 Delivery execution and recovery](../../../adr/0001_delivery_execution_and_recovery.md)
- ADR impact: Clarify atomic snapshot publication; no new multi-writer authority.

## Context and current code reality
The comprehensive regression run reproduced JSONDecodeError (extra data) while reopening a room with a concurrent writer. engine.atomic_json shares a fixed .tmp filename across Office instances, so one writer can rename an inode another still writes.

## Scope and expected outcomes
Use a unique temporary file per save and cleanup on failure. Readers see complete JSON snapshots. Preserve existing per-Office locks and transaction rules.

## Non-goals
No support for running multiple Office servers over the same workspace; concurrent logical edits still require a single authoritative owner. No live project data edits.

## Dependencies
Found while validating 0356–0359; protects saved pause and handoff state.

## Validation
Deterministically overlap two writes at rename, verify both complete without temporary-file collision and the final snapshot is complete. Invalid serialization preserves the previous snapshot. Rerun queued-chat restart regression.

## Completion report

- Completed: 2026-11-14
- Original path: `docs/backlog/planned/delivery-reliability/0360_atomic_save_collisions.md`
- Final path: `docs/backlog/completed/delivery-reliability/0360_atomic_save_collisions.md`
- Outcome: Each save uses a unique temporary file and atomic replacement; failures clean up temporary files. Overlapping saves cannot rename an inode another writer is still modifying. Logical multi-server edit coordination remains out of scope.
- Governing policy: ADR0001; user-facing process in docs/team-delivery.md, CHANGELOG.md and regenerated llms-full.txt.

Validation used the actual Office virtual environment and AbstractCore 2.35.0. The full run passed 785 tests and 125 subtests; three remaining shutdown/usage fixtures still assumed implicit submission. After updating those mock completions while preserving their assertions, that group passed 25 tests and 5 subtests. The final restart/observation/adversarial group passed 28 tests, including the additional startup regression. Other updated protocol fixture groups passed (architecture 12, check-ins 18, diagram 15, orchestration/parallel 40, queue/pause/power 67 with 15 subtests). Actual-runtime dashboard and recovery-attention browser checks passed. Independent adversarial review found no remaining concrete blocker in the inspected new paths. Two known full-run warnings: socket fixture shutdown and AbstractCore utcnow deprecation.

Real AIRelays/gpt-6-luna test with AbstractCore 2.35.0: seeded CLI product contract, Linus completed in six turns with one passing program check and explicit ready; Riley independently completed in three turns with two passing program checks and a pass verdict. This proves that small implementation-to-QA path, not general project completion or throughput. Report: test-results/live-program-handoff.json.

Validation environment finding: adding global site-packages through PYTHONPATH accidentally selected AbstractCore 2.31.1. Those runs are not production-runtime proof. Corrected runner appends the shared pytest location after the venv packages and asserts the imported AbstractCore path/version. The earlier 180-second browser test reached a passing owner check but no final QA; the 300-second browser test reached independent QA but timed out before a final verdict and encountered provider timeouts. Both remain incomplete evidence, never delivery passes.

## Residual risks and follow-up

Model declarations are not proof of product quality; independent QA and the final-delivery guard remain necessary. No measured end-to-end speedup is claimed. Directory ACL-only changes with unchanged mode bits are not fingerprinted by the permission cache; process restart clears it. Forge image capability remains 0353 and its room remains paused. The read-only audit covered all 23 rooms (four active, nineteen paused), with deeper traces from all five Floor 3 rooms; none were manually rewritten.

## Deployment verification — 2026-11-14

Deployed on port 8780 as PID 34061 after a graceful drain of PID 65191; seven unfinished runs were saved for restart. The live API exposes the new checkpoint and remaining-gaps fields. All 23 rooms retain their exact pause timestamps (19 paused, four active) and closed/archived semantics. Endpoint capacities and credential-store SHA-256 are unchanged; deployed source hashes match the pre-restart receipt. Luna #3 is blocked with its three-attempt exhausted hold restored and no queued/running task run; Forge remains paused. No room pause/resume controls or project files were manually changed. Receipt: `/tmp/office-followup-deployment-receipt.json`. This establishes activation and state preservation, not long-term delivery improvement.
