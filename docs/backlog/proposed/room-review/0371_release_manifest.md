# Proposed: Keep generated caches out of accepted packages

## Metadata
- Created: 2026-12-12
- Status: Proposed
- Completed: N/A
- Suggested priority: P2

## Context and current code reality
Accepted builds contain incidental runtime files. Pocket `18-v14-95c75a88` lists nine `.pyc` entries in 32 files. `engine.py` `snapshot_build` calls `_copy_site` and `server.py` 164–178 walks the saved tree again when exporting.

See the [room review](../../../room-review/README.md) for reproduction context and evidence. Paths refer to the reviewed working tree or the named lab product.

## Proposed direction
Make packaging and archive selection consistent with an explicit release file list. Exclude reproducible interpreter caches by default, show the file inventory and detect missing or unexpected entries before download.

## Dependencies, non-goals and ADR status
Review `workfiles.py` and the 0352 executable contract. Keep required runtime assets, documentation, tests and deliberately shipped binaries. Preserve historical snapshots. Record any new durable manifest rule under ADR 0001.

## Promotion and validation
In temporary projects warm a Python cache, package twice and compare file sets and content hashes. Unpack into a clean directory, launch via README, run acceptance and compare the zip to the declared manifest. Include an intentionally packaged binary and a web asset.

Promote after confirming the behavior on the target revision and agreeing on the scope. Keep evidence with the eventual completion report.
