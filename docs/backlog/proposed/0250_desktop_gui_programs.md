# Proposed: Desktop window programs

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Programs run headless in the sandbox (0030); interactive terminals are planned (0120).

## Current code reality
`programs.py` captures standard output only; no display server or screen capture.

## Problem or opportunity
Programs that open desktop windows (Tk, Qt, pygame) cannot be tried or tested.

## Proposed direction
Run them against a virtual display inside the sandbox and stream frames to the office, with input forwarding; or restrict to screenshot-based QA.

## Why it might matter
Some customer requests are desktop apps or games.

## Promotion criteria
Real projects request desktop programs often enough to justify a display stack.

## Validation ideas
Prototype with a pygame window captured to frames on macOS and Linux.

## Non-goals
Native installers or packaging.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
