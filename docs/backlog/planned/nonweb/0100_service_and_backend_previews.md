# Planned: Service and backend previews

## Metadata
- Created: 2026-11-09
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: framework ADR-0014, ADR-0027
- ADR impact: None expected; lifecycle limits must be explicit and reported.

## Context
Web apps with a backend (an API, a database, server-rendered pages, WebSockets) cannot be previewed: `preview.py` serves static files only (POST returns 501), and `programs.py` runs a program to completion and stops it.

## Current code reality
- `programs.py` already builds the sandboxed copy, the interpreter PATH, the sandbox wrap and the process group kill.
- `preview.py` `PreviewSites` maps a site root to a loopback port and serves it with `PreviewHandler`; it has no notion of an upstream process.
- `publish_preview(entry, instructions)` accepts only an existing `.html` file.

## Problem
The team must not avoid backends because the office cannot host them.

## What we want to do
Let the owner declare a service (`start_command`, readiness path) for a task. The office starts it in the sandbox on an assigned port (`PORT` environment variable), waits for readiness, and serves the preview site as a reverse proxy to it, keeping per-site origin, the capture bridge injection and the CSP. QA and the customer use the same preview; the service restarts when the reviewed files change and stops when nobody uses it.

## Requirements
- Same sandbox and disposable-copy invariant as 0030; the service never writes into the project.
- Readiness and idle limits are explicit, labelled and visible (ADR-0027).
- HTTP methods, request bodies and streaming responses proxy correctly; WebSocket upgrades proxy.
- Service logs are available to the team as evidence and to the customer in plain language when it fails.

## Scope
Start, readiness, proxy, restart, stop; tools and UI to publish and view.

## Non-goals
Databases as separate managed services; external network access (0220).

## Dependencies and related tasks
0030 (process host), 0010 (per-site origins), 0110 (build before start).

## Expected outcomes
A Flask, FastAPI or Node server built by the team is previewed, QA-tested with `browser_test`, and accepted like a static site.

## Validation
Browser test with a small Python HTTP API plus page using fetch and a WebSocket; restart on file change; idle stop; failed start explained without technical asks.

## Progress checklist
- [ ] Process host for long-running sandboxed services
- [ ] Reverse proxy site with bridge injection and WebSocket support
- [ ] `publish_preview(start_command=...)` or a dedicated tool; UI and QA integration
- [ ] Tests (Python + browser), docs

## Guidance for the implementing agent
Re-read `programs.py` and `preview.py` first; reuse their invariants rather than adding a second sandbox path.
