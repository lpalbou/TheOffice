# Planned: A content ledger from the brief's countables, and tables instead of hand-coded content

## Metadata
- Created: 2026-12-22
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: none specific; the quality path (quality_path.py) and the art station (art_station.py) are the pattern.
- ADR impact: None expected.

## Context
Aurora art 2 delivered two worlds with a borrowed boss and music; Lunar art 3 delivered 10 of 17 lines with the 24 mission types never reached. Breadth was planned only when a rule forced it (43cc7f5). The brief's countables (five worlds, sixteen enemy types, 24 mission types, three weapons at three levels) are known at intake and nobody keeps the count.

## Problem
The builder model invents what it cannot do well, and the office could not measure the result.

## What we want to do
At intake the office extracts countables from the brief (number + thing) into a ledger on the board; each item declares what it covers; the ledger shows asked vs built; the plan is refused once while a countable has no item after the slice. A `make_table` tool lets a builder fill N rows against a schema in one call (the model writes data, the self-check validates rows), so 24 missions are a table, not 24 hand-written units.

## Requirements
- Countables extracted by a small grammar (numbers, "at least", plurals) and shown to the manager for correction.
- The check reports countables found against asked, from the registry.
- Coverage asked once per plan, like findings and changes.

## Scope / Non-goals
The office provides the tool and the texts; it does not write the product's code for the builders.

## Dependencies and related tasks
0240 (image generation for visual design, superseded by the art station), the ear (browser-check.mjs `listen`), the quality path's check rows.

## Expected outcomes
The builder composes, animates, counts, measures and compares with a tool, and the check reports a number where it reported a sentence.

## Validation
Unit tests of the extractor on the week's briefs; a live room whose check reports 24 of 24 mission types.
