# Completed: Non-web program runs

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09 (branch dev/nonweb-and-room-ui, merged as one commit)

## ADR status
- Governing ADRs: framework ADR-0014, ADR-0027 (every limit explicit, labelled, reported)
- ADR impact: None. Invariant recorded here and in `programs.py`: a run never changes the files under review and never reaches the network or the office's credentials.

## Context
Not everything the team builds is a web page. QA could only test web previews (`finish_review` refused executable code without a preview) and the customer could only try web results.

## Current code reality (at completion)
- `programs.py`: `run()` copies the site (plus the project dossier for snapshots) into `<workspace>/.runs/<uuid>`, runs the declared argument vector in AbstractCore's OS sandbox with network denied (macOS profile rule; bwrap `--unshare-net`; other sandboxes refuse), a minimal environment (home inside the copy), read-only access to the office's Python and Node installations, `ulimit` CPU/file-size limits, bounded output capture, a sweep of leftover processes, optional build step, expected exit code and output; reports produced files. `clear_stale_runs()` at project open.
- `engine.py`: `publish_program` (with `timeout_seconds`), `run_program` (QA and engineer; part of `WRITE_TOOLS`, so never Theo), QA pass rule (latest run passes, one passing run asserts output), program deliverables in presentations and deliveries, `run_customer_program` (live, presentation or delivery snapshot; plain errors plus a project event).
- `server.py`: `/api/program-run`, outside the office lock.
- `static/app.js`: **Run it** panels in task details, Theo's decision dialog (presented snapshot) and the accepted product.

## Scope / Non-goals
Batch programs (arguments, input, output, produced files). Not: services (0100), web builds (0110), interactive terminals (0120), desktop windows (0250), input/output file exchange (0260).

## Validation
- `tests/test_programs.py` (19 tests): arguments/input/produced files, confinement, no secrets and no network, home inside the copy, detached children, output cap, timeouts, expected exit codes, plain errors, QA gate, snapshot runs, acceptance, policy, migration.
- Manual check in the sandbox: `npm --version`, `npm run`, toolchain read-only.
- Adversarial review: round 3 found 10 defects (2 critical: environment and network exposure; tracked `.venv`/`node_modules` links). Round 4 verified the critical fixes (no credentials, network denied: a cross-project attack through `/api/program-run` now fails) and found one regression (the decision dialog no longer opened), the Linux bubblewrap kind mismatch, and output lost to a detached child; all three were fixed with regression tests (`customer-dialogue-browser.mjs`, `delivery-approval-browser.mjs`, `test_programs.py`).

## Completion report
- Outcome: programs are published, verified and tried with the same isolation for QA and the customer.
- Residual risks: a detached process that leaves the run folder can outlive the run (still sandboxed, without network, CPU-limited); program output reaches QA's model context (prompt-injection channel); copies include dependency folders (0280); package installation needs network (0110, 0220), so third-party packages must be vendored for now.
- By design: a program's own error output (for example a traceback) is shown to the customer as the product's behaviour; office problems (no sandbox, missing interpreter, failed build) are shown in plain words with the cause in project events.
- Follow-ups: 0260, 0270, 0280.
