# Completed: Throughput: a restart is harmless, handoffs are messages, Riley reviews the longest wait first, delivered work is an input, customer feedback goes to the owner

## Metadata
- Created: 2026-11-11
- Status: Completed
- Completed: 2026-11-11 (dev/throughput)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept:
  - Every automatic step is visible: a task resumed at load from an older restart rule, a replayed message, the office stopping, a handoff delivered as a message or refused as QA, and customer feedback sent to an owner are room events.
  - Technical problems stay inside the team: nothing in this item asks the customer to resume anything.
  - The open-question hold (`fa7670a`) is kept, as the product owner asked.
  - Every limit stays bounded and visible: the drain deadline, a replay once per run, a dependent unblocked once per delivery.
  - No output cap on model calls.
  - No silent fallbacks: a handoff that is not a task says so to its sender; a run cut by the drain is recorded (`drain_cut`).

## Context
An adversarial audit of the live rooms (blue, red, gpt; `projects/*/.office.json` read only at 2026-11-11 00:01Z, server at `214abfe`) measured why "almost nothing reaches done" although the first reaction to the customer takes under a minute. Its six root-cause fixes: (1) restarts must not destroy work, (2) delete "handoff becomes a new task", (3) keep Riley's verdicts, (4) review oldest-first and open dependents on delivery, (5) never strand a task, (6) customer path without the Theo hop or the whole-room hold. Fixes 3 and 5 were merged as 0320. This item is fixes 1, 2, 4 and 6 (without removing the hold).

**Restarts** (fix 1).
- 8 deploy restarts between 20:05 and 23:49Z, about one every 28 minutes, against a median completed qwen task run of 19 minutes (p75 76).
- Restarts killed 50 runs: Blue 29, GPT 15, Red 6. Blue lost 297 of its 613 agent-minutes (48%); 4 of its 24 task runs completed.
- `open_project` stopped every revision in `discussing`, `queued_implementation`, `implementing` or `reviewing` and moved the task to Backlog ("Revision discussion interrupted; move to To do to resume."), right after `c38bf24` had moved restarted work to To do, undoing it. That stranded GPT #4, #11, #13 and #18, and #4 blocked #23 and #24; `waiting_to_resume` did not see them, so no audit could act.
- An interrupted chat was only marked interrupted: Blue's customer message of 22:48 ("I don't think the development is moving forward…") had no answer 73 minutes later.

**Handoffs** (fix 2).
- `27369f9` turned every `send_dm(purpose="handoff")` to someone who did not own an open task into a new task, created with `duplicates=False`.
- 21 of GPT's 50 tasks were handoffs and 20 of its 37 open tasks; they made 12 of Riley's To-do tasks, 5 of her 14 queued reviews and 3 of the stranded tasks.
- Ada sent Riley five handoffs about #15 (#28, #35, #38, #44, #48), none of which ever started.

