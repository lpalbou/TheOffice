# Completed: Every teammate knows the team, their role and where the project stands

## Metadata
- Created: 2026-11-11
- Status: Completed
- Completed: 2026-11-11 (dev/team-awareness)

## ADR status
- Governing ADRs: None identified after review
- ADR impact: None. Product rules kept:
  - Every automatic step is visible: a kept profile is a room event; the status block is recorded on the run's request entry and shown in the workstation's Inputs; a reply read mid-run is a `consultation_replies` trace entry.
  - Technical problems stay inside the team.
  - No output cap on model calls.
  - No silent fallbacks: a roster entry without a scope fails loudly (`ROLE_SCOPES[name]`); a queued question that cannot be answered is reported to the asker.

## Context
The product owner made two requests.
- **(A)** "When starting a task, each agent should be able to read the status of the project (eg architecture, visuals, codes, scrum board), to understand how to better perform their work. They all have a responsibility to take a task and update it at the end of their work. And Theo is here also to update the board and ensure the information flow and orchestration between team members."
- **(B)** "Are all the agents aware of their team and their role? If not, that's a critical issue."

The collaboration audit of 2026-11-10 (live rooms at ca6dca0, read only) answered (B) with one critical finding and several gaps.

**Critical: stale role texts.** The Snake room's Theo ran with a 296-character profile and its Ada with a 92-character one. The Space Invader room's Ada ran with a 405-character one. All three are defaults from before this repository. Because they were missing from `role_history.PREVIOUS_PERSONALITIES`, the upgrade on load never applied.
- Theo had none of these rules: architecture first, parallel planning, deliverable types, board keeping, and "no separate QA task".
- Ada's text said "Implement design in real HTML and CSS files when asked", which contradicts her write scope.

**Gaps:**
- The roster passed to runs was `{name: role label}`: nobody was told who owns what.
- Theo was missing from the who-to-ask line.
- Theo-only and QA-only rules went to everyone.
- DM runs and consultations lacked the brief of their task.
- Consultations had no tools.
- A consultation to a busy teammate was refused: gpt refused 15 and ran 4.
- Theo's diagnosis consultations needed the global meeting space.
- Mara's profile never mentioned research, which many of her tasks are.

## Current code reality (at completion)

### Role texts always current (`role_history.py`, `Office.open_project`, `Office.set_agent`)
- **Earlier defaults are listed.** `PREVIOUS_PERSONALITIES` lists the three pre-repository texts read from the live rooms, with a comment naming each room, and the outgoing Theo and Mara texts of this change. A scan of every revision of `engine.py`/`server.py`/`app.py` in the repository found no other default missing.
- **Each profile records its default.** Every saved profile carries `personality_default_hash`, the 16-hex SHA-256 (`text_hash`) of the office default it was last reconciled with. A new room records it from `ROLES`, and `_save` persists it.
- **Reconciling on load.** `reconcile_profile(name, saved, saved_hash, default)` returns `(personality, hash, kept)`:
  - The saved text becomes the current default when it is absent, equal to the current default, listed in `PREVIOUS_PERSONALITIES`, or equal to the default it records (its hash equals `saved_hash`).
  - Otherwise it was customised and is kept, and `kept` is true when the recorded hash differs from the current default's. A room saved before 0330 records none, so it counts as differing.
  - The returned hash is always the current default's, so the next change of the default is noticed again.
- **The room is told once.** When a profile is kept, the room gets one `info` event from the Office: "Linus keeps a customised profile; the office default for Technical lead & engineer changed. To take the new default, empty the text in Linus’s profile."
- **Old role labels.** The legacy-label branch (`Team lead` and the like) still resets the label and the profile, and records the hash.
- **Emptying a profile.** `set_agent` with an empty or blank `personality` takes the office default and its hash.
- **New defaults:**
  - Mara's profile now starts: "Own the team's research and its architecture. For a research task, investigate what the team needs to know (prior art, techniques, libraries, data, platform constraints), cite your sources, keep evidence apart from opinion, and deliver the findings as a Markdown document under docs/ that ends with a recommendation the team can act on."
  - Theo's board sentence now reads: "Keep the board true to the work and the information flowing: every open task well described and in its right column, every teammate with work while work exists, each owner's end-of-run report (last_report on the task) read and acted on, and every question routed to the teammate who owns the answer; fix the board and nudge owners, never do their work."

