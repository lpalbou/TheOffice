# Planned: A layout meter in the browser tool

## Metadata
- Created: 2026-12-22
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: none specific; the quality path (quality_path.py) and the art station (art_station.py) are the pattern.
- ADR impact: None expected.

## Context
The delegate repeated "the vehicle is comparatively small beside telemetry" for nine verdicts across two Lunar rooms; "controls unclipped at 1280×720" was not observed. Size and overlap were judged by eye from one frame.

## Problem
The builder model invents what it cannot do well, and the office could not measure the result.

## What we want to do
A `measure` step in browser_test returning the bounding boxes and screen share of named elements or regions at the agreed viewport (the hero object's share of the frame, text over image overlap, control sizes, clipped text), so the check and the delegate have numbers.

## Requirements
- Regions by selector or by a named plate drawn on a canvas (via the product's own __state when it exposes positions).
- Reported in the check's engineering rows when the brief names sizes.

## Scope / Non-goals
The office provides the tool and the texts; it does not write the product's code for the builders.

## Dependencies and related tasks
0240 (image generation for visual design, superseded by the art station), the ear (browser-check.mjs `listen`), the quality path's check rows.

## Expected outcomes
The builder composes, animates, counts, measures and compares with a tool, and the check reports a number where it reported a sentence.

## Validation
Unit tests on a fixed page; a Lunar room whose countdown reports the vehicle's share.
