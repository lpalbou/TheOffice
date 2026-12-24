# Recurrent: Post-completion follow-up triage

## Metadata
- Created: 2026-11-09
- Status: Recurrent
- Completed: N/A (runs repeatedly)

## Purpose
Preserve useful signals from completed work: residual risks, review findings not fixed, documentation gaps.

## Run conditions
Whenever an item moves to `completed/`.

## Scope
New `proposed/` or `planned/` items; links from the completion report.

## Checklist
- [ ] Read the completion report and any adversarial review findings.
- [ ] For each unfixed finding, create or update a proposed or planned item, or record why it is dropped.
- [ ] Update `overview.md`.

## Expected output
Follow-up items linked from the completed item.

## Non-goals
Reopening completed items.
