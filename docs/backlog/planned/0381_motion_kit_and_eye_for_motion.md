# In progress: A motion kit the product includes, and an eye for motion in the browser tool

## Metadata
- Created: 2026-12-22
- Status: Built and adversarially reviewed (22 December); live-room validation pending: kits/motion.js, install_kit, the frames step and motion_summary are in; the sequence tool is the kit's Sequence class
- Completed: N/A

## ADR status
- Governing ADRs: none specific; the quality path (quality_path.py) and the art station (art_station.py) are the pattern.
- ADR impact: None expected.

## Context
Five verdicts of the delegate on Lunar · art 3 asked for an animated launch; the product changed scenes between steps with the telemetry at zero on the pad. Aurora's bosses and effects were drawn as stills. The builder invents animation code badly and nobody measured motion.

## Problem
The builder model invents what it cannot do well, and the office could not measure the result.

## What we want to do
A small runtime (`motion.js`, provided by the office under the product's `src/`) with sprite animation from the art station's atlases, tweens, parallax layers, particle presets (explosion, debris, shockwave, trail), screen shake, hit flash and slow motion; a `make_sequence` tool turning plates into timed phases with overlays (telemetry keyed to a timeline) for the Lunar kind of scene; and a `frames` step in browser_test that captures N frames over T ms and reports the share of pixels that changed per region, so "the rocket stays at the pad" is a number the check fails on.

## Requirements
- The runtime is dependency-free, under 20 KB, loaded from the product's own folder.
- The frames step reports change per region and the moments of change; a still scene reads 0.
- The check's user rows name motion where the brief asks for animation.

## Scope / Non-goals
The office provides the tool and the texts; it does not write the product's code for the builders.

## Dependencies and related tasks
0240 (image generation for visual design, superseded by the art station), the ear (browser-check.mjs `listen`), the quality path's check rows.

## Expected outcomes
The builder composes, animates, counts, measures and compares with a tool, and the check reports a number where it reported a sentence.

## Validation
Unit tests of the frames step on a page that animates and one that does not; a live room whose launch the delegate finds animated.
