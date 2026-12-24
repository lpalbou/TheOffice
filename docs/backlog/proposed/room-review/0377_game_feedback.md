# Proposed: Check action feedback and pacing during ordinary play

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P2

## Context and current code reality
Different outcomes look alike and the arena shifts mid-play. Lumen `js/game.js` 7–21 emits the same hit event on shield absorption and life loss. `js/app.js` 30–35 and `styles.css` shift the centered canvas by 17 px on shield pickup at 375×800. `js/render.js` and `js/audio.js` reuse the same damage signals.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## First change and regression case
Use the [Lumen Drift revision brief](../../../room-review/room-briefs.md) with accepted build `23-v18-e9422a9d`. The offline replay at 375×800 moved the canvas from 294.22 to 277.22 CSS px. Capture bounds around pickup and expiry and compare two muted collisions with and without a shield. Leave wave balance unchanged in the first revision.

## Proposed direction
Add an optional game QA exercise covering shield consumption versus damage, stable HUD geometry, power expiry, repeated wave clearance, mute and reduced motion. Record ordinary input traces separately from controlled scenarios and pair state assertions with actual frames.

## Dependencies, non-goals and ADR status
Use 0362, 0365 and the existing file-origin browser checks. Reuse room work where available. No game-specific engine gate, automatic product edits, mandated touch controls or balance target. No ADR change expected.

## Promotion and validation
Capture before, active and expired power frames at 375 and 1280 widths. Compare canvas bounds, lives, icon and sound event, and ask whether outcomes remain distinguishable silently. Replay narrow and wide input sweeps across several waves. Report timing distributions and last-enemy stalls without treating one route as a deadlock.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
