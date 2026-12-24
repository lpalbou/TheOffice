# Recurrent: Backlog and ADR hygiene

## Metadata
- Created: 2026-11-09
- Status: Recurrent
- Completed: N/A (runs repeatedly)

## Purpose
Keep the backlog a truthful planning memory.

## Run conditions
After any item changes state, and at least before each merge of a feature branch.

## Scope
`docs/backlog/**`, links from `docs/status.md`.

## Checklist
- [ ] Every item file has a unique `NNNN_` prefix and no date in its name.
- [ ] `overview.md` counts and ledgers match the files.
- [ ] Links from `docs/status.md` and topic READMEs resolve.
- [ ] Planned items still match the code (`Current code reality`).
- [ ] Durable rules discovered in items are recorded as ADRs or explicitly not.

## Expected output
A corrected overview and, when needed, revised items.

## Non-goals
Implementing items.
