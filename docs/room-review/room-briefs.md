# Follow-up requests for the three accepted products

[Back to the decision brief](README.md) · [Persistence tests](../backlog/proposed/room-review/0370_persistence_round_trips.md) · [Gameplay tests](../backlog/proposed/room-review/0377_game_feedback.md)

These are proposed revision briefs. No room has been reopened. Work from a copy of the named build and preserve the original receipt. Each quoted paragraph can be used as customer feedback. The checks below it are for the team.

## Sprint Board · Protect saved work first

**Baseline** · `25-v8-8ea1b103` · Criteria 6–8 · Suggested owner Linus, independent verification by Riley.

> If I open the board twice, don't let an older tab silently erase newer work. If both edits cannot be kept, tell me the board changed elsewhere, keep my draft, and let me download it before I reload. Only say “Saved on this device” when that version was actually saved.

**Reproduce.** In one fresh browser profile open the same local `index.html` twice. Add “First” in A and then “Second” in B. Reload A. The current build shows only “Second” despite two successful save messages.

**Change boundary.** Start at `src/app.js` 5–9, 65–72, 97–100 and `src/persistence.js` 71–104. Track the loaded baseline and detect conflicting changes before ordinary saves and confirmed imports. A storage event can warn early. A separate read and write still leaves a race, so test simultaneous saves and document any file-origin limitations. Preserve the four immediate directional controls required by criterion 3. No account, server or collaborative editing service.

**Required evidence.** Record the values on disk and in both tabs after reload. Either both cards survive, or the newer saved board stays intact and the unsaved draft can be exported and reopened. Repeat with a theme change and a confirmed import. A clean single-tab save and reload must still work.

**Separate follow-up.** Before adopting a JSON import, prove it can be exported again. Use the 523-card example in the [report](README.md#b-what-customers-actually-receive). If formatting alone exceeds the limit, offer compact JSON. If the input cannot be retained or recovered, preserve the current board and explain why.

## Pocket Ledger · Use one meaning for a CSV path

**Baseline** · `18-v14-95c75a88` · Criteria 5–7 · Suggested owner Linus, independent verification by Riley.

> Let me export to ~/example.csv and import from the same path in either the menu or the command line. If you cannot resolve the path, tell me how to correct it and leave my data untouched.

**Reproduce.** Use a disposable home with a ledger containing one expense. Choose menu 7, type `~/example.csv`, then use menu 6 with the same path in a fresh database. The exporter expands home and the importer tries to open a literal tilde. Also quote the path in a shell so the application receives the same characters.

**Change boundary.** Share path expansion across `pocket_ledger/csvio.py` 15 and 33–40 and `menu.py` 86–99. Make the overwrite check and actual write refer to the same destination. Preserve the database and sidecar exclusions, the existing confirmation behavior and the standard-library-only requirement.

**Required evidence.** In isolated homes run menu → CLI and CLI → menu round trips. Compare date, type, cents, category and note in a fresh ledger. Also check a path with spaces, a missing parent, an unknown home and a declined overwrite. No traceback, no partial import and no changed destination on cancellation. Rerun the existing 14 tests and shared acceptance script.

## Lumen Drift · Keep the target still and make collisions legible

**Baseline** · `23-v18-e9422a9d` · Criteria 4, 5 and 8 · Suggested owner Linus, visual review by Ada and independent replay by Riley.

> When I pick up a power, keep the arena in the same place. If a collision uses my shield, show it breaking around the ship. If I lose a life, show which life disappeared. I should be able to tell the two outcomes apart with sound muted.

**Reproduce.** Open the local game offline. At 375×800 press Enter and hold Up for roughly 375 ms. In the accepted build the score reaches 50 and the canvas moves up 17 CSS pixels as the shield timer appears. Collision handling emits the same hit event for both outcomes.

**Change boundary.** Reserve a stable HUD area for power timers in `styles.css` and `js/app.js`. Distinguish shield consumption from damage in `js/game.js`, then render a broken shield outline versus a changed life marker in `js/render.js` and the HUD. Use distinct sounds if useful. Keep controls, hit boxes, timing and difficulty unchanged. Reduced motion should retain a stationary cue.

**Required evidence.** At 375×800 and 1280×800 capture the canvas bounds before pickup, during use and after expiry. Suggested tolerance is one CSS pixel. With three lives and a shield, contact consumes the shield and leaves three lives. After invulnerability ends, a fresh unshielded contact leaves two. Natural shield expiry must never imply damage. Record the HUD and events, repeat muted with reduced motion, and distinguish controlled collisions from ordinary input. Keep the two wave-clearance routes as regression checks.

## What counts as a useful handoff

For each revision attach the build ID, exact inputs, expected result, observed result and a screenshot or transcript. State any unresolved limits. Repeating an earlier pass on a different build provides no evidence for the changed behavior.
