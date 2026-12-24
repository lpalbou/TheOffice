# Proposed: Decide whether previews may contact external services

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Previews may connect only to their own origin (`connect-src 'self' blob: data:`); HTTPS libraries, fonts and media load via tags; QA mirrors that.

## Current code reality
`preview.py` `end_headers` CSP; `browser-check.mjs` route filter; README and `docs/deliverables.md` describe the policy.

## Problem or opportunity
Apps that call public APIs, or web builds that install packages (0110), cannot work.

## Proposed direction
Offer an explicit per-project setting (off by default) that allows HTTPS connections from previews and builds, shown to the customer in plain language.

## Why it might matter
Removes a constraint on what the team can build while keeping local data private by default.

## Promotion criteria
The operator decides the privacy default; a project needs an external API.

## Validation ideas
Browser test with the setting on and off; QA follows the same setting.

## Non-goals
Allowing plain-HTTP access to local network services.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
