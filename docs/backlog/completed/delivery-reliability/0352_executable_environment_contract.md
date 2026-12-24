# Completed: Executable environment contracts

## Metadata
- Created: 2026-11-14
- Status: Completed
- Completed: 2026-11-14

## ADR status
- Governing ADRs: [0001 Delivery execution and recovery](../../../adr/0001_delivery_execution_and_recovery.md)
- ADR impact: Adopted in ADR0001; diagnostics preserve the existing validation authority.

## Context and problem
Floor 3 read-only audit found real implementation progress obscured by stranded program reviews, repeated environment failures and inaccurate workflow feedback. User authorized fixes and up to three recovery retries.

## Current code reality
programs.py uses fresh HOME and permits Python/Node toolchains; published programs carry command/build/instructions but no explicit reproducibility contract or unchanged-infrastructure failure suppression.

## Scope and expected outcomes
Carry toolchain/setup/dependency metadata and actual entry identity through publishing and QA. Classify startup/environment versus product failures. Avoid rerunning unchanged deterministic infrastructure failures; retain isolation and safe credential handling.

## Non-goals
No live room edits, pause/resume, restarts or credential disclosure. No changes to endpoint concurrency limits. No implementation against obsolete backlog assumptions.

## Dependencies and related tasks
Related items: 0030, 0130, 0140, 0160, 0320; delivery-reliability track 0351–0355. Read docs/architecture.md and the current source before implementation.

## Validation
Actual sandbox smoke tests, isolated HOME/toolchain behavior, repeat failure/change/retry, legacy programs, no automatic installation or cross-room access.

## Progress
- [x] Current code and incident evidence inspected.
- [x] Implemented optional toolchain preflight, setup and lock-file contract in the disposable sandbox, with classified failures and bounded in-process suppression of unchanged infrastructure failures. Focused sandbox and legacy tests added.
- [x] Adversarial review, docs, completion evidence.

## Completion report

- Completed: 2026-11-14
- Original path: `docs/backlog/planned/delivery-reliability/0352_executable_environment_contract.md`
- Final path: `docs/backlog/completed/delivery-reliability/0352_executable_environment_contract.md`
- Outcome: Optional explicit setup/toolchain/lock contract runs in the same disposable sandbox. Deterministic startup failures are cached by project and input fingerprint; transient failures retry. First execution diagnostics are retained. Program checks bind to published declaration.
- Validation: tests/test_program_environment.py (6); tests/test_programs.py; network/isolation tests in the full suite. Initial full suite745passed with one diagram-gate failure. The failure exposed over-redaction of the public verdict word `pass` and a response-string compatibility change; both corrected, diagram+diagnostic focused suite20passed. Lifecycle group51passed; independent adversarial group11passed. See final validation note for later sweep.
- Adversarial findings addressed: cross-project/transient infrastructure cache, direct exit127 misclassification, stale program checks and recovery contracts, source reads that failed, scheduler hold divergence, credential redaction, stale recovery action hints.
- Documentation: docs/team-delivery.md, docs/deliverables.md, CHANGELOG.md and ADR0001; llms-full regenerated.
- Deployment: code/test completion only. Existing Office process intentionally remains running with its current code until separately authorized restart. No live room state changed.
- Residual: empirical throughput benefit is not yet measured; no claim the existing five products are complete. Forge image capability remains item0353; no silent modality downgrade.

## Final validation — 2026-11-14

The finished tree passed the complete Python suite: **751 tests and 125 subtests**, in 135.69 seconds. Two non-failing warnings remain: an existing socket fixture's shutdown thread and AbstractCore's `datetime.utcnow()` deprecation. Dashboard browser checks at two viewport sizes and the recovery-attention browser scenario passed. Independent adversarial checks passed (11 tests). The running Office server was not restarted and no live room state was changed.

## Live-state reinspection — 2026-11-14

Recounted Luna's saved traces: 48 `run_program` results, 47 with permission failures. A fresh isolated `cargo --version` probe reproduced the exact OS denial without executing any project or contacting a model. This exposed a missed case: Office's resource-limit shell fails to exec Cargo, but the initial classifier considered only declarations explicitly naming a shell. The initial stderr-based correction was rejected by an adversarial reproduction: a running application could spoof that text. The final `_execute` uses a fresh isolated Python resource-limit helper and a dedicated exec-status pipe, closed on successful exec. Only the helper can report launch failure through that descriptor; application exit 126/127 and spoofed stderr remain product results. Startup failure cannot pass by requesting expected exit 126. Relative executable metadata now resolves against the project for cache invalidation after permission repair.

