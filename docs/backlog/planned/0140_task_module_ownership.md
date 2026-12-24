# Planned: Tasks own their modules

## Metadata
- Created: 2026-11-09
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: Possibly one. If the rule "two concurrent tasks never own the same file" holds after implementation, record it as an ADR, because it constrains every future scheduling change.

## Context
Theo already writes in each task what it needs (`acceptance_criteria`) and what to read (`input_paths`), but not which files it may change. Two teammates working at the same time can edit the same module, and the later write silently replaces the earlier one. Implementation also piles up on Linus while Ada or Mara are free (since [0200](../completed/0200_parallel_work.md), a planning run of Theo's that leaves a teammate with nothing to start while another has a queue gets one more turn). Customer feedback with several unrelated asks becomes one revision for one owner (step 5 below, first proposed as 0200 and promoted into this plan as its feedback phase; the number now holds the completed parallel-work item). The manager check-ins recorded in 0070 let Theo redirect an owner's run once it has gone wrong. This item stops the most common reason a redirect is needed.

## Current code reality

**2026-11-14 re-audit:** Current working tree implements `output_paths` validation and write ownership in `delivery_process.py`/`engine.py`, plus explicit dependency validation. The original inventory below is historical, not the implementation starting point. Item0354 extends that graph; this broader ownership/feedback item retains its remaining acceptance work.

- `engine.py` `Office.create_task` (and the `create_task` tool Theo calls) accepts `acceptance_criteria` and `input_paths`, validated by `_task_strings(..., paths=True)`. There is no `owned_paths`. `update_task` edits `input_paths` the same way.
- In `Office.tick`, each free agent starts its next `todo` task once that task's dependencies are ready. One agent runs one task at a time, and different agents run at the same time. Nothing compares the files that two running tasks change.
- The system prompt asks Theo to "assign non-overlapping files to concurrent writers; serialize tasks that must edit the same artifact". That is guidance only: nothing checks it.
- `delegate_feedback` adds one revision to the original application task, for one owner, and merges further queued feedback into it.
- `collaboration_policy.py` holds collaboration rules that do not depend on HTTP or provider calls (`allowed_tools`, recovery rules). It is the natural home for the ownership rules.
- The UI already shows `owned_paths` when a task has them: an **Owns:** line on the task card and in the workstation (`static/task-brief.js` `ownedPaths`), and an **owned** badge on matching files in the IDE explorer (`ownsPath`). A task without `owned_paths` shows nothing. Covered by `tests/room-checkins-browser.mjs`.

## Problem
Concurrent tasks can overwrite each other's modules. One implementer gets a queue of independent work while others are idle. Multi-concern feedback arrives as one oversized revision.

## What we want to do
1. **Declare ownership.** `create_task` and `update_task` accept `owned_paths`: project-relative files, or folders ending in `/`, that the task creates or changes. Implementation tasks (`deliverable_type='application'`) must declare at least one. The owner and Riley see them in the task packet.
2. **Refuse overlapping owners.** Creating or updating a task fails if any of its owned paths overlaps an owned path of another *concurrent* task with a different owner. Paths overlap when they are the same file, or one is inside the other's folder. Two tasks are concurrent unless one depends on the other (directly or transitively) or one of them is done or cancelled. The error names the conflicting task and path, so Theo can either add a dependency (serialize the work) or re-scope it.
3. **Guard writes.** `write_file` and `edit_file` refuse a path owned by another concurrent task, and the error names that task. Writes to paths that no task owns stay allowed. Each refused write is recorded in the run trace.
4. **Spread implementation across free implementers.** Theo's planning context shows who is free, each teammate's queued tasks and the current ownership map. If Theo's planning or feedback run would leave two or more independent implementation tasks queued for one owner while another implementer with the right role is free (Ada for visual assets, Linus for code), the run gets one correction turn. In that turn Theo rebalances the tasks or records why they must stay with that owner. The justification appears in the trace and in the room.
5. **Split feedback by concern (first proposed as 0200).** `delegate_feedback` accepts an ordered list of steps. Each step has a concern, an owner, `owned_paths` and acceptance criteria. Steps become dependent revisions or tasks (for example sprites to Ada, game logic to Linus), each reviewed on its own. The customer still sees one coherent decision on the original task.

## Requirements
- `owned_paths` are validated like `input_paths`: relative, inside the project, with no `..`, backslash or empty segment.
- Overlap checks run under the office lock, in the same transaction as creating or updating the task. No race can create two concurrent owners of one path.
- A task without `owned_paths` (older projects, documents) keeps today's behaviour, and the UI shows no ownership for it.
- Error messages are written for Theo. They say what to do (add a dependency on #N, or narrow the paths), not only what failed.
- The customer never sees ownership conflicts. They stay inside the team.

## Scope / Non-goals
Scope: declaring ownership, refusing conflicts at task creation and at write time, rebalancing nudges for Theo, and feedback steps. Non-goals: file locking at the operating-system level, merging concurrent edits, ownership for read-only work, and changing what the customer approves.

## Dependencies and related tasks
- [0200](../completed/0200_parallel_work.md) (completed: dependency direction, the agreed architecture opening implementation, the parallel plan check and the idle-teammate audit; it records what remains of the feedback split it first proposed, step 5 here).
- 0070 (manager check-ins and echo suppression).
- [0130](0130_context_continuation_runs.md) (smaller owned scopes make continuations rarer).
- 0010 (modular work guidance this item enforces).

## Expected outcomes
Teammates working at the same time never overwrite each other's modules. Independent modules run in parallel across Linus and Ada. Multi-part feedback reaches the right specialists as small reviewed steps.

## Validation
- Engine tests: overlapping `owned_paths` on concurrent tasks is refused, and allowed once a dependency is added. Folder/file and nested-folder overlaps are detected. Prefix siblings such as `js/levels/` and `js/levelsX.js` are not treated as overlapping. A write into another concurrent task's owned path is refused and recorded.
- Engine test with a fake model: a planning run that queues independent work on one owner while Ada is free gets exactly one correction turn.
- Engine test: multi-concern feedback becomes ordered steps with distinct owners. QA runs per step, and the customer sees one decision.
- Browser: `tests/room-checkins-browser.mjs` (task card and IDE ownership display) stays green.

## Progress checklist
- [x] UI: Owns line on task cards and owned badges in the IDE (this branch)
- [ ] `owned_paths` on `create_task` / `update_task`, validation, task packet
- [ ] Concurrent-overlap refusal in `collaboration_policy.py`, called under the lock
- [ ] Write guard in `write_file` / `edit_file`
- [x] The rebalance correction turn (0200: the parallel plan check)
- [ ] Availability and ownership map in Theo's context
- [ ] Feedback steps in `delegate_feedback` (step 5, first proposed as 0200)
- [ ] Tests, and the ADR decision

## Guidance for the implementing agent
Keep the overlap rule a pure function of `(tasks, candidate)` in `collaboration_policy.py`, so it can be tested without an office. Reuse `_task_strings` for validation. Find dependency reachability through the existing dependency fields; do not add a second graph. Keep error text actionable for Theo. Re-read the files named above before starting: the code wins over this text.
