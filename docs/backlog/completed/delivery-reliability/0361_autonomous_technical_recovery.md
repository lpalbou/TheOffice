# 0361 — Autonomous technical recovery

Status: Completed
Created: 2026-11-14
Priority: P0
ADR: ../../../adr/0001_delivery_execution_and_recovery.md

## Problem and current code reality
The exhaustion policy in 0356 requires a customer restart and emits customer attention. This contradicts the customer's clarified boundary: the team owns all technical repairs; customer attention is for product/design decisions and finished results. Existing manage_task, revise_task and manager audits already provide the required coordination surface.

## Scope
Remove technical failures from attention, counters and notification rendering. Keep honest internal status. After bounded retries, Theo revises the existing task's repair plan and explicitly resumes it through manage_task; unchanged plans cannot reset the allowance. Preserve pause, cancellation, independent QA and saved work. Remove customer-question access from technical recovery runs and clarify the team-wide boundary. Migrate saved exhausted records without resuming paused rooms.

## Non-goals
No room/model/language exceptions, new scheduler, failure-specific workaround, automatic approval, unbounded identical retries or silent success.

## Validation
Lifecycle tests for manager-owned revised recovery, unchanged/reused plan rejection, reload, pause/cancellation, all-room attention consistency and valid product questions/results. Browser check that technical recovery remains on the dashboard without a customer attention prompt. Graceful deployment preserves user pause states and endpoint configuration.

## Implementation and validation

Removed exhausted tasks from customer attention and office-level attention counts. The frontend accepts only question/result notifications. Exhaustion remains visible as an internal dashboard blocker. Theo uses the existing revise_task/manage_task path: record a different repair plan with an owner and verification criteria, explicitly resume, archive the prior plan and preserve three automatic attempts per plan. Unchanged/reused plans and incidental title/version changes cannot reset the budget. Loading old exhausted records supplies their baseline plan and wakes the existing board audit; paused rooms stay paused. Technical diagnosis/audit/meeting/review runs cannot call ask_customer. Shared prompts and ADR0001 now state the customer boundary consistently.

Validation on the actual Office venv (AbstractCore 2.35.0): focused initial group 61 passed; final autonomy/delivery group 28 passed (including legacy To-do exhaustion), and browser internal-blocker/no-attention check passed. Full suite: 800 passed, 125 subtests, one pre-existing diagram test raced the worker's state transition. Corrected that test to acquire the existing state lock without changing assertions; its full Results group passed 8 tests. The full run retained the existing socket-fixture shutdown and utcnow warnings. Real AIRelays/gpt-6-luna controlled exhausted-task experiment: Theo autonomously revised and resumed the same task in six model turns; task count remained one, with zero customer questions/attention. Evidence: /tmp/office-autonomous-recovery-live.json and /tmp/office-autonomy-suite.txt. This proves the exercised recovery decision, not arbitrary project completion.

General limitation: the manager is responsible for the substance of a revised plan; structural comparison rejects identical/reused plans, but cannot prove a differently worded plan is technically better. Independent verification and delivery criteria remain authoritative. No room/model/language-specific rule was added.

Deployment: graceful restart in progress; pre-state receipt /tmp/office-autonomy-before.json records all 23 rooms (19 paused), endpoint capacities and credential hash. No customer room controls or source files were manually changed.

## Completion report

Completed: 2026-11-14. Implementation and required validation are complete; deployment verification is recorded below. Original path: docs/backlog/planned/delivery-reliability/0361_autonomous_technical_recovery.md. Final path: docs/backlog/completed/delivery-reliability/0361_autonomous_technical_recovery.md. The customer-only technical-recovery escalation is superseded; retries are bounded under team-owned repair plans.


Deployment verified: new server PID 82244 on port 8780 after graceful shutdown saved three unfinished runs. All 23 room pause/closed/archive states, endpoint capacities and credential-store hash are unchanged (19 rooms remain paused). Live Luna and Terra APIs now have no customer attention items for their exhausted tasks and identify Theo as owner of internal replanning. Receipt: /tmp/office-autonomy-deployment.json.