### A roster that says who does what (`role_history.ROLE_SCOPES`, `context_packets.team_roster`)
- **The roster.** `project_packet(...)['team']` is a list of `{name, role, owns, ask_for}` for all five teammates. `role` is the live label. `owns` is one line: what they own, and when to ask them. `ask_for` completes the who-to-ask sentence. Theo's `owns` is "the brief, scope and priorities, the board and every exchange with the customer; ask him when a task is missing, unclear, blocked or needs a customer decision, or when work must be re-planned"; his `ask_for` is "scope, priorities, the customer and the board".
- **Who to ask.** `ask_line(exclude)` builds "Consult the teammate whose specialty matches a concrete question: visual design, art and assets with Ada, implementation and code modules with Linus, architecture, interfaces and research with Mara, verification and defects with Riley, scope, priorities, the customer and the board with Theo." The reader is left out of their own line.

### Rules by role (`context_packets.team_rules`, the `RULES_*` constants)
The system prompt is `You are <name>, <role>. <profile>\n` + `team_rules(name)` + `\nContext: ` + the context JSON. The texts moved verbatim from `engine.py`, with these exceptions:

| Paragraph | Who receives it |
|---|---|
| Real team, engineering practice, previews, programs, office limits (`RULES_WORK`) | everyone |
| Responsibilities (new, `RULES_RESPONSIBILITY`): take the task you own, end every task run with a report (done, published, left), ask a module's owner instead of editing their file | everyone |
| "Tell Theo when your task is unclear, blocked or needs re-planning" (new) | everyone but Theo |
| Planning (`Theo: split a large implementation…`) and `Theo uses ask_customer…` | Theo only |
| "For an implementation TASK, do the work directly…" | everyone but Theo |
| "If asked in CHAT to build something…" | everyone |
| browser_test syntax | everyone but Theo |
| Design comparison and "QA must independently verify the result…" | Riley only |
| Who to ask (`ask_line`), then "Do not route routine specialist questions through Theo." (not to Theo), then "Consult only when useful and respect file ownership." | everyone |
| Customer rules (technical decisions stay inside the team, audience, no debugging by the customer); "The team owns tooling and visual verification…" moved here from the browser paragraph | everyone |
| "Only Theo asks the customer (ask_customer)…" (new) | everyone but Theo |
| Dossier and attachments | everyone |

The rules now measure 4,065 characters for Theo, 5,130 for Ada, Linus and Mara, and 5,936 for Riley. Before this change everyone received the same ~6,500.

### PROJECT STATUS first (`context_packets.status_digest`, `Office._request_context`, `request_message`)
- **Which runs.** `STATUS_RUNS` = task, review, peer_review, dm, meeting, consultation. In `_start`, the run's request entry gets `project_status`. A dm or consultation entry also gets `task_brief`: `json.dumps(task_packet(topic, brief=True))` of the task the run is about (`_run_topic`: the run's task, the DM's task, or the meeting's). `request_message(entry)` sends the status, then `THE TASK THIS IS ABOUT (its brief): …`, then the request, separated by blank lines. The entry's `text` stays the request, so the workstation's request card and its `REVIEW task` parsing are unchanged; the workstation's **Inputs** shows a **Project status** card (and a **Task brief** card for a DM).
- **The block.** At most `STATUS_LIMIT` (1,200) characters, one line per subject, each at most `STATUS_LINE` (260):
  - `Architecture: agreed v2 by Linus, Ada, Riley · docs/architecture.md · 3 diagrams.`, or `… changed since the team agreed it; not agreed again yet`, `…, not agreed yet`, `not yet written; Mara's #N … is …`, `not yet (no architecture task)`.
  - `Visuals:` approved and proposal counts from the wall's designs (`design_state`), the first approved one's presentation, and the latest four files.
  - `Code:` top-level files and folders with sizes. It is one walk of the working folder (`iter_working_files`, `node_modules` pruned, sizes only, at most `STATUS_FILES` 2,000 files), plus the latest published preview and program with their tasks.
  - `Board:` tasks per column.
  - `Team now: working: Ada on #4; free: Theo, Mara.`
  - `Your open tasks:` up to five, with what each waits for.
  - `This run is about #N … (state, owner X); it depends on #A … (done), …`.
  - `Open customer question (Theo asked; the room waits for the answer): “…”.`
