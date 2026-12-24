# Proposed: Preserve fresh board context while improving prefix reuse

## Metadata
- Created: 2026-11-14
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADR: `docs/adr/0001_delivery_execution_and_recovery.md`
- ADR impact: context placement needs an explicit adoption decision after correctness and live comparison; selection/freshness/authority rules remain unchanged.

## Context and current code reality
Campaign0363 found low reported cache reuse in long, useful agent requests. At20:41:56UTC, F had597,248 cached input tokens among18,209,291 agent input (3.28%); G515,072 among8,787,132 (5.86%). Actual prompts never exceeded100k in these samples. The50k target is soft, not a defect threshold. These counts are not billing estimates.

`engine.Office._run` builds `system = policy + current role context` before the working conversation. `team_context.build_context` refreshes the board, contracts and evidence each call. Changed board fields therefore precede otherwise reusable working history. Frozen adjacent snapshots confirm early context changes; the relay also reported three large39–43k cache hits. Routing, retention and billing remain unknown. No causal savings percentage is established.

## Proposed direction
Compare the existing order with stable policy → unchanged working history → one temporary current-board/evidence data packet. Reuse the existing builder and full selected facts, retain source manifests, and never append duplicate board snapshots permanently to history. Explicit policy identifies the current structured state while qualifying historical execution evidence. Preserve tool-call/result adjacency and media attachment behavior; do not insert non-leading system messages that the compatibility adapter may rewrite.

## Alternatives and risk
Keeping current order avoids semantic risk but may limit reuse. Moving only volatile metadata within the current system packet is smaller but leaves history after changing state. A temporary tail packet offers more stable prefix potential, but can change attention, tool sequencing or media attachment targets. No new memory store, aggressive truncation or stale snapshot caching is proposed.

## Promotion and validation
First prove identical selected facts and authority through cold role replacement, changing handoffs, source/version qualifications, isolation, tool adjacency, media, pause/restart and context-budget tests. Then compare repeated matched workloads on one stable AIRelays/gpt-6-luna route, measuring actual cached/input/output tokens, latency, and independently exercised product behavior. Treat provider accounting and routing as possible confounds. Roll back on degraded state adherence. Adopt only if measured benefit justifies the added request-construction complexity.

## Dependencies and non-goals
Follows completed campaign0363 and existing evidence-driven execution0362. Does not change the model, input allowance, assignment authority, product criteria, or spending limits. No live implementation or inference was performed for this proposal.
