# Proposed: Account for older verification gaps at final review

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Context and current code reality
Long rooms hide earlier unverified requirements. `engine.py` `verification_debt` (2754–60) slices to 40 entries in task order and clips prose. Sprint had 45 recorded follow-ups at capture. An early offline check fell outside the default list. Some old entries describe work later covered.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## Proposed direction
Give gaps stable references and a disposition such as covered by later evidence, superseded, open or disclosed limit. Offer unresolved counts plus paged detail and link relevant regression checks into the next milestone. At final review reconcile every material gap against current criteria.

## Dependencies, non-goals and ADR status
Use 0365 and 0362 with the existing task experiment index. Preserve context limits from 0130. Avoid copying all historical text into every prompt or blocking delivery on obsolete notes. Review ADR 0001 if adding a mandatory gate.

## Promotion and validation
Test 45+ gaps, duplicates, reordered tasks, superseded work and a fresh reviewer after restart in `tests/test_review_verdicts.py`. Recover the earliest unresolved scenario and show its outcome. Measure prompt size and repeat checks against the existing baseline.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
