# Planned: A mechanical comparison of the product's frame with the agreed design plates

## Metadata
- Created: 2026-12-22
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: none specific; the quality path (quality_path.py) and the art station (art_station.py) are the pattern.
- ADR impact: None expected.

## Context
ART_CHECK asks Riley in words to compare one frame with the design's pictures; the comparison is a sentence. Builders drew vector stand-ins beside painted plates for days before the art-first item rule.

## Problem
The builder model invents what it cannot do well, and the office could not measure the result.

## What we want to do
A `compare` step (or a check-time pass) that matches the product's frame regions against the design plates under design/ with a perceptual hash and a colour histogram per region, reporting matched regions and the ones drawn differently; the check fails the art line when a plate the design agreed is absent from the product.

## Requirements
- Per region, tolerant of scale and placement.
- Reported as a number of matched regions, with the unmatched named.

## Scope / Non-goals
The office provides the tool and the texts; it does not write the product's code for the builders.

## Dependencies and related tasks
0240 (image generation for visual design, superseded by the art station), the ear (browser-check.mjs `listen`), the quality path's check rows.

## Expected outcomes
The builder composes, animates, counts, measures and compares with a tool, and the check reports a number where it reported a sentence.

## Validation
Unit tests with a plate and a frame that uses it; a room whose check reports the match count.
