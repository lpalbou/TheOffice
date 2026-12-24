# Proposed: Seeking in audio and video previews

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
The preview server ignores HTTP Range requests.

## Current code reality
`preview.py` `PreviewHandler` inherits `SimpleHTTPRequestHandler`, which returns whole files.

## Problem or opportunity
Seeking in `<video>`/`<audio>` does not work in previews.

## Proposed direction
Support single byte ranges (206 responses) for static files.

## Why it might matter
Media-heavy apps and design presentations behave as on a normal host.

## Promotion criteria
A project ships audio or video.

## Validation ideas
HTTP test for 206 responses; browser test that seeks a video.

## Non-goals
Streaming or transcoding.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