After correction, the Cargo probe is infrastructure/run on its first attempt and cached on the identical second attempt. Added portable regressions for a non-executable entry, permission-repair cache invalidation, expected-exit handling, application exit 126 and spoofed launcher diagnostics. Program/environment checks passed (33 tests and three subtests) before the final isolated-helper startup flags; the final full suite validates the finished tree. Independent adversarial review found no confirmed blocker; failure before helper initialization remains an untested classification edge. No sandbox grants changed.

Residual project issue: room 304 still claims AbstractCore 0.4.5 and verified APIs in docs/architecture.md and docs/probes.md. Its saved program results contain zero mentions of 0.4.5, four of 2.31.1, and one of 2.35.1. An environment contract alone does not enforce truthful provenance in prose; Theo/Mara must reconcile those claims against recorded executable evidence. No project files were edited.

Adoption limit confirmed on saved Floor 3 state: 19 non-cancelled published program declarations, zero with the new environment field (301: 1; 302: 4; 303: 11; 304: 2; 305: 1). The implementation supports and validates contracts; it does not synthesize toolchains/setup/locks for existing projects. Owners must publish verified contracts during recovery or their next delivery. No live program declaration was rewritten.

Final reinspection validation: **753 tests and 125 subtests passed in 124.98 seconds** on the finished exec-status-pipe implementation. Same two non-failing warnings as the previous sweep (socket fixture shutdown and AbstractCore datetime deprecation). Independent adversarial review found no confirmed remaining blocker. Live room states were not changed; server not restarted.

## Deployment — 2026-11-14

User explicitly authorized redeployment. Gracefully stopped PID 53162 and started the validated working tree on port 8780 as PID 65191. Live `/api/state` exposes the dependency graph. All 23 rooms retained their pre-restart pause states; Floor 3 rooms 301–304 were already resumed, 305 stayed paused. Endpoint limits remain AIRelays 20, oMLX 3 and Forge Strata 2. Luna #3 and Terra #8 now have verification-recovery meetings. Five runs reached the old server shutdown deadline and were saved for continuation. Receipt: `/tmp/office-redeployment-receipt.json`.

## Post-deployment observation — 2026-11-14, 01:38–01:47 UTC

Luna recorded eight infrastructure-classified program results in the observation window: seven real failed launches, one suppressed cached retry. All targeted the same inaccessible Cargo executable, with changing application arguments and intervening source edits. The classification correction works in production; suppression is too narrow because the cache identity includes all source hashes and invocation arguments. No room adopted an environment contract during this window.

Follow-up P0: cache demonstrated pre-exec failures by resolved executable, permission/toolchain identity, project and sandbox policy, independently of unrelated code edits and application arguments; retain fuller identity for setup/build failures whose outcome depends on those inputs. Require a concrete environment repair and verified contract before repeating the blocked entry. Luna additionally used cargo run -- test/fmt/check, which forwards those words to its application rather than invoking Cargo test/build subcommands. Tool instructions must distinguish application arguments from build/preflight commands. No live contract or task was rewritten while monitoring.

## Eight-minute counterfactual cache replay — 2026-11-14

During 01:56:25–02:04:41 UTC, Luna returned five infrastructure failures (three real exec denials, two cached); Terra had one real exec denial. A room-scoped executable/policy gate warmed by the earlier recorded failures would suppress all four additional exec denials. This assumes executable metadata and sandbox policy did not change; it does not assume application args or unrelated source edits repair permission to exec that binary. Five controls preserve independent rooms, changed executable identity, changed policy, and non-launch failures. No observed successful checks were suppressed in replay.

The four recorded child-execution durations total approximately 3.19 seconds. Copy/setup overhead, LLM calls, total latency and eventual completion savings were not measured and must not be inferred from this. Returning cached diagnostics still permits agents to waste reasoning unless an explicit environment-repair workflow changes their behavior. No environment contract was automatically applied. Candidate rules were replayed in /tmp/office_candidate_replay.py; results in /tmp/office-candidate-replay-results.json, bounded by captured trace cursors rather than later live records.

## Follow-up resolution — 2026-11-14

The observation defects above are addressed in [0357](0357_launch_denial_reuse.md). Their reports supersede the earlier “candidate only / not fixed” status while retaining the observation history. Forge capability and measured throughput remain unresolved as explicitly recorded.
