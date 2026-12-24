# Non-web and server-side deliverables backlog track

## Status
Planned (0100–0120); related proposal 0250.

## Purpose
Not everything the team builds is a static web page. The office must let QA verify and the customer try any deliverable without the team shaping its code around the office. 0030 (completed) runs declared programs in the sandbox; this track covers what remains.

## Items
- `0100_service_and_backend_previews.md`: run a declared server in the sandbox and preview it as a site (APIs, WebSockets).
- `0110_web_build_steps.md`: run a declared web build and serve its output as the site.
- `0120_interactive_terminal_sessions.md`: live terminal for interactive text programs, for the customer and QA.

## Reading order
0110 and 0100 share the process host introduced by 0030 (`programs.py`); do 0100 first if backends appear in real projects, else 0110. 0120 is independent.

## Governing ADRs
Framework ADR-0014 and ADR-0027 (every process limit is explicit, labelled and reported).

## Scope
Hosting, verifying and trying deliverables that need a process.

## Non-goals
Public deployment or hosting outside the office machine; network access policy (0220).

## Notes for future agents
Every run happens in AbstractCore's OS sandbox from a disposable copy (`programs.py`); keep that invariant: a run never changes the files under review.
