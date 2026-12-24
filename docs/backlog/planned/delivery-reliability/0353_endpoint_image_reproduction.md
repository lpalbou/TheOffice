# Planned: Endpoint image capability and Forge reproduction

## Metadata
- Created: 2026-11-14
- Status: Planned
- Completed: N/A

## ADR status
- Governing ADRs: None identified after review
- ADR impact: Record delivery recovery and scheduling invariants in a shared ADR before closure; diagnostics/reproduction changes do not independently establish policy.

## Context and problem
Floor 3 read-only audit found real implementation progress obscured by stranded program reviews, repeated environment failures and inaccurate workflow feedback. User authorized fixes and up to three recovery retries.

## Current code reality
engine.py attaches render/media results without a verified vision path; four Forge saved runs failed after render_file with missing vision encoder. Forge may support images through a different routing path; investigate before downgrading.

## Scope and expected outcomes
Produce a minimal sanitized text/image request reproducer against the configured Forge endpoint and compare exact responses. Preserve intended image support, avoid silent downgrade and document actionable backend evidence. Add only justified Office-side handling with tests.

## Non-goals
No live room edits, pause/resume, restarts or credential disclosure. No changes to endpoint concurrency limits. No implementation against obsolete backlog assumptions.

## Dependencies and related tasks
Related items: 0030, 0130, 0140, 0160, 0320; delivery-reliability track 0351–0355. Read docs/architecture.md and the current source before implementation.

## Validation
Bounded live text/image probe with synthetic image and env-provided credentials; no project mutation; unit regression for any Office code change; runnable standalone reproducer.

## Progress
- [x] Current code and incident evidence inspected.
- [ ] Implementation/reproduction and focused tests.
- [ ] Adversarial review, docs, completion evidence.

### Reproduction progress (2026-11-14)
- Added `scripts/repro_endpoint_image.py`, a dependency-free raw OpenAI-compatible chat-completions comparison with a synthetic 1×1 PNG, environment-only credential and bounded sanitized output; `tests/test_repro_endpoint_image.py` checks request shapes, PNG checksums and error redaction. Run with `OFFICE_API_KEY=... python scripts/repro_endpoint_image.py --base-url http://HOST:PORT/v1 --model MODEL` (use a private credential injection mechanism).
- At 00:01:07 UTC, configured Forge Strata model `qwen3.8-flash-next-iq3_s` text request timed out after 45 seconds; at 00:01:52 UTC, the subsequent image request also timed out after 45 seconds. The initially sent PNG had an invalid IDAT checksum, discovered and corrected after the probe; consequently it is not valid image-capability evidence even apart from the timeout. No further live calls were made to the unresponsive endpoint.
- Historical missing-vision-encoder errors remain evidence of the earlier requests only. Current image capability and backend root cause remain unresolved; rerun the corrected script once the endpoint responds to text and capture the backend-side diagnostic. Preserve image attachment support until evidence supports a change.
- Validation: `python3 -m unittest discover -s tests -p test_repro_endpoint_image.py` passed (2 tests).
- Corrected bounded retry: at 00:03:49 UTC, `GET /models` returned HTTP 200 within the 10-second limit; at 00:03:57 UTC, text chat timed out after 20 seconds; at 00:04:17 UTC, chat with the corrected PNG timed out after 20 seconds. Endpoint metadata was reachable, but neither inference completed; capacity or backend load is a possibility, not established by these responses. This retry does not establish image capability or reproduce the historical encoder error.

### Final room reinspection — 2026-11-14
Saved Forge failures 6039a889, efac5a39, b97e163b and 237c4419 still contain HTTP 400 explicitly stating that the server started without the vision encoder. Four of five failed runs match that error. This confirms the historical diagnosis but not current capability. No new inference probe was sent during the room reinspection.
