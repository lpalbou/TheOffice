# Proposed: Invalidate stale approvals after dashboard edits

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P0

## Context and current code reality
An old presentation accepts new requirements. `delivery_process.py` `update_delivery_plan` and `engine.py` `sync_final_criteria` (2741–52) merge an open final in place. `prepare_presentation` and `update_task` compare version and files. In the isolated fixture adding pause after a start-only pass left version 0 and the old presentation was accepted.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## First change and regression case
Start in `tests/test_review_verdicts.py` with `Verdicts.final`, a passing Start check and `prepare_presentation`. Call `update_delivery_plan` to append Pause. Assert the action is no longer `decide`, the prior presentation cannot be accepted and the new check is pending. In `sync_final_criteria`, route an effective change through the task revision and review invalidation behavior. Reject both a stale result arriving late and a stale customer action under the same lock. Preserve accepted history. Do not bind to plan revision alone because notes also increment it.

## Proposed direction
Bind review, presentation and acceptance to the effective criteria as well as file and launch identity. Invalidate outdated decisions atomically, including in-flight reviews, and queue missing verification. Preserve applicable individual observations where sound.

## Dependencies, non-goals and ADR status
Coordinate with 0365. Preserve accepted history and do not invalidate on cosmetic dashboard notes. Record the review boundary in ADR 0001 if adopted.

## Promotion and validation
In `tests/test_review_verdicts.py` add, remove with a decision, and reword criteria during QA and after opening a presentation. Exercise acceptance with and without the old ID and after restart. Each stale attempt must fail until fresh review. Unchanged plans must still pass.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
