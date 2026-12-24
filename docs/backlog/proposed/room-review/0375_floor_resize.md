# Proposed: Keep the selected room visible when the floor resizes

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P2

## Context and current code reality
Narrowing the viewport strands the selected room outside the view. `static/app.js` `showOffice` 674–687 fits the floor. The resize observer around 800 updates aspect without refitting the overview. At 1440×950 → 390×844 the occupied room disappeared while its metrics stayed at the edge. Reloading narrow showed the full floor.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## Proposed direction
Recompute overview bounds when usable space changes and preserve deliberate pan or zoom where feasible. Anchor indicators to visible rooms. Offer an accessible fit or return-to-selected-room control and readable room names on touch.

## Dependencies, non-goals and ADR status
Work with `static/rooms-scene.js`, `static/office-navigation.js` and 0040. Avoid resetting a user-controlled camera on every small resize. No change to room assignment or ADR.

## Promotion and validation
Compare cold load, both rotation directions, sidebar expansion, mobile dock and floor switches with one and several occupied rooms. Assert the selected room can be found and entered, no orphaned controls, and manual framing is recoverable.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
