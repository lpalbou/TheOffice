# Completed: Technical problems stay inside the team

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09 (commit ce5ec04)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rule: the human is the customer/product owner and never handles the team's technical problems. Candidate for an office ADR if recovery policy grows.

## Context
A retry that exceeded the office's own input budget ("Context capacity check …") was not recognised as a context failure (the scheduler matched only LM Studio's "context size" wording), so the task parked after one attempt and surfaced to the customer as "The team has an issue to resolve", with Theo's hand raised and an error text telling the customer to change a setting in Connections. Clicking the banner only highlighted the room chat.

## Current code reality (at completion)
- `collaboration_policy.py`: `failure_kind()` (context, output, provider), `TECHNICAL_RECOVERY_ATTEMPTS = 3`, `customer_issue()` (plain-language what happened / what the team is doing; never asks the customer to act).
- `engine.py`: a failed dispatched retry records `failure_kind`; the scheduler re-runs Theo's diagnosis for technical failures up to the bound, with prompt guidance to change approach and consult Mara on repeats; the snapshot attaches `issue` to stalled tasks.
- `context_packets.py`: capacity errors speak to the team, not to customer settings.
- `static/app.js`, `static/project-status.js`: status banner, Theo's label and figure open "What's happening with your project"; Theo's hand is raised only for customer questions.

## Scope / Non-goals
Recovery bounding and customer explanation. Not: continuing a run in a fresh context before it fails (0130), structural feedback splitting (0200).

## Validation
- `tests/test_team_issues.py` (classification, bounded internal recovery, explanations without technical asks), `tests/state-lifecycle-browser.mjs` (explanation dialog, no raised hand, discussion button).
- Existing `tests/test_recovery.py` context-recovery semantics unchanged.

## Completion report
- Outcome: technical failures are retried inside the team with a changed approach; the customer sees an explanation, not a request.
- Follow-up: 0130 (continuation runs) addresses the cause of most context failures.
