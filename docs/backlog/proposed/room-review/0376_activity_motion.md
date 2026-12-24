# Proposed: Distinguish working, waiting and stale room activity

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P1

## Context and current code reality
Busy avatars can type through model waits and disconnection. `engine.py` marks busy before capacity reservation and logs `capacity_wait` around 4880. `static/agent-motion.js` 81–98 taps on busy. `static/app.js` 606–613 and 739–778 keep drawing prior activity after poll failure. Several motion preferences are captured once.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## First change and regression case
First replay a capacity wait while the agent is busy and seated. Supply an explicit waiting phase from the run, keep the assignment visible, suppress finger taps and show “Waiting for a model slot”. When capacity is granted, resume the working pose. Disconnect while active and assert a stale indicator replaces movement after the chosen grace period. A successful unchanged response refreshes the observation time. Do not infer phases by parsing friendly text. Test the same sequence in the floor view and room view with motion reduced.

## Proposed direction
Expose a compact activity phase plus last successful observation. Show waiting, active tool work, QA, blocked and stale states in text and pose. Use subdued waiting cues, stop implying live progress on stale data, and honor motion preference changes while open. Keep attention visible without waving.

## Dependencies, non-goals and ADR status
Reuse 0080, 0350 and the existing run activity. Keep travel cosmetic under ADR 0001. No synthetic percentage, new inference or scheduler dependency on animation.

## Promotion and validation
Replay capacity wait → processing → tool → review → disconnect → reconnect, including unchanged-state responses, hidden tabs and room changes. Verify text, counts and motion agree, no duplicate chime, reduced motion works live, and timing never changes dispatch.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
