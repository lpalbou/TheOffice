# Completed: Modular team work and per-site previews

## Metadata
- Created: 2026-11-09
- Status: Completed
- Completed: 2026-11-09 (commit ce5ec04)

## ADR status
- Governing ADRs: framework ADR-0014 (runtime timeout authority), ADR-0027 (timeout policy) — no output caps or silent limits
- ADR impact: None. The rule "the office adapts to the team's code, the team never shapes code to the preview" is recorded here and in `docs/deliverables.md`; promote to an office ADR if a future change needs to weigh against it.

## Context
An engineer turn on `qwen/qwen3.8-27b` (LM Studio, 118,016-token context) generated a single 81,047-token `write_file` call rewriting a whole game (`projects/r-type-forge-*/index.html`) and exhausted the context; LM Studio discarded the call. Root causes: the system prompt asked for "self-contained HTML/CSS/JS", the PM turned it into "ONE self-contained index.html", `write_file` was the only way to change a file, and the office preview could not run modular code (opaque-origin iframes blocked ES modules by CORS; CSP `connect-src 'none'`; one shared origin for all projects).

## Current code reality (at completion)
- `preview.py`: `PreviewSites` serves each site root on its own loopback port with remembered ports; `PreviewHandler` serves modules, SPA fallbacks, `/dossier/` for snapshots, the capture bridge restricted to office origins, refuses service workers.
- `engine.py`: guidance in the system prompt and ROLES; tools `edit_file`, `search_files`, ranged `read_file`; `write_file` refuses regenerating files over 24 KB and code files over 64 KB; `preview_url`, `preview_site_map`; approved designs snapshot the full tree (`_copy_site`).
- `browser-check.mjs`: QA scoped to the site origin plus HTTPS subresources.
- `server.py`: office refuses framing; tolerates a full cookie jar.

## Scope
Team guidance, file tools, preview hosting for static web code, QA runner alignment, UI iframe policy.

## Non-goals
Running servers, build steps or non-web programs (see 0030, 0100, 0110).

## Validation
- `tests/test_preview_sites.py`, `tests/test_engineering_tools.py`, `tests/test_office_isolation.py`; full Python suite 233 passed at completion.
- `tests/preview-sites-browser.mjs` (real Chrome, modular app in the office iframe); red-checked by reverting the iframe sandbox and the CSP.
- Browser suite: no new failures against the pre-change baseline (the 9 pre-existing failures are unrelated UI assertions).
- Two adversarial review rounds: 15 confirmed defects in round 1, re-verified in round 2.

## Completion report
- Outcome: modular web apps run unchanged in the office and in QA; the team is guided to modules and targeted edits.
- Residual items moved to proposed: 0210 (cookies shared across ports), 0220 (external network policy), 0230 (media range requests).
