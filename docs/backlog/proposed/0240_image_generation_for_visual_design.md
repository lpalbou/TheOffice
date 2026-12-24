# Proposed: Image generation for visual design

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Ada delivers vector, code-drawn or data-defined assets; the office has no raster image generation tool.

## Current code reality
`engine.py` tools contain no image generation; AbstractFramework has an image package (`abstractvision`).

## Problem or opportunity
Painted, photographic or textured art cannot be produced.

## Proposed direction
Add an opt-in tool backed by AbstractVision that writes generated images into the project, with prompts recorded as evidence.

## Why it might matter
Richer visual design for games, sites and presentations.

## Promotion criteria
A configured image model is available to the office; cost and licensing are understood.

## Validation ideas
Tool test with a fake generator; evidence recorded; files land under design/ or assets/.

## Non-goals
Replacing Ada's vector and code-drawn work.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
