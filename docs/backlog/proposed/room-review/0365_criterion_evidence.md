# Proposed: Require evidence for each verified criterion

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P0

## Context and current code reality
A final can pass on unsupported claims. `engine.py` `verified_criteria`, `record_final_verification`, `finish_review` and `_complete` (2776–2813, 3389–3409, 3511, 5159) accept plausible prose. Even with the new hedge filter, a blocked review with zero checks earned 1/1. Lumen #23 v9 and Sprint #25 v7 show why that matters.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## First change and regression case
Use the existing `Verdicts.final`, `review` and `done` helpers with a single “starts” requirement. Feed an empty checks tuple and a blocked result with “1: The button is probably there but I cannot see it.” Assert no entry in `final_verified`, then attach an unrelated successful check and assert the requirement is still open. Keep the existing two-part positive test. Start by rejecting credit without an observation and removing positional fallback for explicitly numbered lines. Then bind each observation to a criterion, run and build. A mixed review can preserve a supported result while another fails.

## Proposed direction
Give each criterion a disposition and references to qualifying observations on the same build. Keep partial progress, failed checks and explicit limits separate. Reject duplicate or invalid numbering, disallow positional fallback when numbers were supplied, and let a later contradiction revoke credit. Treat legacy unsupported lines as leads for recheck. Keep manual visual evidence possible with an identified artifact and reviewer.

## Dependencies, non-goals and ADR status
Build on 0362 and independent QA. Avoid keyword scoring or one full rerun per review. Clarify evidence and migration rules in ADR 0001 before adoption.

## Promotion and validation
Extend `tests/test_review_verdicts.py` with zero checks, out-of-range 3/4 for two criteria, partial evidence, a failed assertion after a pass and a legacy record after reload. Only the supported subset survives. Two disjoint genuine passes on identical inputs still accumulate.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
