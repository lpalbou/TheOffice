# Completed: Shared inference capacity; QA check-ins; the repeated-failure attractor

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09 (main)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept: the customer never handles technical problems; every limit is explicit and reported; no silent fallbacks; no output cap.

## Context
The R-Type room looked like a monologue: one agent at a time, no DMs, no meetings. The traces told a different story.

1. After the customer asked Theo to run the team in parallel, Theo created two module tasks and dispatched Linus and Mara at once. Within one second both runs, Riley's QA run and Theo's own chat failed with LM Studio's `Context size has been exceeded`, while each request was small (14k, 29k, 54k and 26k estimated tokens). Their sum exceeded the server's 118,016-token window: LM Studio (llama.cpp) serves its `parallel` slots out of **one** loaded context. Each failure then cost an internal recovery attempt, and the room re-serialised. In the morning the project was small enough for four runs to fit, which is why it "worked before".
2. Riley's QA run repeated the same rejected `browser_test` call fourteen times, sending the invented key `expected_value_is` while its own reasoning said "the key is `expected`" every turn. The feedback was correct and reached the model (verified: the tool schema reaches the provider intact; the error text is in the tool message). What kept the loop alive was the context itself: a dozen copies of the bad call outweighed one correction. Not an abstractcore defect.
3. No check-in fired: `RunWatch` only covered runs of kind `task`, so a reviewer could loop until its turn budget.

## Current code reality (at completion)
- **Shared context pool** (`inference_pool.py`, `engine._capacity`): LM Studio discovery records the loaded instance's `parallel` (`model_context.native_capacities` → `shared_slots` in the run configuration). For such servers every model call (owner turns and check-ins alike) reserves `ceil(estimate × 1.2) + output reserve` tokens of the window and waits while the sum held would exceed it or all slots are taken; a request alone may use the whole window. A waiting run shows **Waiting for model capacity** and records one `capacity_wait` trace entry naming who holds the window; a stopped run stops waiting. All rooms of one office share the pools. Servers that do not report parallel slots are not pooled. The office refreshes every connection's capacities in the background at start-up (`Office.refresh_capacities`), so the pool exists without a click.
- **Repeated-failure pruning** (`collaboration_policy.prune_repeated_failures`): after a tool batch with a failure, earlier assistant turns whose tool calls all failed with exactly the same error as a later turn are removed from the model's history (the trace keeps everything; a `history_pruned` entry marks it). The latest error and its correction are what the model sees.
- **Stray key named**: a `browser_test` assert without `expected` is rejected with the key the model actually sent (`assert requires expected (you sent expected_value_is: rename it to expected)`).
- **QA runs are watched**: `RunWatch` covers kinds `task` and `review`; a reviewer repeating a tool error gets Mara's check-in at the third repeat like an engineer.

## Scope / Non-goals
Scheduling against one local server; loop attractors from identical failures. Not: continuing a run in a fresh context before it fills (0130); splitting feedback into module revisions so parallel work is the norm (0140, 0200); a calibrated tokenizer (the 1.2 margin covers the ~15% under-estimate measured against the provider's `prompt_tokens`).

## Validation
- `tests/test_inference_pool.py` (10): a request alone uses the whole window; the sum of concurrent requests stays inside it (the second waits and is told who holds it); slots bound concurrency; a stopped run stops waiting; discovery reads `parallel`; pruning keeps the latest copy of a repeated failure and keeps distinct errors; two owner runs on a pooled server both complete, the second with one `capacity_wait`.
- `tests/test_checkins.py`: a reviewer looping on `expected_value_is` gets Mara's technical check-in at the third repeat and each error names the stray key.
- Full Python suite: 296 passed.
