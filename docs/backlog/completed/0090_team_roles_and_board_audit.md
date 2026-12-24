# Completed: Architecture ownership, role boundaries and Theo's board audit

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09 (main)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept: technical problems stay inside the team; the customer is never asked to run the team; every automatic behaviour is bounded and visible.

## Context
Observed in the R-Type room: Mara shipped specs but no architecture (zero diagrams of how the modules connect); Linus never consulted anyone before building (every consultation in the project was Theo's) and at one point designed sprite aesthetics himself, which is Ada's work; and the product owner had to ping Theo to notice that only one person was working. The board also drifted from reality (tasks in the wrong column, a task stalled with its owner idle) with nobody responsible for noticing.

## Current code reality (at completion)
- **Mara owns the architecture** (`engine.ROLES`): she writes and keeps `docs/architecture.md` current (module map, interfaces and contracts, data flow) with diagrams in fenced ```mermaid blocks, before and during implementation, so Linus builds against it and Riley tests against it. The workstation renders mermaid fences in documents (front-end change merged with this item, see CHANGELOG).
- **Linus consults before he builds** (`engine.ROLES`): before creating a module or changing how modules connect, he reads `docs/architecture.md` and consults Mara when it does not cover the change; he never designs visual assets himself and asks for an Ada task or consults Ada when assets are missing.
- **Theo's planning rules** (`engine.ROLES`): a multi-module build is preceded by Mara's architecture note that the implementation tasks cite; visual assets (sprites, illustrations, palettes, effects) are Ada's tasks, never the engineer's.
- **Board audit** (`engine.audit_board`, run kind `audit`, `collaboration_policy.BOARD_AUDIT_EVERY = 900 s`): from the office tick, at most once per interval and only while the project has open tasks, a teammate is idle, Theo is free and no stall diagnosis is running, Theo compares the board with the work happening: every open task well described and in its right column, every teammate with work. The audit's tools are the read tools plus `create_task`, `send_dm` and `consult_specialist` (`allowed_tools` for kind `audit`): it fixes the board and nudges owners, never does the work and never involves the customer (`ask_customer` excluded). The first audit is one interval after the room opens. Theo's note is posted in the room like any response.
- **Existing rooms upgrade**: the outgoing role texts are recorded in `role_history.PREVIOUS_PERSONALITIES`, so a saved profile that was never customised takes the new default on load.

## Scope / Non-goals
Role rules and a bounded board audit. Not: splitting revisions into module tasks by default (0140, 0200); a tokenised architecture check in QA (Riley tests against the architecture note by reading it, there is no automated gate).

## Validation
- `tests/test_board_audit.py` (3): an idle teammate with open work brings one audit per interval, naming the open tasks and the idle teammates; no audit without open work, without idle teammates, or while Theo is busy; the audit's tools fix the board (create_task, send_dm, consult_specialist, read tools) and exclude every write tool, `ask_customer` and `resolve_stall`; other agents get no tools in an audit.
- Full Python suite: 299 passed.
