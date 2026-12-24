# Planned: Continue long runs in a fresh context

## Metadata
- Created: 2026-11-09
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: framework ADR-0027 (no silent truncation)
- ADR impact: None expected; continuation must be labelled in the run trace.

## Context
A task run keeps the whole conversation (tool calls and results) in its context. On a 118k-token local model, a retry that read and rewrote a large file 27 steps in a row exceeded the 101,632-token input budget and failed (`check_context` in `context_packets.py`). 0020 now retries such failures inside the team, but each retry starts over.

## Current code reality
- `engine.py` `_run` builds `history` per turn; `check_context` raises before a turn that would exceed the budget.
- Chat runs already switch to indexed recall when over capacity (`history_packet`); task runs do not.
- Files written so far persist on disk; the trace is saved.

## Problem
Long, legitimate work fails at the budget instead of continuing.

## What we want to do
When the next turn of a task run would exceed its input budget, end the run as "continued" and start a continuation run for the same agent and task with a fresh context: the task packet, a compact record of what was done (files changed, last validation and test results, the agent's own last summary), and indexed access to the full prior trace.

## Requirements
- Continuations are visible in the trace and bounded (for example three per task version).
- No content is silently dropped: the full trace stays retrievable (`project_info(run_id=…)`).
- QA and customer state are unchanged by a continuation.

## Scope / Non-goals
Task runs only; not compressing or summarising model output silently.

## Dependencies and related tasks
0020, 0010 (smaller files make continuations rarer).

## Expected outcomes
Large but well-structured work completes across several runs without surfacing a failure.

## Validation
Engine test with a fake model that fills the budget, verifying a continuation starts with the compact record and the trace index; bound respected.

## Progress checklist
- [ ] Budget check that ends a run as continued
- [ ] Continuation prompt with a compact work record
- [ ] Bounds, trace labels, tests

## Guidance for the implementing agent
Reuse `history_packet` and `task_packet`; keep the continuation record factual (files, results), not a model-written summary only.
