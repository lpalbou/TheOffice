# Proposed: Give programs input files and keep their outputs

## Metadata
- Created: 2026-11-09
- Status: Proposed
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None

## Context
Customers try programs with **Run it** (0030): arguments and typed input only.

## Current code reality
`programs.run` reports produced files (path, size, small text files inline) and deletes the run copy; the customer cannot attach an input file to a run.

## Problem or opportunity
A data pipeline cannot be tried on the customer's own file, and its chart or CSV output cannot be downloaded.

## Proposed direction
Let **Run it** pick an attached or uploaded file as input, and keep the produced files of the latest customer run for download (bounded size, expired with the next run).

## Why it might matter
Pipelines, converters and generators are judged by their files, not their console output.

## Promotion criteria
Program deliverables that read or write files appear in real projects.

## Validation ideas
Browser test that runs a CSV-to-chart program on an uploaded file and downloads the chart.

## Non-goals
Persistent storage of every run.

## Guidance for future agents
Re-read the files named above before promoting; the code wins over this text.
