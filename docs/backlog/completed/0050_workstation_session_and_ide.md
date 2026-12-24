# Completed: Workstation live session and IDE

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
The workstation had both **Live activity** and **Session**, largely redundant; Session lacked a live indicator and structure. Ranged file reads were shown renumbered from 1 and reformatted, so the displayed lines did not match what the agent read. The code workspace was a drop-down of files.

## Current code reality (at completion)
- `static/app.js`: tabs Session (default), role view, Deliverable, Browser QA; the former live activity renders as the **Now** block inside Session while a run is live.
- `static/session-renderer.js`: `groupTurns` (turns with indented tools; tool-only consecutive turns stay in one block because the trace has no boundary); read results keep their line numbers and formatting (`code-view.js` `start`/`raw`/`range`).
- IDE: `renderCodeWorkspace` (explorer with inputs, changed files and the file being written; viewer for code, Markdown, images, media, PDFs; follow mode); `/api/files` (`engine.file_index`).

## Validation
- `tests/workstation-ide-browser.mjs`, updated `tests/workstation-activity-browser.mjs`, `tests/session-tools-browser.mjs` (tools stay folded by default).
- Screenshots checked during development.

## Completion report
- Outcome: as requested. Residual: consecutive tool-only turns cannot be told apart from the saved trace; recording turn boundaries in the engine would allow exact grouping.
