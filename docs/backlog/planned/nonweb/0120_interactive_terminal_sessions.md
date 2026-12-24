# Planned: Interactive terminal sessions

## Metadata
- Created: 2026-11-09
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: framework ADR-0014, ADR-0027
- ADR impact: None expected.

## Context
**Run it** (0030) sends arguments and input up front and shows the result. Interactive text programs (menus, prompts, terminal games, REPLs) need a live session.

## Current code reality
- `programs.run()` uses pipes and `communicate()`; there is no pseudo-terminal or streaming.
- The UI shows a finished report (`programReport` in `static/app.js`).

## Problem
The customer cannot really try an interactive terminal program; QA cannot script key-by-key interaction.

## What we want to do
Run the program under a pseudo-terminal inside the sandbox and stream it to a terminal view in the office (for example xterm.js, bundled locally), with keyboard input, resize and stop. Give QA a declarative tool to send keys and assert on the screen text.

## Requirements
Same sandbox and disposable copy; explicit idle and total limits; one session per viewer; the session ends when the view closes.

## Scope / Non-goals
Terminal programs only; desktop windows are proposal 0250.

## Dependencies and related tasks
0030.

## Expected outcomes
A terminal game or menu-driven tool built by the team can be played in the office and tested by QA.

## Validation
Browser test that types into a small interactive Python program and reads its screen; stop and idle limits.

## Progress checklist
- [ ] PTY session host with streaming API
- [ ] Terminal view in the UI
- [ ] QA tool for key scripts and screen assertions
- [ ] Tests and docs

## Guidance for the implementing agent
Prefer a streaming endpoint over polling state; keep sessions out of the office lock.
