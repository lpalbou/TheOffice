# Proposed: Reconcile automatic recovery renewal with ADR 0001

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Context and current code reality
The keeper can renew an unchanged exhausted attempt budget. `engine.py` `keep_delivering`, `_effort_spent` and `_move_board` (5684–5765) allow a one-time renewal and eventual customer question. `tests/test_delivery_keeper.py` expects renewal. ADR 0001 line 11 and 0361 require changed evidence to reset and keep technical recovery internal. `docs/team-delivery.md` describes both behaviors.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## Proposed direction
Decide whether an exhausted epoch with no intervention must stay internal. Prefer the ADR default and require a source, declaration or successful preflight change. Distinguish a real product tradeoff from an internal verification failure. Document the chosen boundary and align keeper, diagnostics and tests.

## Dependencies, non-goals and ADR status
Depends on the 0361 recovery contract and 0367. Any deliberate exception needs an explicit ADR revision. Avoid unbounded retries and silent permanent stalls.

## Promotion and validation
Replay spent repair with unchanged files, prose-only edit, changed launch, new successful preflight, restart and pause. Measure attempts, epoch, next owner and questions. Verify no hidden allowance reset or duplicate escalation under the chosen rule.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
