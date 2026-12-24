# Planned: One write-policy hook in the runtime instead of five call sites in the tools

## Metadata
- Created: 2026-12-22
- Status: Planned (waits for AbstractRuntime's proposed item 1605)
- Completed: N/A

## ADR status
- Governing ADRs: none specific; collaboration_policy.py and delivery_process.py hold the policy today.
- ADR impact: None expected; the policy's content does not change, only where it is consulted.

## Context
Who may write what is decided before the write, not at delivery: every writing tool of a run calls the same two
functions before it touches the disk, `office.check_output_ownership(author, task, path)` (delivery_process.py:186: the
task's output paths, another open item's new file, a parallel workstream's files) and `write_allowed(agent, task, path)`
(collaboration_policy.py:916: who may write what by role and file kind). The call sites are in the tools themselves:
`write_file`, `edit_file`, `make_image`, `make_sound`, `install_kit` (engine.py). A sibling office refuses the same thing
at delivery and lost 65 turns of a writer on a file it could not revert; on 22 December both offices agreed the thin shape
is the write refused when made, and that it belongs in the framework, consulted once for every file write of a run.

The sibling filed it as AbstractRuntime's proposed item 1605 (`docs/backlog/proposed/1605_a_write_policy_consulted_before_any_file_write_of_a_run.md`,
commit `58777e1` in that repository): `register_write_policy(name, policy)` on the host side; a run names its policy in
`_runtime.write_policy` (an unknown name fails closed); the policy is consulted after the read-only mounts' refusal for
every WRITE-class call's written paths, in `integrations/abstractcore/workspace_scoped_tools.py` `rewrite_tool_arguments`,
the one point every file-tool call of a run passes; `policy(run, tool_name, WritePath) -> None | refusal text`, where
`WritePath` carries the given, resolved, real and relative spellings and `on_disk`, the spelling found case-folded in the
parent's listing; a refusal becomes the call's own error and the executor never runs. Stated residual: EXEC-class commands
write whatever the sandbox allows and no hook sees them; the delivery check stays the backstop in both offices.

## Plan
1. When 1605 is accepted and released, register one policy for the office that calls `check_output_ownership` and
   `write_allowed` from `WritePath.relative`, and refuses a path whose `on_disk` spelling differs from the given one with the
   text office.path uses today ("is spelled … in this project").
2. Remove the five call sites and `office.spelled`; keep `office.path`'s confinement (absolute, hidden, outside the project).
3. Tests: the hook's red-able tests from the runtime (a refused write returns the policy's text and the executor saw no call;
   an allowed one executes; `Server/api.md` against an on-disk `server/API.md`; an unregistered name fails closed), plus the
   office's own: an item run refused on a teammate's open file under any spelling (tests/test_tool_review.py keeps that case).

## Acceptance
- Every file write of a run passes the policy once, in the runtime, with the same refusals the five tools give today.
- `grep check_output_ownership engine.py` finds the registration and nothing else.
- The adversarial review's path cases (tests/test_tool_review.py) still pass through the hook.
