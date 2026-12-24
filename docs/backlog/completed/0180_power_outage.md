# Completed: No power — the room goes dark when the inferencer is unreachable

## Metadata
- Created: 2026-11-10
- Status: Completed
- Completed: 2026-11-10 (main)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept: technical problems stay inside the team (the outage is explained, with two customer actions that are decisions, not debugging); every automatic step is a room event; no silent fallback (a slow or rejected request is never called an outage).

## Context
When the remote LM Studio box went off the network, every run that touched it failed with `[Errno 51] Network is unreachable`, each failure spent one of the three technical recovery attempts of its task, and within minutes two rooms were "on hold" with a dozen tasks parked in Backlog — all for a cable. The product owner asked for the office to notice: "simulate a room going dark, no electricity, with only a backup energy system showing a message explaining AI inferencers are unavailable and inviting to restart it or pick another endpoint. This should not happen on slowdowns or normal retries."

## Current code reality (at completion)
- **Detection** (`power.py`): an outage is a connection-level failure (`is_outage_error`: network unreachable, connection refused, no route, name resolution, connect timeout; never a read timeout, a 4xx/5xx, a rate limit or a refused tool) confirmed by a probe of `<base_url>/models` with the run's credential; a server that answers anything, even 401, is up. `Power` is shared by every room: one record per endpoint (status, since, error, probed_at, restored_at), probes every `PROBE_EVERY` (20 s) while down, waiters woken on the first answer.
- **Runs wait, they do not fail** (`engine._wait_for_power`): the generate loop hands a confirmed outage to the power module, the run's activity becomes "Waiting for the model service (no power)", a `outage_wait` trace entry is recorded, one `power` room event per outage explains it, and the same turn is retried when the endpoint answers (`outage_end`, "Power is back"). No recovery attempt is spent. A stopped run stops waiting. Board audits do not start while the room is dark.
- **State and actions**: `state.power = {dark, since, reason, endpoint:{name, base_url}, affected:[agents], probed_at, next_probe_in}` for the endpoints the room's agents use; `POST /api/power` (outside the office lock) probes them now and returns the state — the backup unit's **Restart the inferencer** button. **Pick another endpoint** opens Project model defaults.
- **Room**: lights out, screens off, a backup power unit with an amber lamp and its readout; lights come back when the endpoint answers (front end).

## Scope / Non-goals
Reachability of the model service. Not: a server that answers but misbehaves (that stays the provider-failure path with bounded recovery); per-agent endpoints on different servers are reported as one outage for the room (the first down endpoint).

## Validation
- `tests/test_power.py` (7): only connection failures are outages (slow, 429, 400, refused tool are not); a probe confirms the outage and its end; a server answering 401 is up; a stopped run stops waiting; an outage holds the run, darkens the room, posts the two power events, spends no recovery attempt and the run completes when power returns; the state carries the reason and the affected teammates while the run waits, no audit starts in the dark, the Restart probe ends it; slow or rejected requests never darken the room.
- Full Python suite: 402 passed.
