# In progress: A sound station: original music and effects made by the office, not invented in code

## Metadata
- Created: 2026-12-22
- Status: Built and adversarially reviewed (22 December); live-room validation pending: sound_station.py, make_sound, the texts and tests are in; a live room is the remaining validation
- Completed: N/A

## ADR status
- Governing ADRs: none specific; the quality path (quality_path.py) and the art station (art_station.py) are the pattern.
- ADR impact: None expected.

## Context
Both games delivered on 21 and 22 December had a brief asking for original music per stage and effects. The ear (browser-check.mjs `listen`) measured a single-band drone at the headquarters of the space-race game and silence at the title of the shooter. The builder model at low reasoning cannot compose; it writes an oscillator and calls it music.

## Problem
The builder model invents what it cannot do well, and the office could not measure the result.

## What we want to do
A `make_sound` tool (sound_station.py), held by Ada like `make_image`: music from a mood (scale, tempo, three layers) or an explicit score; effects from recipes (shot, hit, explosion, warning, pickup, boss_death, engine, countdown, ui, success, failure, thrust, alarm) with knobs; 16-bit WAV files under `assets/sound/` or `design/` with a JSON recipe beside them; a fingerprint computed as the ear measures it (RMS, silence, eight geometric bands) so two stages that must differ are seen to differ before the check; caps per room (240) and per task (design 12, item 8).

## Requirements
- Deterministic: the same recipe is the same bytes.
- Ada only; paths under assets/sound/ or design/; an item makes its own file.
- A clip whose fingerprint is within 0.08 of another in the room is said in the result.
- The quality path texts: a thing the player hears is Ada's clip item first, the builder plays the file; the check compares the ear with the sidecars.

## Scope / Non-goals
The office provides the tool and the texts; it does not write the product's code for the builders.

## Dependencies and related tasks
0240 (image generation for visual design, superseded by the art station), the ear (browser-check.mjs `listen`), the quality path's check rows.

## Expected outcomes
The builder composes, animates, counts, measures and compares with a tool, and the check reports a number where it reported a sentence.

## Validation
tests/test_sound_station.py (synth, fingerprint, tool wiring, caps); a live room whose check's sound row reads "sound" rather than "weak" with distinct fingerprints per stage.
