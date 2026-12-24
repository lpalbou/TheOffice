# Proposed: Preserve customer stops across every restart path

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P0

## Context and current code reality
A parked task can return to To do without the customer. `engine.py` `update_task` stamps `customer_parked` and the keeper filters it, but `_resumable` and `_resume_first_plan` (1847–62) can restart an idle plan after 120 seconds. `delivery_process.py` `manage_delivery_task` (318–373) also resumed a parked task and cleared the marker.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## First change and regression case
First extend the keeper’s customer-stop test to cover the two paths it misses. Create an Ada design, park it via `update_task`, seed `stopped_since` 125 seconds in the past and invoke the initialization tick. Separately try `manage_delivery_task('Theo', …, 'resume', …)` with a current version. Assert both remain parked. Check the marker in `_resumable` and before manager resume. Reject dispatch if a restored continuation still carries the hold. Confirm an explicit customer release clears the marker and a normal technical hold can still recover.

## Proposed direction
Centralize the customer-stop guard at transitions and dispatch, including initialization, manager tools and restored continuations. Preserve who parked the task and why. Surface the required action without waking a worker.

## Dependencies, non-goals and ADR status
Follow ADR 0001 and 0361. Distinguish deliberate stops from repair holds and ordinary backlog entries. No blanket prohibition on autonomous recovery.

## Promotion and validation
Extend `tests/test_delivery_keeper.py` and `tests/test_architecture_phase.py` with a fake clock, manual park, Theo resume, tick, save/reload and explicit customer restart. Assert no run or capacity reservation before release and exactly one eligible owner after it. Keep automatic one-time recovery for an unparked plan.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
