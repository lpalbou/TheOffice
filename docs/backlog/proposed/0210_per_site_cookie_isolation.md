# Proposed: Separate cookies per preview site

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Browsers scope cookies to the host, not the port, so every preview on `127.0.0.1` shares one cookie jar (the office tolerates a full jar; see 0010).

## Current code reality
`preview.py` serves sites on `127.0.0.1:<port>`; `server.py` raises the header line limit; README documents the shared jar.

## Problem or opportunity
A preview can read or overwrite cookies set by another project's preview.

## Proposed direction
Serve each site under its own host name, for example `<site>.localhost:<port>` (resolved to loopback by Chrome and Firefox), with a fallback for browsers that do not resolve `*.localhost`.

## Why it might matter
Full isolation between projects for apps that use cookies.

## Promotion criteria
An agent-built app relies on cookies, or a user reports cross-project interference; confirm Safari support first.

## Validation ideas
Browser test across two sites in Chrome, Firefox and Safari; capture bridge and QA still work.

## Non-goals
Changing the office UI host.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