- **Over the bound.** The longest of the lines above the task line gives way first (down to `STATUS_SHORTEST`, 60). The line about this run's task and the question line never do.
- **A real request** (from `test_a_task_run_reads_the_project_status_first`, dispatched by the office's tick):

  ```text
  PROJECT STATUS (the office's summary when this run started; read the files and project_info for the details)
  Architecture: agreed v2 by Linus, Ada, Riley · docs/architecture.md · 3 diagrams.
  Visuals: 0 approved, 1 proposal · latest design/palette.svg.
  Code: index.html 46 B, design/ 1 file 6 B, docs/ 1 file 15 B, src/ 2 files 47 B · preview index.html (#3).
  Board: 1 in progress, 2 done.
  Team now: free: Theo, Ada, Mara, Riley.
  Your open tasks: #3 Game loop (in progress).
  This run is about #3 Game loop (in progress, owner Linus); it depends on #1 Architecture (done), #2 Palette (done).

  TASK: {"id": 3, "title": "Game loop", "owner": "Linus", "state": "ongoing", …, "acceptance_criteria": ["The snake moves"], …}. Produce the deliverable now. Read the project files, implement, validate, and publish_preview for HTML.
  ```

### Responsibilities and the board (`context_packets.run_report`, `board_findings`, `audit_findings_text`)
- **The report.** When a task or peer_review run completes (`REPORT_RUNS`), `_complete` records `t['last_report'] = {agent, time, text, run_id, kind, version}` from the run's final message.
- **The board audit hears two more things:**
  - "In progress with nobody working on it: #N title (owner, last run ended T | no run yet). Ask each owner where it stands (a question about the task), and fix the board with what you learn." This covers tasks in `ongoing` with no queued or running run, no owner walking them to the board or the bell, and no meeting about them.
  - "Reports older than their task (written for an earlier version, nobody on it now): #N (X reported on vA at T; the task is vB, state). Read the task (project_info) and make sure its owner knows what changed." This covers open tasks not in To do whose `last_report.version` differs from the task's version, with nobody on them.
- **When the audit runs.** The audit's triggers are unchanged.

### Consultations that work (`consult_specialist`, `Office._deliver_consultations`, `_consultation_news`, `_read_messages`)
- **A busy teammate.** A consultation to a busy teammate (a run, a walk, a visit, a meeting) is queued as a consultation DM with `status: waiting`, `queued: true` and `task_id`. The tool returns: "Ada is busy: your question is queued. Ada answers when free; the reply reaches your next turn or your next run as a message. Continue with the work that does not depend on it."
- **Delivery.** `tick` calls `_deliver_consultations()` after the customer-question hold. Each waiting question whose teammate is free (not busy, not visiting, not in a meeting) starts a consultation run, oldest first, with `queued_consultation: true`. That run is not chained to the asker's run (`_guard`). A question whose asking run was stopped by the customer is dropped (`failed`). A waiting question survives a restart.
- **The reply.** The reply is the usual delivered DM. The asker's next turn reads it in any task, review, peer_review, orchestration or audit run (`CONSULTATION_NEWS_RUNS`): "ANSWERS TO YOUR QUEUED QUESTIONS (advice; verify claims independently): - Ada replied to your question “…”: …". The reply is marked `read` and the turn records a `consultation_replies` trace entry. If the asker's run has ended, their next run's `_read_messages` shows it with the other messages.
- **A failure** is said once: "Mara could not answer your question “…” (error). Ask again if you still need it."
- **Tools and brief.** Every consultation has the read-only tools a DM has (`read_file`, `search_files`, `list_files`, `project_info`, `render_file`; `allowed_tools`) and the brief of its task. The request says: "When the answer depends on the project, look it up with your read-only tools … before answering."
- **The specialist's own messages wait.** A consultation run does not consume the specialist's inbox; those messages wait for their next work.
- **Theo's diagnosis.** In a diagnosis, Theo walks to the specialist's desk (`dm['place'] = 'desk'`), with no meeting record and no wait for the meeting space, then walks home.

## Scope / Non-goals
In scope: the role texts, the roster and the rules, the status block, reports, the audit prompt and consultations.

Not done:
- **The check-in call's roster.** The audit noted it has none. It is the run-watch owner's prompt and was left to them.
- **Architecture-review runs** (the agreement round's one-shot answers) keep their request: they read the architecture, and the status would only add length.
- **Customer chats** do not get the status block.
- **Persisting the status** in the run's saved state beyond the request entry.

## Validation
- **`tests/test_team_awareness.py` (12 tests):**
  - `test_rooms_saved_with_the_stale_defaults_upgrade_on_load`: the Snake room's Theo and Ada texts and the Space Invader room's Ada text, saved without a hash, upgrade with no notice.
  - `test_a_profile_equal_to_its_own_default_upgrades_and_a_customised_one_is_kept_with_one_notice`: a text no list remembers but whose hash matches upgrades; a customised profile is kept with the exact event, once across two loads; an emptied profile takes the default.
  - `test_mara_owns_research_and_theo_the_information_flow`
  - `test_the_roster_says_who_owns_what_and_every_prompt_carries_its_roles_rules`: real system prompts of all five teammates.
  - `test_a_task_run_reads_the_project_status_first`: the exact block of a tick-dispatched task.
  - `test_reviews_messages_meetings_and_consultations_read_it_too_and_conversations_get_their_tasks_brief`
  - `test_the_block_stays_bounded_and_keeps_this_runs_task_and_the_open_question`: 30 tasks, 80 files, four busy teammates, a long question, and a tighter bound.
  - `test_the_final_message_of_a_task_run_is_the_tasks_last_report`
  - `test_the_board_audit_hears_of_stale_reports_and_work_in_progress_without_a_run`
  - `test_a_busy_teammate_answers_when_free_and_the_reply_reaches_the_askers_next_turn`: Linus's run continues, Ada is freed, the tick delivers, Ada reads `design/palette.json`, and Linus's third turn reads the answer.
  - `test_a_reply_after_the_askers_run_reaches_their_next_run_and_a_failure_is_said_once`
  - `test_a_consultation_from_a_task_looks_at_the_files_to_answer`
- **Updated tests:**
  - `test_specialist_consultation.py`: a busy teammate is queued; consultations have read tools and the brief; Theo walks to the desk while another meeting holds the space, and back; a cancel during the walk cleans up.
  - `test_consultation_adversarial.py`: read-only tools with `render_file`; a rogue write is still refused.
  - `test_engineering_tools.py`: the consultation tool set; the guidance phrases are looked up in `engine.py` and `context_packets.py`.
  - `test_render_file.py`: `render_file` in consultations.
  - `test_dm_scope.py`: the DM request is the status, the brief, then the DM.
  - `test_parallel_plan.py` and `test_review_resilience.py`: `PREVIOUS_PERSONALITIES['Theo']` indices moved by one.
  - `test_engine.py` and `serve_fixture.py`: they find `TASK:`/`REVIEW task` after the status.
- **Mutations: 20, each red.** Each removed one behaviour:
  - the stale texts, the default hash, the kept notice;
  - the roster, Theo's rules to all, QA rules to all, Theo missing from the who-to-ask line;
  - the status block, the DM brief, the protected lines, the bound;
  - the last report, the audit findings;
  - queuing, the tick delivery, the turn injection, the failure notice, the consultation tools, the meeting-space requirement.
- **Live rooms, read only.** `reconcile_profile` applied to every saved profile of the eight rooms in `projects/` gives the current default for all 40, with no notice.
- **Workstation Inputs** in Chrome (routed static files, scratch script): the status card without its heading line and the DM's task-brief card show, and nothing shows for a run without them.
- **Browser:** `tests/workstation-activity-browser.mjs` and `tests/revision-browser.mjs` pass. `tests/browser.mjs` fails at its line 15 (the chat name after clicking Riley's label) on main 214abfe too, so it is not caused by this change.
- **Full Python suite:** 496 passed on main 214abfe with this change (the 12 tests of `test_team_awareness.py` are new; no test was removed). One earlier run hit a race in `test_board_audit.py`: the test calls `audit_board()` without the office lock while a finishing run saves. It passed six reruns and the next full runs.

## Completion report
- **Outcome:** as requested, with these choices to know.
  1. **No cache "per task version".** The block is computed at each run's start. Its only costs are one stat walk of the working folder and the wall's designs, which are already cached between polls. A cache keyed by task version would have given Riley's review the code listing from before Linus's run, because files change within one version.
  2. **The status sits beside the request, not inside it.** The model's first message starts with the block, but the run's request entry keeps the request in `text` and the block in `project_status`. The workstation's request card, its review parsing and every test reading `trace[0]['text']` keep working, and `request_message` rebuilds exactly what was sent.
  3. **A busy teammate's question uses a new DM status, `waiting`.** The office's DM dispatch picks `queued`, and keeping consultations out of that path needed no change to it.
  4. **Replies reach the asker's work runs** (task, review, peer review, diagnosis, audit), not chats or conversations. A reply arriving during another kind of run waits for their next one of these.
  5. **Every consultation gets the read-only tools.** The audit's split between "grounded" (Theo's diagnosis) and "ungrounded" consultations is gone. `grounded_consultation` now only marks Theo's walk to the desk.
  6. **One rule moved.** "The team owns tooling and visual verification; never ask the customer to verify rendering…" moved from the browser paragraph to the shared customer rules, so Theo, who talks to the customer, keeps it.
- **Residual:**
  - The check-in call still has no roster (left to its owner).
  - The live Snake and Space Invader rooms upgrade at their next load by the office, which was not done here (`projects/` untouched).
