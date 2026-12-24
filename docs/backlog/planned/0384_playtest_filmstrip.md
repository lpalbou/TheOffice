# Planned: A filmstrip of a run for the delegate and the check

## Metadata
- Created: 2026-12-22
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: none specific; the quality path (quality_path.py) and the art station (art_station.py) are the pattern.
- ADR impact: None expected.

## Context
The delegate judges a build from a few frames of browser_test; pace and motion across time are not seen. The check's pace row counts seconds with nothing to do from a trace, not from sight.

## Problem
The builder model invents what it cannot do well, and the office could not measure the result.

## What we want to do
The browser tool's `play` step keeps every k-th frame and writes a filmstrip (a strip PNG or a short GIF) under .qa/, attached to the delegate's look and to the check as an image, so motion and pace are judged by sight across time.

## Requirements
- Bounded size (at most 24 frames, 1280 wide scaled to 320).
- Attached like render_file's pictures.

## Scope / Non-goals
The office provides the tool and the texts; it does not write the product's code for the builders.

## Dependencies and related tasks
0240 (image generation for visual design, superseded by the art station), the ear (browser-check.mjs `listen`), the quality path's check rows.

## Expected outcomes
The builder composes, animates, counts, measures and compares with a tool, and the check reports a number where it reported a sentence.

## Validation
A game room whose delegate cites the filmstrip in her verdict.
