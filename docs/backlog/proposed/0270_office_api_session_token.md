# Proposed: Session token for the office API

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Program runs and previews are isolated from the office API (0030 denies network to programs; previews are cross-origin and the office refuses framing).

## Current code reality
`server.py` accepts POSTs without an `Origin` header and has no authentication; it is bound to `127.0.0.1`.

## Problem or opportunity
Any other local process of the same user can drive the office API.

## Proposed direction
Issue a per-session token to the office page and require it on mutating requests (keeping tests and documented scripts working).

## Why it might matter
Defense in depth for a single-user local tool that runs generated code.

## Promotion criteria
The office is used on shared machines, or another local isolation gap appears.

## Validation ideas
API tests with and without the token; browser suite unchanged.

## Non-goals
Multi-user accounts.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
