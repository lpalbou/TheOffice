# Planned: Web build steps

## Metadata
- Created: 2026-11-09
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: framework ADR-0014, ADR-0027
- ADR impact: None expected.

## Context
Web apps written with a bundler, TypeScript, JSX or bare npm imports need a build before a browser can run them. Today the team is told to use browser-native modules, and to report a needed build as an office limitation.

## Current code reality
- `programs.py` supports a `build_command` for programs only, run inside the disposable copy; build output is discarded with the copy.
- `PreviewSites` serves a directory as a site; it does not build.

## Problem
Teams should use normal web tooling when the problem calls for it.

## What we want to do
Let the owner declare a web build (`build_command`, output folder). The office runs it in the sandbox from a disposable copy, and serves the output folder as the preview site; accepted builds keep the built output.

## Requirements
- The build never writes into the project; output lives in an office-managed folder bound to the reviewed source manifest.
- Rebuild only when sources change; show build failures to the team as evidence.
- Dependency installation (`npm ci`) needs network access to the registry; decide it together with 0220.

## Scope / Non-goals
Static build output only; dev servers with hot reload belong to 0100.

## Dependencies and related tasks
0030, 0010, 0220.

## Expected outcomes
A Vite or TypeScript app built by the team is previewed and accepted like any static site.

## Validation
Browser test with a minimal TypeScript project and a build script; rebuild-on-change; failed build reported.

## Progress checklist
- [ ] Build declaration and storage of build output per manifest
- [ ] Preview and snapshot integration
- [ ] Tests and docs

## Guidance for the implementing agent
Keep the source/output split visible to QA: QA reviews sources and tests the built site.
