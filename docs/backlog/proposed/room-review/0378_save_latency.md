# Proposed: Measure cross-room stalls during saves

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Context and current code reality
Formatting one room can exceed the server tick interval. `engine.py` 172–182, 300, 364–376, 4683–85 and `OfficeRooms` share a lock while serializing histories. Median format time on three lab records was 136–199 ms. `server.py` 344–347 advances 100 ms per iteration. User latency has yet to be measured.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## Proposed direction
Benchmark one busy large room alongside one quiet interactive room. Separate lock wait, serialization, disk, tick interval and client latency. Compare compact serialization first, then ordered per-room persistence only if justified. Test elapsed-time animation with a bounded catch-up interval.

## Dependencies, non-goals and ADR status
Respect 0360 atomic saves, 0350 light state and ADR 0001. No weaker durability, hidden write loss or change to spending and pause clocks. Require an ADR before changing persistence guarantees.

## Promotion and validation
Run matched trials at small, 32 MB and 46 MB sizes. Record p50/p95 input latency, save time, walking duration, memory and recovery after interruption. Reject changes that reorder a saved transition, lose accepted state, or fail atomic-save tests.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
