# Completed: Actionable Office tool errors

## Metadata
- Created: 2026-11-14
- Status: Completed
- Completed: 2026-11-14

## ADR status
- Governing ADRs: [0001 Delivery execution and recovery](../../../adr/0001_delivery_execution_and_recovery.md)
- ADR impact: Adopted in ADR0001; diagnostics preserve the existing validation authority.

## Context and problem
Floor 3 read-only audit found real implementation progress obscured by stranded program reviews, repeated environment failures and inaccurate workflow feedback. User authorized fixes and up to three recovery retries.

## Current code reality
AbstractCore tool execution can carry rich failures, but Office invokes functions directly and catches exceptions into ERROR plus str(exc) at engine.py around3660; generic hints omit eligible recovery actions.

## Scope and expected outcomes
Preserve useful diagnostic details while adding concise actual signatures, current state and valid next actions for Office-specific argument/precondition errors. No weakening validation or dumping credentials.

## Non-goals
No live room edits, pause/resume, restarts or credential disclosure. No changes to endpoint concurrency limits. No implementation against obsolete backlog assumptions.

## Dependencies and related tasks
Related items: 0030, 0130, 0140, 0160, 0320; delivery-reliability track 0351–0355. Read docs/architecture.md and the current source before implementation.

## Validation
Invalid argument/precondition/patch errors, trace preservation, sensitive-value redaction, exact eligible recovery actions, successful-call compatibility.

## Progress
- [x] Current code and incident evidence inspected.
- [x] Implementation and focused tests. Feedback formatter and four focused tests added; integration and end-to-end checks pending.
- [x] Adversarial review, docs, completion evidence.

## Completion report

- Completed: 2026-11-14
- Original path: `docs/backlog/planned/delivery-reliability/0355_actionable_tool_errors.md`
- Final path: `docs/backlog/completed/delivery-reliability/0355_actionable_tool_errors.md`
- Outcome: Office direct tool failures now retain diagnostics, actual signatures with masked defaults, safe runtime stack locations and current recovery action families. Secrets, URL credentials and echoed payloads are redacted without destroying public verdict vocabulary.
- Validation: tests/test_tool_feedback.py (6); tests/test_diagram_checks.py (14); combined focused run20passed. Initial full suite745passed with one diagram-gate failure. The failure exposed over-redaction of the public verdict word `pass` and a response-string compatibility change; both corrected, diagram+diagnostic focused suite20passed. Lifecycle group51passed; independent adversarial group11passed. See final validation note for later sweep.
- Adversarial findings addressed: cross-project/transient infrastructure cache, direct exit127 misclassification, stale program checks and recovery contracts, source reads that failed, scheduler hold divergence, credential redaction, stale recovery action hints.
- Documentation: docs/team-delivery.md, docs/deliverables.md, CHANGELOG.md and ADR0001; llms-full regenerated.
- Deployment: code/test completion only. Existing Office process intentionally remains running with its current code until separately authorized restart. No live room state changed.
- Residual: empirical throughput benefit is not yet measured; no claim the existing five products are complete. Forge image capability remains item0353; no silent modality downgrade.

## Final validation — 2026-11-14

The finished tree passed the complete Python suite: **751 tests and 125 subtests**, in 135.69 seconds. Two non-failing warnings remain: an existing socket fixture's shutdown thread and AbstractCore's `datetime.utcnow()` deprecation. Dashboard browser checks at two viewport sizes and the recovery-attention browser scenario passed. Independent adversarial checks passed (11 tests). The running Office server was not restarted and no live room state was changed.

## Deployment — 2026-11-14

User explicitly authorized redeployment. Gracefully stopped PID 53162 and started the validated working tree on port 8780 as PID 65191. Live `/api/state` exposes the dependency graph. All 23 rooms retained their pre-restart pause states; Floor 3 rooms 301–304 were already resumed, 305 stayed paused. Endpoint limits remain AIRelays 20, oMLX 3 and Forge Strata 2. Luna #3 and Terra #8 now have verification-recovery meetings. Five runs reached the old server shutdown deadline and were saved for continuation. Receipt: `/tmp/office-redeployment-receipt.json`.

## Post-deployment observation — 2026-11-14, 01:38–01:47 UTC

Nine project_info errors occurred across Luna (3), M5Max (4) and Sol (2). Examples: requesting dashboard field qa as a raw task field, and last_report on tasks without a completed report. The returned signature is accurate but does not explain field availability. Follow-up P1: return available fields and distinguish an absent optional record from an invalid selector; point qa requests to review. M5Max also repeated render_file(start_char=...) twice despite receiving the correct path/width/height signature. Better error text alone does not ensure self-correction. No running agent was redirected during monitoring.

## Eight-minute field-response simulation — 2026-11-14

Sol had eleven further project_info errors in the second window; Luna had one. A small isolated response prototype passes three controls: qa points to canonical review, absent known optional last_report returns not_available without invented evidence, and unknown fields remain invalid with available field names. Historical errors were replayed into those categories. This proves valid deterministic responses can replace opaque errors; it does not prove fewer LLM calls or agent compliance. M5Max's source-evidence guard also rejected a file not successfully read during its review, which is a valid guard to preserve.

## Follow-up resolution — 2026-11-14

The observation defects above are addressed in [0358](0358_task_record_guidance.md). Their reports supersede the earlier “candidate only / not fixed” status while retaining the observation history. Forge capability and measured throughput remain unresolved as explicitly recorded.