**Review order and readiness** (fix 4).
- Riley took the lowest pending id first. Low ids that kept returning (#15 had 13 review runs, #16 and #17 7 each) starved the rest: #30 waited 81 minutes, #29 (a customer correction) 78, #19 74, #22 71, #20 (the customer's gallery) 52.
- `dependency_ready` opened a dependent only after a pass (or after 0160's escalation), blocking GPT #12, #21, #23 and #24 and Blue #14 and #15.

**Customer feedback** (fix 6).
- `/api/screen-feedback` made every comment a "Respond to customer feedback" task for Theo, who cannot write and was told to delegate.
- Blue's bug report on #19 at 21:37 became Theo's #20: 5 runs, 66 minutes, 48 file reads, no `delegate_feedback`, 4 of the runs killed by restarts. After 2 h 24 it had not reached Linus.

## Current code reality (at completion)

### 1. A restart is harmless
- **Revisions at load** (`Office._resume_revision_after_restart`, called from `open_project` for every task; `collaboration_policy.interrupted_revision_stage`): a revision saved in a stage a restart cuts continues by itself.
  - `discussing` → `queued`: the meeting is queued again and `tick` holds it when both are free.
  - `implementing` → `queued_implementation` with the `restart_note` in the owner's next request (the task was `ongoing` and goes back to To do as `c38bf24` does).
  - `queued_implementation` stays: the task stays dispatchable in To do.
  - `reviewing` stays, with a timeline entry; the review is pending again (as before).
- **Tasks parked by the old rule** resume on load: a task in Backlog with `error` "Revision discussion interrupted; move to To do to resume." (`RESTART_PARKED`), or whose revision is `stopped` with a last timeline entry starting "Interrupted by restart" (`RESTART_STOPPED`). It goes back to To do in the stage the revision had before that stop (a meeting queued again, an implementation queued, the restart note when it was implementing), with a room event: "#N … was parked in Backlog by an earlier office restart; a restart is not a reason to wait, so it resumes by itself: …". A `team_hold` keeps it parked; a stop by the customer ("Stopped by user") is not touched.
- **A message the restart cut off** (`Office._replay_interrupted_chats`, from `open_project` once runs are marked interrupted): a `chat` run marked interrupted ("Server stopped…", `SERVER_STOPPED`), not yet `replayed`, with no later chat run of the same teammate (the conversation did not go on) and not the kickoff (`project.kickoff_run_id`, which has its own retry), is read again.
  - Its first request (`trace[0]`, without the blocks the office appended for that run: `collaboration_policy.request_without_delivered` cuts at `MESSAGES WITH TEAMMATES`, `ANSWERS TO YOUR QUEUED QUESTIONS` and `NOTICES FOR YOUR PLANNING`) goes to the front of the teammate's `queued_messages` with `replay_of`, keeping its attachment ids.
  - The customer's conversation entry (the last `user` entry before the run) is marked *queued*; the messages that run had marked read (`delivered_dms`, `read_run`) are delivered again.
  - The run is marked `replayed` (once), and a room event says the message is read again. `_deliver_chats` starts it with `replay_of` on the new run.
- **The graceful stop** (`server.py`; `OfficeRooms.begin_drain`, `active_runs`, `settled`, `stop_now`; `Office.draining`).
  - SIGTERM or SIGINT (Ctrl-C) starts a drain thread; the HTTP server keeps answering.
  - `begin_drain` sets the shared `drain` record and posts a room event in each open room. `held()` includes `draining()`, so `tick` runs no recovery, audit, plan or rescue. The dispatch returns where a paused room returns. `_start` refuses every new run with `DRAIN_REFUSAL`, except a consultation asked by a run under way. `start_chat` queues the customer's message (persisted, read after the restart).
  - `server.drain(app, seconds)` waits until nothing is under way: no run queued or running, and no teammate walking a finished task to the board (`after.kind == 'board'`). It also stops at the deadline (`--drain-seconds` / `OFFICE_DRAIN_SECONDS`, default `DRAIN_SECONDS` = 90) or at a second signal (`drain['now']`).
  - `stop_now` then gives every run still under way a `drain_cut` trace entry and saves each room. The next start marks those runs interrupted and their work resumes (0320, above).
  - `main` stops the preview sites and exits with `os._exit(0)` without waiting for the cut runs' model calls. It prints how many runs were still under way. `main(argv, llm)` takes an injected model for tests.
  - Documented with the restart recipe in [configuration](../../configuration.md#stopping-and-restarting).

### 2. Handoffs are messages, except from Theo
- `Office._handoff`, in order:
  - **To the owner of an open task** (Backlog, To do, In progress, or a stopped task waiting to resume): added to its brief, as before (`handoff: 'brief'`; a stopped task is resumed).
  - **To Riley** about work she does not own, from anyone: never a task (`handoff: 'qa'`). The message is delivered for her next run, and the sender reads "Not a task: QA is automatic, so nobody hands work to Riley for review: <Riley is testing it now | its review is queued and Riley takes it in turn | Riley tests it when it moves to Review (it is <state> now)>. Your message reaches her with her next run." The room hears it.
  - **From anyone but Theo**: a message the recipient reads at their next run (the DM `delivered`, `handoff: 'message'`, recorded in the task's `handoffs` with `message: true`). The sender reads `HANDOFF_AS_MESSAGE`: "X does not own an open task for this; your message reaches them with their next run. Work for someone else is a task Theo creates." The room hears it.
  - **Theo's** handoff to a teammate without the task still creates it (`create_team_task`, `handoff: 'task'`): he plans.
- The texts that describe a handoff say so: the `send_dm` tool's `when_to_use` (240 characters at most), `TOOL_META`, the purpose refusal, `send_dm`'s docstring and Theo's audit prompt. `RULES_RESPONSIBILITY` (every teammate) adds: "QA is automatic: when your run ends the task moves to Review and Riley tests it, so never message Riley to ask for a review."

### 3. Review order and readiness
- **Riley's queue** (`Office.next_review`, used by `tick`; `collaboration_policy.review_order`): customer corrections first, then the longest wait, then the id.
  - A customer correction (`customer_correction`) is a task with a revision of the current `recovery_epoch` authored by the customer (`request_changes`, feedback from the prototype) or carrying delegated customer feedback (`feedback_task_id`), whose latest revision is not `ready` or `approved`. Riley's own change request is not one.
  - The wait is `review_requested_at` (`review_waiting_since`). `Office._stamp_review_requests`, at the start of every `tick`, stamps it when a task's review becomes pending, keeps it while the review is pending or running (a review queued again after a stop keeps its place), and clears it when the review ends or the task leaves Review. A room saved before this item is stamped at load from `modified`, which is when the task entered Review (checked on the GPT snapshot: `modified` equals the "moved to Review" event for all 15 pending reviews).
- **Riley's To-do still waits while any review is pending** (reviews first, unchanged). With handoffs no longer becoming her tasks, that queue is short.
- **Delivered under QA** (`Office.delivered_under_qa`, extending 0160 in `dependency_ready`): an internal application or document in Review, its QA `pending` or `running`, with its files on disk, is ready for the tasks that depend on it.
  - Its files on disk: `published_result` (a page, a program, a document's artifacts), or a file its runs wrote.
  - Not the architecture (agreed first, 0200), a design, customer work, an escalation, a feedback coordination or a peer review.
- **A failed verdict afterwards re-blocks nothing already started**. When `tick` starts a task while a dependency was ready only by delivery, it records `started_on_delivery[<id>] = {version, time}`. `Office._dependencies_ready` (the dispatch's check) counts such a dependency as ready from then on, so the dependent is not blocked again if it returns to To do. A task that had not started waits as before.
- **The failed verdict is reported**: `context_packets.status_digest` adds, for the run's task, "It depends on #N whose QA failed: <summary> Its owner revises it; check what your work takes from it." while that dependency's latest verdict (`review_history[-1]`) is `changes_requested` or `blocked` and it is not done (`qa_failed`). The line is in the part of the block that never gives way.

### 4. Customer feedback goes to the owner
- `POST /api/screen-feedback` calls `Office.screen_feedback(task_id, message, image, viewport, task_version)`. It checks the version and the PNG as before, saves the screenshot under `feedback/`, and adds the screenshot to the task's `input_paths`, so the owner's and Riley's runs get it as media. Then, by the state of the task:
  - **Review**: `request_changes(task_id, "<comment>\nScreenshot: feedback/….png\nViewport: {…}\nPreview: …", author='You')`, so the owner's revision cycle starts at once. The revision records `screenshot`, `viewport` and `source: 'prototype'`.
  - **Done (accepted)**: reopened to Review (`_update_task`) with a `reopened` record (time, delivery id, who had accepted it, version), then the same revision. The project's deliveries and accepted builds are kept.
  - **To do, In progress, Backlog**: appended to the brief ("Customer feedback (<time>): …") as a customer handoff (`handoffs[]` with `customer: true` and an id). A run under way reads it at its next turn (`Office._customer_news`, a `customer_feedback` trace entry, once per run). A stopped task waiting to resume is resumed.
  - **Cancelled**: a chat to Theo (queued if he is busy) with the cancellation reason and the screenshot path. He decides.
- Theo gets a notice and no conversation: `Office.notice` appends to `project.notices`, and `_read_messages` shows unread notices once at the start of his next run under `NOTICES FOR YOUR PLANNING (no reply is expected)`. The room gets a `feedback` event naming the owner.
- No "Respond to customer feedback" task is created any more. `feedback_for` tasks saved by older builds keep their path (`delegate_feedback`, `restore_feedback_customer_reviews`, the coordination prompt and media).
- The route returns `{task_id, owner, action, screenshot, note}`. `captureTableFeedback` (static/app.js) titles the panel "Tell <owner> what you would like changed", confirms "Sent to <owner>" with the note, and the button says the comment goes to the teammate who owns the work.

| Constant | Value | Meaning |
|---|---|---|
| `DRAIN_SECONDS` | 90 | default time the runs under way may finish when the office is stopped |
| `RESTART_STAGES` | discussing, queued_implementation, implementing, reviewing | revision stages a restart cuts |
| `RESTART_PARKED`, `RESTART_STOPPED` | the old rule's texts | how a task parked by an earlier build is recognised |

## Scope / Non-goals
- **In scope**: the audit's fixes 1, 2, 4 and 6, without removing the open-question hold (kept by the product owner).
- **Not done**:
  - The audit's operational advice to stop redeploying while rooms run. The drain makes a restart cheap; the recipe says to restart when the rooms are quiet.
  - The `write_allowed` exception the audit proposed as a mitigation for handoffs (a task after a refused write): the product owner's rule is that work for someone else is a task Theo creates.
  - Internal designs as inputs on delivery: the brief named applications and documents. GPT #12 and #21, which wait on Ada's design #10, still wait for its verdict.
  - Splitting customer feedback into module-scoped revisions: 0140.
  - UI for the drain beyond the room event, and for `notices`.
- `static/app.js` changed only in `captureTableFeedback`'s copy.

## Validation
- `tests/test_throughput.py` (16):
  - **Restart, at load**:
    - a meeting cut is queued again and meets;
    - an implementation cut stays in To do and its owner's request has the note, and a queued implementation stays;
    - QA cut runs again;
    - tasks parked by the old rule resume, each in its stage, with an event; a team hold and a customer's stop stay;
    - a customer message cut off is read again once: without the appended messages, shown queued, its messages delivered again, the replay run started and not repeated at the next load;
    - no replay when the conversation went on, nor for the kickoff.
  - **The graceful stop**:
    - in process with a slow model: the run under way finishes, Linus reaches the board, nothing new starts, `_start` is refused, a message is queued and saved;
    - a run still under way at the deadline is cut, saved as running with `drain_cut`, and resumes after the restart;
    - a real `server.main` subprocess with a slow fake model: SIGTERM, the run completes, the task reaches Review, exit code 0, "every run finished".
  - **Review order**:
    - the longest wait first (GPT's #30 before #16);
    - a customer's correction first, and Riley's own change request is not one;
    - the stamp kept while queued again and cleared after;
    - a saved room ordered by `modified`.
  - **Delivered under QA**:
    - ready while pending or running; not for customer work, a design, the architecture, nothing on disk or a failed QA;
    - a document;
    - a dependent starts on the delivery, is not re-blocked after a failed verdict while a fresh dependent waits, and its status says "whose QA failed".
  - **Notices**: read once, by Theo only.
- `tests/test_feedback_adversarial.py` (+5):
  - Review: a revision for Linus at once, with the screenshot in the revision and inputs, a notice for Theo, an event, no DM and no feedback task;
  - accepted: reopened, delivery kept;
  - under way: the brief, the version unchanged, the run reads it once at its next turn;
  - cancelled: a chat to Theo;
  - through the real HTTP route: a stale capture refused, the owner named, no feedback task.
- Updated:
  - `tests/test_dm_scope.py`: a handoff to someone without the task is a message read at their next run (no task, no conversation), and a handoff on reviewed work is a message too; Theo's handoff still creates the task and a follow-up; a handoff to Riley is never a task, from Linus, from Theo, on a task pending review or under way; her own task still takes a handoff into its brief.
  - `tests/test_duplicate_tasks.py`: the office's exemption from the duplicate guard is Theo's handoff now.
  - `tests/test_customer_answer.py`: the chat a restart cut off is queued again first, before the two queued messages.
- 41 mutations, each removing one guarded behaviour (an exact replacement in the source, run against the guarding test file), all red. Two survived the first run (an implementation's restart note after an old parking, the stamp kept while a review runs) and their tests were strengthened:
  - **Restart**: the old stop-and-park rule, parked tasks not resumed, a team hold ignored, an implementation losing its note, a meeting not queued again.
  - **Replay**: no replay, replayed at every load, the appended messages kept, replayed though the conversation went on, the kickoff replayed, delivered messages left read, the message not shown queued.
  - **Drain**: runs started while stopping, a chat started, dispatch going on, the board walk not awaited, no wait, no cut record, SIGTERM not handled.
  - **Handoffs**: tasks for everyone, QA handoffs as tasks, Theo's as messages.
  - **Review order**: lowest id first, no customer priority, the stamp lost while running, never cleared, a saved room not stamped from `modified`.
  - **Readiness**: delivery not an input, customer work opened, designs opened, nothing on disk enough, a failed verdict re-blocking, the failed verdict unsaid.
  - **Feedback**: the old Theo task through the route, accepted work not reopened, no screenshot for the owner, Theo not told, the run under way not told, cancelled work sent nowhere.
  - **Notices**: never read, read at every run.
- **Replayed** (`Office.open_project` on scratch copies of the audit's snapshots of the GPT and Blue rooms, with their working files copied read only from `projects/`; the live office and `projects/` untouched), against `main` at `f1e6825`:
  - **Restart**: GPT #4, #11, #13 and #18 stay in Backlog on `main`. On this branch all four are back in To do: #4 and #18 with their meeting queued again, #11 and #13 with their implementation queued.
  - **Replay**: Blue's 22:48 message to Theo is queued again (`replay_of` `2f6e8e7a`) and shown queued; on `main` nothing is queued.
  - **Handoffs**: GPT's 25 handoff messages made 21 tasks (4 went to briefs). Under the new rule they make 3, all Theo's: #7 for Mara, and #15 and #29 for Ada, the two the audit said carry real customer work. 12 are QA notes to Riley and 6 are messages. That is 18 open tasks fewer: GPT goes from 37 open tasks to 19, Riley's To-do loses 9 tasks and her review queue goes from 14 to 9. Blue's 2 handoff tasks make none: #21, Linus to Riley, is a QA note; #19, Ada's "two fixes in your files", is a message for Linus, the risk the audit named.
  - **Review order**: GPT's 15 pending reviews, lowest id first on `main` (#10, #16, #17, #19, …), become #30 (waiting since 22:40), #29, #19, #22, #34, #36, #20, #27, #40, #16, #43, #45, #41, #17, #10. Blue's go from #3, #4, #5, #19 to #19 first, waiting since 20:56: the customer's bug handoff.
  - **Readiness**: GPT #16, #17, #19, #22, #27 and #30 are delivered under QA. #24 now waits only for #4, which resumes at load, and #23 waits for #4 and #21. Blue #4 is delivered under QA, so #14 and #15 wait only for Ada's #8 and #9.
- **Full Python suite**: 560 tests (537 on `main` at `f1e6825`; 16 in `test_throughput.py`, 5 in `test_feedback_adversarial.py`, and the handoff test of `test_dm_scope.py` split into 3). All pass but the known `.office.tmp` race described in 0320: `test_room_close.py`'s `test_working_and_attention_counts` saves outside the office lock while its run saves, failed in one of the two full runs on the rebased branch (the other: 560 passed) and passes alone.
- **Browser**:
  - `tests/customer-dialogue-browser.mjs` passes. It uses the acceptance dialog's Request changes, which is `request_changes`, unchanged.
  - `tests/table-browser.mjs` was updated for "Sent to Linus" and a revision on #46 instead of a feedback task. It fails before reaching the feedback step, on `main` as on this branch ("See the result" never appears). So does `tests/feedback-version-tools-browser.mjs` (`#attention-chat`); its feedback assertion (no feedback task after a stale capture) still holds.
  - The feedback step itself was checked in Chrome against `tests/serve_fixture.py`: the button's title, "Tell Linus what you would like changed", "Sent to Linus" with the note, a revision by You with the screenshot, no feedback task, no page error.

## Completion report
- **Outcome**: the audit's fixes 1, 2, 4 and 6 as briefed, with these choices:
  - **Every handoff to Riley about work she does not own is a QA handoff, including Theo's.** QA is never planned work, and Theo plans Riley's real work with `create_task`. Recognising "ready for re-review" by its wording would be fragile, and all 12 of GPT's handoffs to Riley were review notices.
  - **A non-Theo handoff on work that is in Review is a message.** Before, it became a "Follow-up to #N" task. Review's own verdict or the customer's decision returns the work to its owner.
  - **A review queued again after a stop keeps its place**: the stamp lives while the review is pending or running. The task is still waiting for its first verdict. With 0320 a stop needs the task's own files to change.
  - **The `reviewing` stage stays `reviewing`** at load (a timeline entry, QA pending). A queued implementation that nothing interrupted is left as it is: no timeline noise.
  - **Customer feedback on a stopped task resumes it**, and **feedback on cancelled work goes to Theo as a chat**. The brief named only Review, done, To do and In progress.
  - **Theo's "DM-free notice" is a new `project.notices` list**, read once at the start of his next run. It is not a DM record, because the customer is not a teammate, and it needs no conversation.
  - **The drain exits with `os._exit(0)`** once every room is saved. Waiting for the interpreter to join the pool's threads would wait for the cut runs' model calls, minutes on a local model.
- **Found, not changed**: `_complete`'s review branch and the 0160 escalation still use `t['review']` dictionaries created in about 15 places, which is why `review_requested_at` is stamped by `tick` instead of at each place. A helper that makes a review pending would let the stamp be exact to the call.
- **Residual**:
  - UI owner (`static/`): show the drain in the header (the room event says it), `project.notices` in Theo's workstation Inputs, a `customer_feedback` trace entry in Session, and the `reopened` record on an accepted task.
  - Operator: use the restart recipe in `docs/configuration.md` instead of killing the server.
