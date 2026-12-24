# Proposed: Faster program runs on large projects

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Each run copies the site into a disposable folder and hashes it before and after (0030).

## Current code reality
`programs._copy_tree` copies everything except saved snapshots, including dependency folders; builds re-run on every run; there is no progress or cancel while a run is in progress.

## Problem or opportunity
Large projects (dependency folders, media) make each run slow; long builds re-run for each customer click.

## Proposed direction
Copy-on-write clones where the filesystem supports them, a build cache keyed by the source manifest, and a streaming run endpoint with progress and cancel.

## Why it might matter
Keeps **Run it** responsive as projects grow.

## Promotion criteria
Runs routinely take more than a few seconds before the program starts.

## Validation ideas
Timing benchmark on a project with a dependency folder; cancel test.

## Non-goals
Changing the isolation guarantees of 0030.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
