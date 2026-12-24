# Completed: Code quality pass

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09 (branch dev/cleanup)

## ADR status
- Governing ADRs: framework ADR-0014, ADR-0027 (program-run limits stay explicit and reported; unchanged here)
- ADR impact: None. Invariants kept: QA verdicts, presentations and deliveries bind to one definition of the working files; a program run never outlives its copy through a leftover process in that copy.

## Context
After 0010–0050 the same rules were written several times: five copies of "which files are the project's working files" (engine snapshots, deliveries, QA bindings, the IDE listing, program runs), three spellings of the reserved folders, two failure classifiers for technical recovery, and the issue condition inlined in the snapshot. The per-second state poll counted as preview-site use, so listed sites never aged out, and `/api/files` waited on the office lock.

## Current code reality (at completion)
- `workfiles.py` (new): `iter_working_files(root, skip, prune)` and `manifest()`; `SNAPSHOT_DIRS`, `RESERVED_DIRS` (+ `dossier`), `DEPENDENCY_DIRS`. Regular, non-hidden files only; symlinks never followed or listed; `skip` is top-level only, `prune` any depth.
- `engine.py`: `source_manifest` (QA bindings, presentations, acceptance), `_copy_site`, `file_index` (`skip=SNAPSHOT_DIRS`, `prune=DEPENDENCY_DIRS`), `list_files` and project status use it; the write and publish guards use `RESERVED_DIRS`; `build_files` and the inline hash loops are gone. Snapshot copies hash the bytes they wrote. Manager resume after a context failure applies only to Theo's own diagnosis (`failure_kind(...)=='context'`, no dispatched `retry`/`retest` decision); dispatched work stays on the bounded `TECHNICAL_RECOVERY_ATTEMPTS` path. The snapshot carries `write_tools`.
- `collaboration_policy.py`: `has_issue(task)`.
- `preview.py`: `origin(root, touch=False)` for `preview_site_map()`; `PreviewServer.last_used` is set by every served request; eviction counts the later of the two and never stops the site being asked for.
- `programs.py`: `_copy_tree` returns the hashes of what it copied; the baseline is re-read after a build step, so build outputs are not reported as program output; the leftover-process sweep runs after every execution.
- `server.py`: `/api/files` is served outside the office lock; dead imports removed (`time`, `Office`, the `PreviewHandler` re-export).
- `docs/architecture.md` lists `workfiles.py`; `llms-full.txt` regenerated.
- Front end (`static/app.js`, owned separately): one `fileURL` resolver (longest site prefix) for previews and project files; the tools dialog reads `write_tools`; the IDE reports a file-list failure.

## Fixed during review of the pass
- `programs.run` had taken its baseline before the build step: build outputs were reported as produced files.
- `programs._execute` had made the sweep conditional on a held pipe: a daemon that closed its output outlived the run (contrary to 0030).
- `origin(..., touch=False)` could stop the very site it was returning.
- `tests/test_transitions.py` patched `shutil.copy2`, which snapshots no longer call; the concurrent-write case now asserts the delivery error itself, not an earlier review failure.

## Validation
- `tests/test_workfiles.py` (8): hidden files, symlinks (file and folder, inside and outside), reserved top-level folders vs nested folders of the same name, pruned dependency folders, manifest hashes, the IDE / QA-binding / team-listing variants.
- `tests/test_preview_sites.py` (+2): a site only listed by `preview_site_map()` becomes evictable after `idle_seconds` (stopped at the next real use over the cap); one that served a request or had a URL built is kept; the requested site is never the one stopped.
- `tests/test_team_issues.py` (+2): dispatched work failing with the office's "Context capacity check" (and the provider's wording) uses the bounded attempts and never the manager-resume path; a manager diagnosis that ran out of context resumes exactly once.
- `tests/test_programs.py` (+2): a detached daemon with closed output is stopped; build outputs are not reported.
- Each new test was checked red against the defect it guards (mutation run).
- Full Python suite: 268 passed.

## Completion report
- Outcome: one definition per rule. Residual: with more than `max_sites` listed sites, an idle listed site is stopped and restarted on its remembered port at the next state poll, so the cap is not enforced for sites the UI lists; `list_files` still includes dependency folders.
