# What I would change in TheOffice

**Decision brief · 12 December 2026** · [Evidence and screenshots](#what-was-examined) · [Proposed work](../backlog/proposed/room-review/README.md)

## 1. Blueprint removed on 12 December 2026

The removed Blueprint was a **map of task prerequisites**. One block is one task. An arrow from A to B means B lists A as a prerequisite. Height and color encode status, distance follows dependency depth, and the extra labels name files written. The position of a block says nothing about importance, elapsed time or how much product is finished. “Your project, taking shape” suggests a product model. That is why the view is hard to interpret even with perfect rendering.

**Real example.** In Sprint Board, #13 covers card movement and #16 covers JSON import/export. The arrow from #13 to #16 exists because the team scheduled one after the other. It does not tell you that JSON requires drag-and-drop. And after both finish, that arrow still exists. It says nothing about what is holding up delivery today.

The **Task board** shows assignments, **Architecture** shows how the software fits together and the **Delivery dashboard** shows what is left. Task details retain clickable prerequisites. The original suggestion to relocate Blueprint was superseded by removing it entirely, including the background renderer. The blocker explanation below remains a proposal.

### What the customer would see

The examples below use real Lumen task names. The first is a proposed test state with #27 still open. The second uses the accepted record. The labels illustrate the proposed controls.

> **Lumen Drift · Waiting for a gameplay fix**  
> Linus is fixing a long delay at the end of the first wave. The release is waiting for that change.  
> **Next check** · Can a player clear the first wave without getting stuck chasing one asteroid?  
> **You** · No action needed.  
> **View fix #27**　·　**Why is release #23 waiting?**

Opening **Why is release #23 waiting?** reveals the technical detail. Both #23 and #27 need to edit `js/game.js`. The team must finish #27 before #23 can use that file. I verified the transition with `task_graph.build_graph` on an in-memory copy, setting #23 to To do and stubbing other readiness gates. With #27 ongoing it reported a shared-output wait. With #27 done that wait disappeared.

| Release #23 needs | State | What you can do |
|---|---|---|
| #27 · Repair ordinary enemy pressure and wave progression | Waiting for Linus | Open #27 and see the last failed playthrough |
| #22 · Gameplay sound and particle feedback | Finished | Inspect the prior delivery if needed |

When #27 passes, remove that wait. Show “Queued” until the next run actually starts. Do not keep showing a historical dependency as a live blocker.

> **Lumen Drift · Accepted**  
> Saved build **23-v18-e9422a9d**  
> **Open game**　·　**Download build**　·　**Review evidence**  
> The final reviewer left offline operation and sound quality to the customer.

**Test the idea before polishing it.** Give five first-time viewers a blocked fixture, a QA-in-progress fixture and an accepted fixture. Without explaining the UI, ask “What’s happening? Who acts next? Do you have to do anything?” My suggested target is four of five correct on all three within 15 seconds per screen. If they fail, revise the wording or placement. This test has not been run. [Implementation brief 0374](../backlog/proposed/room-review/0374_blueprint_readability.md)

## 2. Make these three changes before increasing autonomy

Start with the first row. Each row is independently testable. Keep the current team and review cadence while making these changes.

| Order | First failing test to add | Smallest useful change | Ship when |
|---|---|---|---|
| [0367](../backlog/proposed/room-review/0367_customer_park.md) · Respect Stop | Park a first design, advance 125 seconds, then try Theo’s resume on a parked feature. | Check customer intent before either transition and again before dispatch. Only an explicit customer restart clears the hold. | Both tasks stay parked across reload. No run starts. A customer release starts one eligible owner. |
| [0366](../backlog/proposed/room-review/0366_review_contract.md) · Invalidate obsolete approval | Pass “starts”, open the result, add “pauses”, accept the old result. | On an effective criteria change, invalidate the old decision and presentation. Check the same requirement identity again when accepting. | The old result cannot be accepted, even without sending a presentation ID. A change to a planning note alone leaves it valid. |
| [0365](../backlog/proposed/room-review/0365_criterion_evidence.md) · Stop false QA credit | Submit a blocked review with no checks and a plausible “verified” sentence. | Require each credited result to cite a matching check or inspected artifact. Record incomplete and failed observations separately. | The test yields 0/1 verified. A later unrelated check cannot fill it. Two genuine complementary checks still accumulate. |

**Keep the second look that caught the Lumen error.** Give Theo a short list of disputed claims with the relevant evidence. Avoid another general review round. A reviewer who observes an orb pickup has established scoring. Combat still needs its own observation.

## 3. Give each room one concrete follow-up

All three final products now have customer acceptance records. These are proposed revisions to new working copies. Keep the accepted builds available unchanged. [Copy-ready room briefs and test steps](room-briefs.md)

| Room | First change | One decisive check |
|---|---|---|
| Sprint Board | Prevent an older tab silently replacing a newer board. Highest product priority because saved work disappears. | Add a different card in each of two tabs. Both survive, or the second writer gets a conflict warning and a recoverable draft. |
| Pocket Ledger | Resolve the same CSV path consistently in menu and CLI. | Type the literal `~/example.csv` in export and import. The second command reads the file the first one wrote. |
| Lumen Drift | Keep the arena stationary when powers appear. Give a shield break a different cue from losing a life. | In a muted 375 px window, the arena stays put and a viewer can tell which collision cost a life. |

## 4. Animate what the team is actually doing

Start with two transitions. **When a model slot is unavailable**, stop typing and show “Waiting for a model slot”. When processing begins, resume the working pose. **When a task is accepted**, show “Task accepted” and keep the room working or idle. Reserve “Product accepted” and the celebration for a saved final delivery. Verify both pairs with sound off and reduced motion on. [Activity 0376](../backlog/proposed/room-review/0376_activity_motion.md) · [Acceptance 0373](../backlog/proposed/room-review/0373_acceptance_signals.md)

**Defer** more agents and a storage redesign. There is a measured serialization cost, but no production latency measurement yet. The rest of this report preserves the evidence and narrower follow-ups for when they matter.

---

## What was examined

Two independent adversarial reviewers examined orchestration and product delivery, and graphics and animation respectively. I cross-checked findings against source, replayed isolated engine scenarios, ran selected tests, opened the generated products and captured the Office fixture. I interpreted “those rooms” as the three active December projects in `lab-projects/`. Older projects supplied context only.

The local tree already had substantial uncommitted edits over `ef14bd717bb7`. The app and lab rooms changed independently during inspection. Times are UTC. The early snapshot ends at 01:32:46–50 for the two active web rooms. The first outcome check was at 01:43:57. A follow-up after 02:00 confirmed that all three finals had been accepted. Line references use the working copy with `engine.py` SHA-256 prefix `6d6efe5bddaf` and `static/app.js` `7e7edfcf422b`. Use the function names if lines move. This is a point-in-time audit, not a deployment certification.

| Room | Early board | Runs, including audits / reviews | Final QA runs | Recorded outcome at recheck |
|---|---|---|---:|---|
| Pocket Ledger | 19 done, 1 cancelled | 129 total, 30 / 37 | 9 | #18 customer accepted, package `18-v14-95c75a88` |
| Sprint Board | 28 done, 1 ongoing | 179 total, 48 / 41 | 8 | #25 customer accepted, package `25-v8-8ea1b103` |
| Lumen Drift | 24 done, 1 cancelled, 1 in review | 162 total, 42 / 38 | 10 on #23 | #23 returned to backlog, then #27 finished and #23 was accepted as `23-v18-e9422a9d` at 01:52:01 |

Counts use saved runs by kind and task ID, without adding later activity. **236 of 470 runs were audits or reviews.** Sixteen tasks were titled “Resolve verification approach…” across the three boards. Reported input totals were 47.91M, 67.40M and 59.22M tokens respectively. These are workload indicators. They do not measure waste, unique context, billing, time saved or relative model quality. Compare cost per independently reproduced journey and reopened failures on matched briefs before changing team structure. The [earlier campaign](../../experiments/collaboration-campaign/recommendation.md) also leaves the optimal topology open.

## A. Orchestration

### P0 · A review can earn credit for the behavior it failed to verify · [0365](../backlog/proposed/room-review/0365_criterion_evidence.md)

**Observed near-miss.** Lumen #23 v9, build prefix `8b4cffcb`, accumulated criterion 3 from run `a69e6828` ending “combat remains unverified” and criterion 9 from `c6ddf217` saying “This verifies only that portion of criterion 9.” Run `58553ffd` passed after adding 8 and 10. Theo challenged coverage, Riley withdrew the conclusion at 01:33:22, and Theo postponed the task. This demonstrates an erroneous pass before customer acceptance. It does not establish a broken game. Sprint #25 v7 independently kept “midnight rollover failed as described” as verified in `0c5013a4` despite a changes-requested verdict.

**Reproduced after a concurrent fix.** The new wording filter in [verified_criteria](../../engine.py#L2776) rejects “remains unverified”. It still accepts the other two examples, and lines numbered 3 and 4 for two criteria fall back to positions 1 and 2. In a disposable `Verdicts.final` fixture a blocked review with no browser checks and “1: The button is probably there but I cannot see it.” earned 1/1. A subsequent passing fixture check with an empty verified list succeeded. A textual blacklist will keep missing paraphrases.

[finish_review](../../engine.py#L3389) can convert a blocked or change request into partial progress. [Recording](../../engine.py#L5159) preserves mapped lines and [the next prompt](../../engine.py#L2804) tells the reviewer to skip credited criteria. Make the disposition explicit per criterion, attach relevant check or artifact references, and separate observed, failed, partial and genuinely unobservable limits. Keep successful independent observations on an unchanged build. When evidence conflicts, reopen the disputed portion and show why.

### P0 · Changing the dashboard can leave an obsolete pass actionable · [0366](../backlog/proposed/room-review/0366_review_contract.md)

**Reproduced in an isolated Office, independently of the unsupported-credit case.** Pass “The game starts”, prepare the presentation, then use Theo’s delivery-plan update to add “The game pauses”. The task stayed version 0, customer status offered `decide`, and setting done with the previous presentation ID succeeded. This test substituted browser evidence and used real engine transitions. No live acceptance was performed.

[update_delivery_plan](../../delivery_process.py#L227) increments the plan revision, but [sync_final_criteria](../../engine.py#L2741) mutates the task list in place. [Presentation reuse](../../engine.py#L2589) and [acceptance](../../engine.py#L2921) check versions and files without binding the effective reviewed criteria. Checking that today’s list contains today’s requirements cannot establish what yesterday’s reviewer saw. Bind the decision to criteria, launch and source identity. Reject stale in-flight verdicts and presentations while retaining unaffected observations.

### P0 · Customer-parked work has two paths back to the queue · [0367](../backlog/proposed/room-review/0367_customer_park.md)

After a customer moves a task to backlog, [update_task](../../engine.py#L2970) sets `customer_parked`. The delivery keeper correctly excludes it. In isolated transition probes, [the first-plan helper](../../engine.py#L1847) with 125 seconds on its quiet timer changed the design to To do while retaining the marker. [Theo’s resume](../../delivery_process.py#L318) moved an ordinary parked task to To do and cleared the marker. These are reachable method results, not evidence that a specific live user incurred spend. Enforce the stop at both transition and dispatch. Test restart, queued work and explicit release.

### P1 · The retry contract and code disagree · [0368](../backlog/proposed/room-review/0368_recovery_renewal.md)

[ADR 0001](../adr/0001_delivery_execution_and_recovery.md#L11) requires changed evidence before resetting verification and keeps technical recovery internal. [The keeper](../../engine.py#L5684) and [_move_board](../../engine.py#L5731) permit a one-time automatic renewal even after the bounded repair was spent. [Tests](../../tests/test_delivery_keeper.py#L105) expect that behavior. [Team delivery](../team-delivery.md) describes both approaches. The renewal is bounded. The unresolved decision is whether the same evidence justifies another attempt and when a technical stall warrants a customer question. I favor requiring a changed input and escalating actual product tradeoffs only. Preserve the history of 0361 and settle the policy explicitly.

### P1 · Long runs obscure old gaps and slow shared work · [0369](../backlog/proposed/room-review/0369_verification_gaps.md) and [0378](../backlog/proposed/room-review/0378_save_latency.md)

[verification_debt](../../engine.py#L2754) returns the last 40 gap strings in task iteration order. Sprint had 45, Pocket 30 and Lumen 23. Five Sprint entries fell outside the default list, including a network instrumentation caveat. Some were superseded by later work. Track their disposition and let a new reviewer retrieve each one without resending the full history. A shorter prompt alone cannot settle old questions.

[Office._save](../../engine.py#L364) serializes history under a shared lock, including [after tool results](../../engine.py#L4683). On copies, five Python 3.12.16 trials of just `json.dumps(record, indent=2, ensure_ascii=False)` gave medians of **136 ms** for Pocket (32.4 MB), **184 ms** for Lumen (40.2 MB) and **199 ms** for Sprint (46.0 MB). The [ticker](../../server.py#L344) waits 100 ms then advances 100 ms. Lock contention could delay other rooms and slow travel. These are formatting measurements, not observed live request latency. Benchmark a busy room alongside a quiet room before changing lock scope or durability.

## B. What customers actually receive

### Pocket Ledger · Strongest evidence of a complete ordinary journey

The accepted Python package has a clear README, a shared service layer, integer cents, persistent SQLite data, explicit overwrite confirmation and validated CSV import. In a disposable home, all **14 discovered unit tests** and the **eight checks in the shared acceptance script** passed. The script and unit tests overlap. I also added an expense and exercised export, import and listing independently.

**Reproduced round-trip failure.** Export the literal path `~/example.csv`, then import exactly that string. Export succeeded and import returned file not found. The expanded absolute path imported correctly. A shell normally expands an unquoted tilde, but the menu supplies the literal text. Compare `pocket_ledger/csvio.py` lines 15 and 33–40 with `menu.py` 86–99. Normalize both interfaces through the same path handling. For the report, align the chart origins and use a distinct marker for a nonzero amount rounded below one bar. The printed numbers remain correct.

**Packaging.** Nine of 32 entries in the accepted manifest were generated Python bytecode. [snapshot_build](../../engine.py#L2509) copies the tree and [archive export](../../server.py#L173) enumerates it again. A clean package inventory would make it easier to tell what was actually reviewed. Retain deliberate runtime dependencies and tests. See [0371](../backlog/proposed/room-review/0371_release_manifest.md).

### Sprint Board · Functional and polished, with a silent lost-update case

The desktop view has a clear hierarchy, restrained color and an accessible alternative to dragging. A browser-clock replay in Europe/Paris crossed midnight with an editor open. “Due” changed to “Overdue” and the unsaved title survived. The earlier failed rollover observation belongs to an older revision. The HTML, styles and source I exercised matched the accepted build byte for byte.

![A populated Sprint Board with four movement buttons and Edit on one short card](populated.png)

Sprint criterion 3 specifically requires four immediate movement buttons usable with Enter or Space. I withdraw the earlier suggestion to collapse them. Keep all four actions visible, use a compact group and test focus after movement. Change the untouched starter warning to “Ready for your first card”. Reserve “Unsaved changes” for an actual edit that has not been persisted.

**Reproduced in offline Chromium.** Open the same file in two tabs before editing. Add “First” in A and “Second” in B. Both say “Saved on this device”. Reload A and only “Second” survives. `src/app.js` 5–9 and 97–100 loads once and writes the whole board. Detect a stale baseline before overwriting. Offer reload or export of the local draft if a safe merge is unavailable.

**Separate boundary case.** One column and 523 cards with numeric string IDs, title “Title”, 9,900 ASCII description characters, no labels and blank dates produced 5,215,855 compact JSON bytes. Parsing succeeded. Pretty serialization reached 5,256,710 bytes, above 5 MiB. Both save and download use that serializer (`src/persistence.js` 71–104, `src/interchange.js` 12). An accepted import can therefore leave a session with no working backup path. Validate round-trip feasibility before replacing the board or support compact export. [0370](../backlog/proposed/room-review/0370_persistence_round_trips.md) covers both products without baking their specifics into Office.

### Lumen Drift · Accepted after a second look

**Accepted-build recheck.** On a disposable copy of `23-v18-e9422a9d` I launched with networking disabled in Chromium at 375×800 and 1280×800. No HTTP requests were observed during launch, pickup, pause and restart. This only covers that route. The shield moved the playfield 17 px on the smaller viewport and 1.72 px on desktop. The reviewer’s original disclosure remains part of the receipt.

Offline ordinary keyboard input launched the game, collected an orb for 50 points, activated the shield, paused and restarted at zero with three lives. The ship silhouette, enemy geometries, outlined pickups and three separated counters are easy to scan at desktop size. The open playfield is useful. Enemy pressure and outcome cues deserve more attention than further decoration.

![Lumen Drift in play with the ship, orb, shield pickup, enemies and score counters](play.png)

**Pacing replay.** Using the pure game update at 60 steps per second, hold Up for 18 steps, then fire continuously and alternate left and right every 24 steps, left first. For the wider route add 48 Down steps after Up, then fire and alternate every 180. No seeded game state was required.

| First wave clearance | Narrow sweep | Wide sweep |
|---|---:|---:|
| Initial `js/game.js` digest `6d468ff1c2c8` | 82.88 s | 8.73 s |
| Concurrent #27 revision `7d38134cb2ad` | 31.32 s | 8.73 s |

The first route spent much of its time chasing the last looping asteroid. Both routes progressed. This is a sensitivity test, not a deadlock or an estimate of typical player performance. The second version improved the slow route. Keep both as regression cases and sample new players before choosing a balance target. I did not verify every wave, sound quality or the entire final brief.

## C. Graphical representations

### The room works as a social view

![Isolated Office fixture showing the five people, highlighted Theo, status card and workspace](inside.png)

The office has a coherent palette and recognizable landmarks. The highlighted hand and plain-language status point to the same person. Keep that pairing. The wall is difficult to read at room scale, so its most valuable job is to summarize decisions, blockers and what changed. Let the board or dashboard handle detail. In the floor view, prioritize occupied rooms and pending decisions over identical invitations in every empty slot.

### Historical screenshot of the removed view

![The Blueprint tab is selected, Task board shows 29 and almost the entire graph disappears](blueprint.png)

**Browser replay.** I supplied just the Sprint task IDs, titles, states, owners and dependencies to the isolated fixture. The dock shows 29. Other fixture totals, including the footer’s 46, belong to the synthetic host. The blank-looking center is the rendered default view. This is a visualization problem, not an empty source graph.

The old renderer combined world-sized labels with fixed fog and a camera that pulled back as the graph grew. In the Sprint replay the visual reviewer calculated that 28 of 29 titles were at or beyond the fog end. This was a separate rendering issue.

Removal also eliminated the repeated graph traversal. [0379](../backlog/deprecated/0379_blueprint_cost.md) is retired. [0374](../backlog/proposed/room-review/0374_blueprint_readability.md) covers the remaining blocker explanation.

### Resizing loses the occupied room · [0375](../backlog/proposed/room-review/0375_floor_resize.md)

| Desktop resized to 390×844 | Fresh load at 390×844 |
|---|---|
| ![Occupied room outside the viewport with floating metrics](phone.png) | ![Cold load shows occupied room bottom left](freshphone.png) |

[showOffice](../../static/app.js#L674) computes a floor fit, while [resize](../../static/app.js#L800) updates the projection without repeating that fit. Preserve the selected room through rotation and panel changes, provide a fit control and keep a readable name with each actionable marker. Respect intentional panning.

### Task detail can disagree with the engine · [0372](../backlog/proposed/room-review/0372_task_truth.md)

52 of the 75 early tasks declared `output_paths` and none declared `owned_paths`. [The brief](../../static/task-brief.js#L10) and [workstation](../../static/workstation-views.js#L57) read the latter. The [test fixture](../../tests/task-brief.mjs#L29) supplies it and passes. The brief also infers readiness independently and [can overwrite the status message](../../static/app.js#L517). Work begun on delivered prerequisites, architecture agreement and overlapping output paths need the scheduler’s actual reason. Use serialized engine fixtures and a shared readiness result. This complements the remaining acceptance work in [0140](../backlog/planned/0140_task_module_ownership.md).

## D. Animated feedback

**A task receipt can sound like a final celebration.** [projectStatus](../../static/project-status.js#L28) distinguishes the two. [offTimeStatus](../../static/off-time.js#L42) changes either accepted title to “Delivered · the team celebrates”. Meanwhile [the dashboard](../../static/delivery-dashboard.js#L14) says a final proposal is still required whenever no task is active, even after final acceptance. The [confetti guard](../../static/celebration.js#L117) is separate. I found misleading text, not evidence that a task-only receipt actually fired confetti. [0373](../backlog/proposed/room-review/0373_acceptance_signals.md) keeps the signals consistent.

**Busy is too broad for typing.** [Capacity waits](../../engine.py#L4880) can occur while an agent is busy. [Finger animation](../../static/agent-motion.js#L81) follows busy and [room metrics](../../static/rooms-scene.js#L53) can say working. A [failed poll](../../static/app.js#L613) changes the connection string while the previous scene continues. The three early lab records contained no capacity-wait traces. This is a code-path risk supported by older rooms, not a diagnosis of these runs. [0376](../backlog/proposed/room-review/0376_activity_motion.md) should preserve the good existing reduced-motion camera and raised-hand behavior and respond to preference changes without a reload.

| Situation | Feedback I would use | What the customer can infer |
|---|---|---|
| Capacity wait | Resting pose and short reason | Work is queued, with no fabricated progress |
| Tool or test running | Workstation activity and current action | What is being attempted |
| QA partial or disputed | Persistent criterion count and link to missing evidence | What remains to prove |
| Connection stale | Stop active loops, keep last observation time and an explicit reconnect label | The displayed state may have changed |
| Customer decision | Static highlighted hand, short optional wave and one chime for new attention | Who needs a decision |
| Final accepted | One celebration linked to the saved build, with a quiet equivalent | Which version was accepted |

**Lumen needs different effects for different outcomes.** At 375×800 the canvas top moved from 294.22 to 277.22 CSS pixels as the shield strip appeared. Reserve the strip to keep the arena stationary. Shield absorption and actual damage both emit `hit`, drive the same burst and sound and trigger the same blink (`js/game.js` 21, `js/app.js` 30–35, `js/render.js` 10, `js/audio.js` 7). The shield ring and life counter do change. A distinct shield-break ring and damage cue would make the cause clear even muted. Reduced particles already exist. Keep the ship visible in a reduced-motion damage treatment.

| Before pickup · top 294.22 px | Shield active · top 277.22 px |
|---|---|
| ![Arena before collecting the shield](before.png) | ![Arena shifted upward when shield time appears](after.png) |

![Lumen Drift title at phone width, with part of the score section below the fold](lumen375.png)

At 375 px the title has 266 px of content in a 232 px scroll area. Scores are reachable by scrolling. The more significant issue is scale during play. An 18-unit pickup letter becomes about 7 CSS px and a four-unit projectile about 1.6 px. The brief requests keyboard play. A narrow-window check need not impose touch controls. See [0377](../backlog/proposed/room-review/0377_game_feedback.md).

## Verification and limits

- All executions used disposable copies or the repository’s isolated model fixture. No live room commands, inference requests, deployment, acceptance actions on real projects or application edits were made by the reviewers. Images are captured evidence, without customer histories or connection details.
- Python 3.12.16 on the copied tree passed **170 tests and 16 subtests** across delivery keeper, review verdicts, delivery process, architecture phase, orchestration flow, office progress, review resilience, throughput, check-ins and team awareness. `node tests/task-brief.mjs` passed. These were selected suites. The adversarial cases above were additional probes.
- Chromium 145.0.7632.6 via Playwright ran file-origin products and the local Office fixture. Pocket ran with Python 3.9.6 and a disposable home. The game replay used Node and fixed simulation steps. No physical phone, audio listening panel, GPU frame-rate study or production latency benchmark was performed.
- For a follow-up trial, freeze each brief, source digest, launch declaration and effective criteria. First repeat the P0 probes, then rerun the product journeys and capture the same views. Track unsupported passes, stale acceptances, unauthorized restarts, saved-data round trips, time to identify the blocker and input latency during saves. Keep elapsed time and token totals alongside outcomes.

The [proposal index](../backlog/proposed/room-review/README.md) contains the scope, dependencies, exclusions and verification for each change. The [backlog overview](../backlog/overview.md) records priorities and lifecycle counts.
