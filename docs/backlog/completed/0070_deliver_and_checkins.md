# Completed: Deliver, never pause when work exists; manager check-ins

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09 (branch dev/delivery-and-checkins)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept: the customer never handles the team's technical problems (`customer_issue`), every limit is explicit and reported, no silent fallbacks.

## Context
Task #3's owner run ended on the 50-turn budget after the engineer re-narrated the same analysis about ten turns in a row, misused `browser_test` and never published. Internal recovery counted it as the third technical attempt and paused the task ("The team tried 3 different approaches and has paused"), although a preview had been published earlier and the game on disk worked. Nobody in the team intervened during the loop.

## Current code reality (at completion)
- **Deliver, never pause** (`engine.py`): when a run of kind `task` stops for a technical reason (`failure_kind`: context, output, provider, or the new `stalled` for the turn budget and the check-in stop) and the task has a published result (`published_result`: a preview whose entry is on disk, or a program), `deliver_for_testing` moves it to Review with QA pending instead of parking it. No technical attempt is counted; `orchestration_recovery` becomes `status='delivered'` (cause, error, run, attempts so far; the previous record goes to `orchestration_recovery_history`), Theo posts that the work goes to QA as it stands, and Riley's review prompt says the result is tested as it stands (on a revision, the published result may predate it, so each requested change is checked). `recover_orchestration` does the same for tasks parked before this change or out of attempts. A QA run of delivered work that stops gets a fresh, bounded recovery. Without a published result, behaviour is unchanged. If QA passes, the existing path makes the result the customer's decision and Theo's attention is raised.
- **Customer explanation** (`collaboration_policy.py`): while QA tests delivered work, `customer_issue` says what happened and "The team is testing the work done so far." Once QA concludes, the delivered record no longer explains the task (`has_issue` is false after a pass).
- **Check-ins** (`collaboration_policy.RunWatch`, `engine._checkin`): every owner task run (not Theo's own coordination) is watched turn by turn. A turn makes progress if it wrote or edited a file, published a preview or program, or passed a `browser_test` / `run_program`. A signal pauses the run at the turn boundary for one model call: Theo, or Mara for a technical signal (repeated tool errors, or a conversation near its context budget). The answer is `continue` (recorded in the run trace only) or a direction, posted in the room as an event with `kind='checkin'` (`agent`, `text`, `task_id`, `run_id`) and given to the owner's next turn as "Theo (check-in): …". A check-in that cannot run is reported in the room and the owner continues.
- **Bound**: at most `MAX_DIRECTIONS` directions per run. The next stall with no progress since the last direction ends the run with "Stopped after repeated check-ins without progress", which then goes to QA if a result is published, or to technical recovery if not.
- **Echo suppression** (`engine.say`): an agent's room message that is near-identical to its previous room message in the same run is not posted again; it stays in the history and the trace, and `run['suppressed_echoes']` counts it.

| Constant (`collaboration_policy.py`) | Value | Meaning |
|---|---|---|
| `CHECKIN_EVERY` | 6 | owner turns between routine check-ins, counted from the last check-in |
| `NO_PROGRESS_TURNS` | 3 | consecutive turns without progress that call for a check-in |
| `SIMILAR_RESPONSE` | 0.8 | token Jaccard above which a response repeats one of the previous `SIMILAR_WINDOW` (3) |
| `SIMILAR_MIN_TOKENS` | 8 | shorter responses are connective narration and are not compared |
| `REPEATED_ERROR` | 3 | the same tool error text this many times since the last check-in is a technical signal |
| `MAX_DIRECTIONS` | 2 | directions per run before the next stall ends it |
| `DIRECTION_WORDS` | 80 | requested direction length; a longer one is delivered whole and flagged `over_limit` in the trace |
| `CONTEXT_PRESSURE` | 0.75 | share of the input budget at which a check-in is technical (Mara) |
| `ECHO_SIMILARITY` | 0.9 | token Jaccard above which a room message in the same run is not re-posted |

## Scope / Non-goals
Delivery routing, check-ins, echo suppression. Not: continuing a run in a fresh context before it fills (0130); room styling of check-in events (front end, owned separately).

## Validation
- `tests/test_checkins.py` (17), fake model: loop detection by similar responses (silent `continue`), by repeated tool errors (Mara, technical), periodic check-in, direction in the room (`kind='checkin'`) and in the owner's next turn, long direction flagged, unavailable check-in reported, bound ends the run and routes to QA when published and to technical recovery when not, progress after the last direction keeps the run going, echo suppression per run, turn budget with a preview goes to QA without costing an attempt and a QA pass raises Theo's attention, a parked task with attempts exhausted goes to QA, unchanged behaviour without a result, a stopped QA of delivered work gets a fresh recovery, a customer stop is not delivered.
- Each guarded behaviour was removed once (no delivery, no signals, no echo suppression, no bound, the old `has_issue`, directions not given to the owner) and the matching tests went red.
- Full Python suite: 285 passed.

## Completion report
- Outcome: as requested. The turn-budget error is now classified `stalled` (it was `output`, whose customer text described a single over-long step).
- Residual: the front end does not yet list a delivered task in the issue dialog (`projectStatus` counts only held/failed recovery records) or style `checkin` events; `task.issue` and `orchestration_recovery.status='delivered'` are in the state for it.
