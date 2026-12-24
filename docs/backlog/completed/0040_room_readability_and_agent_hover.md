# Completed: Room conversation readability and agent hover

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Long agent messages made the room conversation hard to scan; names were hard to spot; there was no way to see what an agent said once its bubble expired.

## Current code reality (at completion)
- `static/app.js`: `foldRoomMessages` folds messages over five lines (state kept on the persistent feed item; unfolding holds the feed so the message start stays in view via `event-feed.js` `hold()`); speaker names are pills; `hoverFigure` highlights the hovered figure's ring and turns it toward the camera (room-local frame); name-card hover shows the last room message (`peeking`).
- `static/style.css`, `static/spatial.css`.

## Validation
- `tests/room-ui-browser.mjs` (folding survives polling, short messages never fold, peek, hover highlight and look-at within 0.2 rad).
- Screenshots checked during development.

## Completion report
- Outcome: as requested. Residual: reduced-motion users still see the turn applied instantly.
