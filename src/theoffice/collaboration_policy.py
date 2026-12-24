"""Collaboration rules independent of HTTP, provider calls, or room geometry."""
import json
import re
from theoffice.research_tools import RESEARCH_TOOLS
from theoffice.content_plan import INTERFACE_CRITERIA
# Tools that change the project or run code. Theo coordinates and never holds them;
# read-only phases (consultation, review, meetings) never receive them.
WRITE_TOOLS = frozenset({'write_file','edit_file','execute_command','publish_preview','publish_program','run_program','run_check','make_image','make_sound','install_kit'})
READ_TOOLS = frozenset({'project_info','task_experiments','read_file','list_files','search_files'}) | RESEARCH_TOOLS
# Looking at what a file renders to (render_file) is part of making and reviewing work: every
# teammate has it in task, review and peer-review runs, and to look something up when answering a DM
# or a consultation (0330); never in meetings, chats or coordination.
VIEW_TOOLS = frozenset({'render_file'})
VIEW_RUNS = ('task', 'review', 'peer_review')
# DMs are conversations, not work (0170). A DM gets one short run that may look things up but never
# changes, runs, publishes or delegates anything; asked for work, the recipient says what they will do
# in their task, and the office resumes that task. A reply is delivered, never answered again.
DM_TOOLS = READ_TOOLS | VIEW_TOOLS
DM_TURN_LIMIT = 6           # turns of one dm run (the run's own turn limit when that is lower)
DM_WORDS = 120
DM_PROMPT = (f'Answer in under {DM_WORDS} words. Do not do the work here. If requested work has an eligible owned task, '
             'explain its next step there. Otherwise state that Theo must assign it explicitly; do not promise unscheduled work.')
DM_ANSWER_EVERY = 600       # seconds: one answered DM per sender, recipient and task; later ones are delivered without a run
DM_THREAD = 4               # recent DMs with a teammate shown to a run that receives that teammate's messages
DM_RESUMES = 2              # times one task is resumed because a DM asked its owner to; then Theo's recovery decides
# Who talks to whom, and why (0170): communication leads to action. Every DM is about one task (task_id) and has a
# purpose: a question gets one answer, recorded on the task; a handoff to the owner of an open task becomes its brief,
# an unmatched worker handoff is a message and pending planning proposal; Theo must explicitly create or revise
# an assignment before handing work to its owner. QA remains automatic. An invite adds the teammate to the task's
# people and queues a meeting. A meeting is about a task too and ends
# with a recorded outcome: decisions, and action items that become tasks.
DM_PURPOSES = ('question', 'handoff', 'invite')
DM_NEEDS_TASK = ('A message must be about a task: give task_id, the task this message moves forward. Communication leads to action: '
                 'to get work done, create a task for it with create_task; to settle a quick question inside your own run, use consult_specialist.')
MEETING_ACTIONS = 3         # action items one meeting turns into tasks; more are reported, not created
# Board-audit nudges (0170): enforced in send_dm for audit runs, explained in the tool result.
AUDIT_NUDGES = 2            # DMs one audit may send
AUDIT_NUDGE_EVERY = 3600    # seconds: one audit nudge per teammate and task, or per teammate and text, in this window
AUDIT_NUDGE_SIMILAR = 0.8   # token Jaccard at or above which two audit nudges to one teammate are the same text
AUDIT_CAPACITY_QUIET = 300  # seconds: no audit while a run waited for model capacity this recently (the server is the bottleneck)
# Theo's board review that did not finish (a failed model call, an office restart) leaves the board unreviewed: the next
# pass reviews it again, at most AUDIT_RETRIES times for an unchanged board and not sooner than AUDIT_RETRY_DELAY seconds
# after the last try. Past that, the next board change starts a review (a review that keeps failing never loops).
AUDIT_RETRIES = 2
# A board review reconciles what changed and ends. Left to the general turn limit it became a permanent process: four in
# a row ran 50 turns (up to 133 record reads each), 49M tokens in one room, and a customer message waited behind one for
# nearly seven minutes. The next review starts by itself when the board changes, so a short one loses nothing.
AUDIT_TURNS = 16
# What a pass of an increment may leave untested. The owner submits when the work is built and QA verifies it: so QA has to.
# One increment with five criteria was passed in four steps with all five listed as "to verify later": nobody had tested
# it, and it would have surfaced at the final review. A pass that leaves more than half of the task's own criteria
# unverified is refused once, with what to do. Points about other tasks (FOLLOW-UP:) are not counted.
INCREMENT_UNVERIFIED = ('This pass would leave {gaps} points unverified on a task with {criteria} criteria: most of what the task promises would be '
                        'accepted untested and would only surface at the final review. Exercise its criteria now with browser_test or run_check '
                        '(the owner\'s verification_pending says what was not checked). Keep as a coverage gap only what no tool here can observe; '
                        'a point that belongs to another task starts with FOLLOW-UP: and is not counted. Then give the verdict again.')
# An owner who has built the result and keeps testing it. One integration was written in twenty seconds and then tested by
# its owner for 49 turns (15 browser tests, 15 "working" reports) until the turn limit, without ever being submitted: he was
# doing the reviewer's work first. After this many tool calls without changing a file, with a result published, the owner is
# told once, and once more later, to submit.
SUBMIT_NUDGE_CALLS = 8
SUBMIT_NUDGE = ('Your result is published and your last {calls} tool calls changed no file: you are testing, not building. If every criterion '
                'of this task is implemented, submit it now: report_progress(status="ready", summary=what is built and the one check you ran, '
                'next_step=..., verification_pending=[what you have not checked]). Riley tests each criterion independently; doing her review '
                'here first is how a run reaches its turn limit with nothing submitted. If something is not implemented yet, implement it.')
# Work chained behind one person. Application work reaches the product through its owner, one task at a time. A task
# can be prepared behind the one in work; a third in the same chain only waits while what it would integrate goes
# stale. One room queued ten integrations behind an eleventh that took five hours, with three teammates idle.
# Independent tasks are not counted: a plan may still lay out any number of them.
CHAIN_FULL = ('{owner} has #{first} open and #{second} waiting on it. A third task behind them would only wait, and what it '
              'integrates would go stale. Create it when #{first} has reached QA, or give this work to a teammate who is free: the author '
              'of a module integrates it, and Mara and Ada can own application tasks for the parts they built.')
AUDIT_WRAP_UP = ('This board review ends in two turns. Finish the decision in hand: one create_task, revise_task, manage_task or '
                 'update_dashboard. Do not read more records. The next review starts by itself when the board changes.')
AUDIT_CAPPED = 'Board review ended at its turn cap. What it decided is on the board; the next review starts when the board changes.'
AUDIT_YIELDED = 'Board review set aside for the customer\'s message; it resumes after the answer.'
AUDIT_RETRY_DELAY = 60
# A gateway that stops a request because the model called a tool it claims was not defined (it was):
# the run is told to use the other tools and the turn is retried, this many times per run.
REFUSED_TOOL = re.compile(r'did not define \(`?(\w+)`?\)')
REFUSED_TOOL_RETRIES = 2
# Technical failures are the team's to solve; the customer only hears what happened.
TECHNICAL_RECOVERY_ATTEMPTS = 3
DIAGNOSIS_RETRY_AFTER = 120   # seconds before a manager diagnosis that failed on the provider is tried again; also the wait before each rescue step (0320)
# Never strand a task (0320). A recovery stopped by something unrelated to the work (files of the task changed under the
# diagnosis, an office restart, a power outage) is not an attempt: it is restarted, at most RECOVERY_RESTARTS times per
# task version. A task whose recovery failed with no automatic path left is rescued by the office, once per task and
# recovery epoch: one fresh diagnosis, then a resume, then a visible `stuck` event.
RECOVERY_RESTARTS = 6
UNRELATED_CAUSES = ('sources', 'restart', 'power')
DIAGNOSIS_RESTARTED = 'Manager diagnosis interrupted by restart'
DIAGNOSIS_SOURCES = 'Project files changed during manager diagnosis'
# Manager check-ins (0070): the team notices an owner's run that stops converging.
CHECKIN_EVERY = 6           # legacy display/test interval; routine turns no longer trigger check-ins
BOARD_AUDIT_EVERY = 900     # seconds between Theo's board audits while a teammate is idle and work exists
NO_PROGRESS_TURNS = 3       # consecutive turns without progress that call for a check-in
SIMILAR_RESPONSE = 0.8      # token Jaccard above which a response repeats one of the previous ones
SIMILAR_WINDOW = 3          # how many previous responses it is compared with
SIMILAR_MIN_TOKENS = 8      # shorter responses ("Now I'll edit it.") are connective narration, not analysis
REPEATED_ERROR = 3          # the same tool error text this many times is a technical loop
MAX_DIRECTIONS = 2          # directions per run; the next stall without progress ends the run
DIRECTION_WORDS = 80        # requested length of a direction; a longer one is delivered whole and flagged
CONTEXT_PRESSURE = 0.75     # share of the input budget at which a check-in is technical (Mara answers)
ECHO_SIMILARITY = 0.9       # a room message this close to the agent's previous one in the run is not re-posted
CHECKIN_STOP = 'Stopped after repeated check-ins without progress'
# Owner progress (0320): looking things up is work too, for a while. A task run's new successful look-up (same name and
# arguments not made before in the run) is progress while the run is within its read budget: this many turns since its
# last file change, publication or passing check (since its start, for the first). Research and looking are most of a
# document's or a design's work, so their budget is longer.
READ_BUDGET_TURNS = 5
READ_BUDGET_ARTIFACT_TURNS = 10
LOOK_TOOLS = frozenset({'read_file', 'search_files', 'list_files', 'render_file', 'project_info', 'task_experiments', 'consult_specialist', 'send_dm'}) | RESEARCH_TOOLS
CHECKIN_CALLS = 10          # the latest tool calls a check-in shows the checker
# How each kind of deliverable is delivered (0320): the task's request ends with it, and a check-in says the same.
DELIVERY_RULE = {
    # Naming the inputs moved gpt-6.1-terra from 0/6 to 6/6 runs that look at the design before writing (prompt audit, E5).
    'application': ('Start from your input_paths: render_file each design file to see the screens and states you build '
                    '(read_file it for exact text, colours and sizes), and use the architecture in your context for your modules and interfaces. '
                    'Then implement in your output_paths, validate, and publish: publish_preview for a web page (HTML), '
                    'or publish_program for a program (a command-line tool, script or data pipeline).'),
    'design': ('Implement the assigned visual assets, styles or interface. Inspect visuals with render_file in their actual page; '
               'for styles or interface components, verify them in the integrated application when available. '
               'Publish an HTML presentation only when it helps the customer choose or use the design; reusable CSS need not have a separate specimen site. '
               'For static SVG pictures prefer img, provide a responsive viewBox, and verify they paint inside the presentation at narrow and wide sizes; a standalone image render is not enough.'),
    'document': ('Write the Markdown document (edit_file to change one that exists), render_file it to check how it reads, then end your turn '
                 'with report_progress(status=ready) when its criteria are met. QA reads the file itself: there is no publish step for a document.'),
}
# Architecture first (0150): the architecture is designed from the spec before implementation, agreed by
# the team in one bounded round, and implementation tasks wait for it.
ARCHITECTURE_PATH = 'docs/architecture.md'     # in the project workspace, never the office's own docs/
# A document too large for one file is split into parts (0160): the index above, then every Markdown file under this folder.
ARCHITECTURE_PARTS = 'docs/architecture/'
ARCHITECTURE_REVIEWERS = ('Linus', 'Ada', 'Riley')   # one short read-only run each; Mara then revises once
ARCHITECTURE_REVIEW_WORDS = 120
ARCHITECTURE_REVIEW_TOOLS = READ_TOOLS | VIEW_TOOLS
# Runs that plan the board; the kickoff is Theo's first chat run. Here an implementation task needs the architecture.
PLANNING_RUNS = ('chat', 'audit')
# What Mara's architecture document must contain: the architecture task's acceptance criteria, which Riley reviews.
ARCHITECTURE_CRITERIA = (
    'docs/architecture.md exists in the project workspace, and every diagram is a fenced ```mermaid block that renders (checked with render_file)',
    'A context diagram: the product, the people who use it, and every external system, file or data source it touches',
    'A module/component diagram with the interface and contract between every pair of connected modules; each interface is named with its inputs and outputs',
    'A sequence diagram for each of the one or two flows that carry the product',
    *INTERFACE_CRITERIA,   # the content interface, who builds what, the self-check (content_plan.py); a room from before: ARCHITECTURE_CRITERIA_LEGACY
    'The acceptance hooks QA will use: how Riley observes and checks each product acceptance criterion with her tools. For anything that runs in real time '
    '(a game, an animation, a simulation) this includes a QA-only mode that reads the product\'s state, steps the production logic deterministically (fixed tick, seed) '
    'and can start at any stage or screen: a criterion such as "the last boss can be beaten and the ending shows" is then checked in seconds with real key events, '
    'not by winning the whole game with a blind script',
)
OWNERSHIP_CRITERION = ('A module-ownership table: module → owner → files, split so the team builds in parallel: Linus owns the entry point, integration and core logic; '
                       'Ada owns the screens, styles and visual or sound assets she designs, including one design-token/asset module the code loads (for example src/theme.js or assets/tokens.json); '
                       'Mara owns a module of its own (for example persistence or content data) where the product has one')
# A room started before the content plan keeps the criteria it was started with.
ARCHITECTURE_CRITERIA_LEGACY = tuple(c for c in ARCHITECTURE_CRITERIA if c not in INTERFACE_CRITERIA)[:4] + (OWNERSHIP_CRITERION,) + tuple(c for c in ARCHITECTURE_CRITERIA if c not in INTERFACE_CRITERIA)[4:]
# Initialization: how a project starts. The customer's request reaches Theo, who records the spec. Mara's architecture
# and Ada's first design are both mandatory and written at the same time. The team then reads both in ONE review: each
# teammate says what blocks their work, each author revises once, and Theo signs off by creating the first tasks. The
# office refuses application tasks until that review is over. Every stage ends by itself: a first plan that stops is
# resumed once and the phase then goes on without it, so a parked task or a failed run never freezes the project.
INITIAL_DESIGN_WAIT = 2700      # seconds the team review waits for Ada's first design once the architecture is delivered
INITIALIZATION_QUIET = 120      # seconds with nothing running and nothing startable before the office moves the phase on
SIGNOFF_ATTEMPTS = 2            # runs Theo gets to sign off; after that his ordinary board review takes over
TEAM_REVIEW_WORDS = 150
TEAM_REVIEW_BLOCKING = 2        # blocking lines a reviewer may raise: the ones that matter most
TEAM_REVIEW_QUESTIONS = {
    'Linus': 'Can you build it? Check that the base can be built as one small complete product, that a teammate can add a unit of each kind as one new file through the content interface, and that the interface can express the two different units the document describes for each kind; name any dependency nobody has tried in this room.',
    'Riley': 'Can you check it? For each product acceptance criterion say how you will observe it with your tools; name any criterion that has no module, no screen or no acceptance hook, and any sentence of the customer brief that the content interface cannot express or that nothing in the document covers.',
    'Ada': 'Does the architecture carry your design? Every screen and state needs a module, an interface and its data; and the theme module of the base must give every unit what it needs to draw and sound like your design, since each unit carries its own look.',
    'Mara': 'Does the design fit your architecture? Every screen and state must map to a module and an interface the document names; say what the design assumes that the architecture does not provide.',
}
# After the sign-off only a change on the board wakes Theo. A review that ended with a message, a held task nobody
# resumes, a board with everything done and no final solution left the room idle with the request undelivered. When
# nothing runs and nothing can start for DELIVERY_QUIET seconds and the customer has no final solution, the office
# asks Theo to move the board (engine.keep_delivering), DELIVERY_REVIEWS times while no work starts in between; then it
# moves the board itself (resumes what is parked, at most DELIVERY_RESUMES times a task, commissions the final
# solution when nothing else is open); and when even that moves nothing it asks the customer how to go on.
# DELIVERY_QUIET is longer than the recovery timers (DIAGNOSIS_RETRY_AFTER, AUDIT_RETRY_DELAY): they act first.
DELIVERY_QUIET = 180
DELIVERY_REVIEWS = 2
DELIVERY_RESUMES = 2
# A task that keeps the team busy without ever being quiet is not caught by the quiet clock: when its owner runs and
# reviews since its last pass reach DELIVERY_EFFORT, the customer decides how to go on (and again every DELIVERY_EFFORT more).
DELIVERY_EFFORT = 12
# A run counts as effort in proportion to its turns, a full run from this many on. Counted one each, the short runs of a
# repair loop (an owner who reports "blocked on a teammate's file" in three turns, a review of five) used up the twelve in
# eleven minutes, and the customer was asked how to go on in a room that was converging.
DELIVERY_EFFORT_FULL_RUN = 8
DELIVERY_EFFORT_QUESTION = '#{id} “{title}” has taken {n} work and review runs without passing QA{last}. How should we go on?'
# The review of the final solution accumulates: the criteria verified on one build (the digest of its bound sources)
# carry over to the next review of that unchanged build. A final review that verifies new criteria and reproduces no
# defect is partial progress: the office queues the next review instead of sending the task back to its owner, at most
# FINAL_PARTIAL_REVIEWS times in a row on one build; past that the ordinary verdict rules apply.
FINAL_PARTIAL_REVIEWS = 4
DELIVERY_STALLED = ('DELIVERY STALLED. Nothing is running and nothing can start, and the customer has no final solution. '
                    'Change the board in this run so that work starts: resume a parked or held task with manage_task(action="resume") (revise_task first when its plan must change), '
                    'cancel or supersede what is obsolete, create the next small task for a product criterion no completed task covers yet, or, when every criterion is covered by completed work, '
                    'commission the final integrated application with create_task(delivery_scope="final", audience="customer", acceptance_criteria=<every product criterion>) for the owner of the integrated application. '
                    'A task held only for something no tool here can observe (how it sounds or feels, a real device, a real network condition) is resumed, not held: '
                    'with revise_task move that item out of its criteria into a customer check (QA names it to the customer under limits), then manage_task(action="resume"). '
                    'A message, a note or a dashboard update alone starts nothing: the team stays idle. ')
DELIVERY_RESUMED = ('The office resumed this task because the team was idle and it was parked ({why}). Its files are saved: read them, finish the smallest complete version of what the brief asks '
                    'and submit it with report_progress(status="ready"); say in remaining_gaps what you leave out.')
DELIVERY_FINAL = ('This is the final solution the customer receives: the application the team already built, complete. Run its real entry against every acceptance criterion below, '
                  'implement or repair in this task what is missing or broken, publish that same entry from this task, then submit it with report_progress(status="ready"). '
                  'Do not start a second application.')
DELIVERY_QUESTION = 'The team cannot move this project forward by itself: {why}. How should we go on?'
DELIVERY_CHOICES = ('Try again with a different approach', 'Deliver what works now', 'Drop what is blocked and finish the rest')

KICKOFF_PROMPT = (
    'Start or resume the product requested below. Inspect existing work and the shared dashboard; preserve completed work and avoid duplicates. '
    'A project starts with its initialization, in this order. '
    '(1) The spec. Think the request through as the product manager; with update_dashboard record the product objective and observable acceptance criteria: '
    'each one something QA can observe with its tools (browser_test on the published page, browser_test(origin="file") for a page opened from disk, run_program on a published program). '
    'What truly no tool can observe (a real device, the customer\'s own account) is a customer check: record it as a dashboard decision, never as an acceptance criterion; QA reports it under limits. '
    'Use ask_customer only for a question whose answer changes the plan, all such questions at once; the team waits for the answers. '
    '(2) The two first plans, both mandatory and written at the same time: create_task(owner="Mara", architecture=true, acceptance_criteria=[the product acceptance criteria], context="what she must know") '
    'and create_task(owner="Ada", deliverable_type="design", title="Design: <the product>", context="what she must know"). Neither depends on the other. '
    'When the product rests on a library, runtime or service nobody has tried in this room, first give Linus one feasibility probe: '
    'create_task(owner="Linus", deliverable_type="document", review_mode="handoff", title="Probe: <the dependency>"): one page with what he ran and what happened. '
    '(3) End this run once both plans are assigned. The office refuses application tasks for now. The team reads both plans, each teammate says what blocks their work, '
    'Mara and Ada revise once, and you are then asked to sign off and create the first tasks from the agreed architecture and design. '
    'After that the team works from the board by itself and you are woken at each result to decide what is next. '
    'Technical choices stay within the team; ask the customer only about genuine product choices.\n\n')
KICKOFF_WRAP_UP = ('Both first plans are assigned: Mara writes the architecture and Ada the design. End this run now with a two-sentence note for the customer: '
                   'what the team is doing first and when you will come back to them. Do not call tools; the office wakes you when the team has reviewed both plans.')
INITIALIZATION_GATE = ('The team has not signed the architecture and the design yet, so no application task can be planned: the first tasks are created from both when you sign off. '
                       'Until then Mara holds the architecture task and Ada the design task (create whichever is missing: owner="Mara" with architecture=true, owner="Ada" with deliverable_type="design"). '
                       'A dependency nobody has tried can be probed now: owner="Linus", deliverable_type="document", review_mode="handoff".')
SIGNOFF_REMINDER = ('The sign-off creates the first tasks, and this run created no application task. Create them now: the runnable skeleton for Linus first, '
                    'then the small tasks that can start from the agreed architecture and design. If nothing can be built yet, say exactly what is missing and who provides it.')
FIRST_PLAN_RESUMED = ('This first plan stopped before it was delivered, and the team review waits for it. Its files are saved: read them, finish the smallest complete version, '
                      'check that it renders, and call report_progress(status="ready"). Improvements come after the team has reviewed it.')


def review_points(text, only=None):
    """What a teammate's review asks for: {'architecture': [...], 'design': [...], 'risks': [...], 'none': bool}.
    A line starting BLOCKING is a change that must happen before work starts; `(architecture)` or `(design)` after the
    word says which plan, and a line that names neither goes to both (to `only` when the reviewer read one plan). An
    answer with no BLOCKING line that does not say NO BLOCKING OBJECTION is taken whole as one request to both plans:
    a reviewer who did not use the format still asked for something. At most TEAM_REVIEW_BLOCKING lines count."""
    text = str(text or '').strip()
    points = dict(architecture=[], design=[], risks=[], none=False)
    plans = (only,) if only else ('architecture', 'design')
    blocking = 0
    for raw in text.splitlines():
        line = re.sub(r'^[\s>*#\-\d.)]+', '', raw).strip().strip('*').strip()
        found = re.match(r'(?i)blocking\b\**\s*(?:\(?\s*(architecture|design)\s*\)?)?\s*\**\s*[:\-–]\s*(.+)', line)
        if found:
            if blocking >= TEAM_REVIEW_BLOCKING: continue
            blocking += 1
            for plan in ((found.group(1).lower(),) if found.group(1) else plans): points[plan].append(found.group(2).strip())
            continue
        risk = re.match(r'(?i)risk\b\**\s*[:\-–]\s*(.+)', line)
        if risk: points['risks'].append(risk.group(1).strip())
    if not blocking:
        if re.search(r'(?i)\bno\s+blocking\s+objections?\b', text) or not text: points['none'] = True
        else:
            for plan in plans: points[plan].append(text)
    if only:
        other = 'design' if only == 'architecture' else 'architecture'
        points[only] += points[other]; points[other] = []
        points[only] = list(dict.fromkeys(points[only]))
    return points


def initialization_stage(project, tasks):
    """Where a project is in its initialization, or None for a room started before it existed: 'specification' (a
    first plan is not assigned yet), 'planning' (Mara and Ada write), 'review' (the team reads both), 'signing' (the
    review is over and Theo creates the first tasks) or 'signed'."""
    record = (project or {}).get('initialization')
    if not record: return None
    if record.get('signed') or (record.get('signoff') or {}).get('status') == 'abandoned': return 'signed'
    if record.get('gate_opened'): return 'signing'
    if not record.get('architecture_task_id') or not record.get('design_task_id'): return 'specification'
    architecture = next((t for t in tasks if t['id'] == record['architecture_task_id']), None)
    return 'review' if ((architecture or {}).get('architecture_round') or {}).get('status') in ('reviewing', 'revising') else 'planning'


# Parallel work (0200). The teammates who hold planned work at the same time (Riley reviews every delivery by
# herself; Theo coordinates). A plan run of Theo's that leaves one of them with nothing to start while another has
# PARALLEL_QUEUE or more To do tasks (one teammate works through them one after another) gets one more turn.
PARALLEL_TEAM = ('Ada', 'Linus', 'Mara')
PARALLEL_QUEUE = 2
# What a design or a document never depends on: the implementation that will use it (it consumes the design).
CONSUMER_TYPES = ('design', 'document')
PARALLEL_PLAN_CHECK = ('PARALLEL PLAN CHECK: {names} {verb} capacity while {owner} has {queued} queued tasks. '
                       'Organize parallel workstreams so each specialist can contribute their perspective and expertise when they can. '
                       'Use real inputs and file ownership; research, design, implementation and verification all advance the complete product. '
                       'Keep useful work connected to the next usable milestone. Waiting is valid and needs no new task. If someone must wait, write '
                       '"nothing for <name> until #<task>": the board audit then leaves them be until that task is done or cancelled.')
CONSULTING_SECONDS = 8      # an agent who read the architecture or a design stays at the wall this long (the UI walks them there)
DESIGN_DIRS = ('design/', 'approved-designs/')
# What a task delivers decides how QA accepts it (0160): an application is used (played, clicked, run), a design is
# looked at (every delivered visual rendered; an HTML presentation opened), a document is read.
DELIVERABLE_TYPES = ('application', 'design', 'document')
VISUAL_SUFFIXES = ('.svg', '.png', '.jpg', '.jpeg', '.webp')
# Files a design delivery is made of besides its visuals: notes and specimens in Markdown, data-defined assets in JSON.
DESIGN_SUFFIXES = VISUAL_SUFFIXES + ('.md', '.markdown', '.json')
# Every diagram must render (0290). The office draws each ```mermaid fence with its own pipeline (check-diagrams.mjs:
# static/markdown.js and the vendored mermaid, as the wall draws it) when a file with one is written, before the
# architecture's agreement round starts and before a document or design passes review.
DIAGRAM_CHECK_TIMEOUT = 20  # seconds for one check (one Chrome launch for every diagram with no verdict yet); it draws until 5 s before
DIAGRAM_CHECK_TURNS = 2     # times one run on the architecture is told its diagrams do not render before it stops
DIAGRAM_RESULTS = 1024      # diagram results the office keeps (by checker and source), oldest dropped first
DIAGRAM_STOP = 'Stopped: the diagrams still do not render'
DIAGRAM_CHECK = ('DIAGRAM CHECK: {failures}. The agreement round and Riley\'s review wait until every diagram renders. '
                 'Fix each one now with edit_file (the write result reports the check again), then end your turn.')
MARKDOWN_SUFFIXES = ('.md', '.markdown')
ARTIFACT_DIRS = ('design/', 'docs/')
# One task per piece of work (0290). A task Theo or a teammate creates (create_task) is refused when it repeats an open
# task: the same title once normalised (any owner), a title of the same owner's open task sharing at least
# DUPLICATE_TITLE of its words (token Jaccard, TITLE_SMALL_WORDS aside), or a file the same owner's open task already
# produces (a design or document it wrote or published) named in its input_paths, title or context, unless it lists that
# task in dependencies.
DUPLICATE_TITLE = 0.6
TITLE_SMALL_WORDS = frozenset({'a', 'an', 'the', 'of', 'for', 'to', 'and', 'or', 'in', 'on', 'at', 'with', 'by', 'from', 'into', 'as'})
OPEN_STATES = ('backlog', 'todo', 'ongoing', 'review')
# A turn makes progress when it changes a file, publishes, or passes a check of the result.
PROGRESS_TOOLS = frozenset({'write_file', 'edit_file', 'publish_preview', 'publish_program'})
CHECK_TOOLS = frozenset({'browser_test', 'run_program'})
_TECHNICAL = (
    # A diagram the author could not make render in the run (0290). First: the stop quotes the diagrams' own text, which may
    # hold any word ("connection", "timeout") the other kinds look for.
    ('diagrams', (DIAGRAM_STOP.lower(),)),
    ('context', ('context capacity check', 'context size', 'context length', 'context window', 'maximum context', 'prefill memory guard', 'shared context budget')),
    ('output', ('#truncation', 'finish_reason=length', 'incomplete model turn', 'unparsed or incomplete tool call')),
    ('provider', ('timed out', 'timeout', 'api error', 'server error', 'connection', 'too many requests', 'unavailable', 'endpointunreachable')),
    # The run kept working without converging: its turn budget ran out, or check-ins did not help.
    ('stalled', ('turn budget reached', CHECKIN_STOP.lower())),
)
# Team-facing cause of each technical failure (recovery prompts and room messages).
# A task's own checkpoints. An owner who ends a turn with a saved "working" report is normally asked to go on in the same
# run. Once that run's conversation is exhausted this only sends it back to re-read what it lost: the run ends instead,
# and the task resumes in a fresh run from the checkpoint, without a board decision. (A check-in once told an owner to end
# the run for that reason; he did, the office continued the same run, and stopped it two minutes later for no progress.)
RELAY_AFTER_CONTINUATIONS = 3    # budget continuations in one run after which its conversation counts as exhausted
RELAY_CONTEXT_SHARE = .85        # or this share of the input budget used by its latest request
RELAY_LIMIT = 3                  # fresh runs in a row from a task's own checkpoints, per task version, before the board sees it
# A run stopped before submitting (turn limit, or check-ins without progress): the board decides, as before. At the
# second stop in a row it may no longer retry the task as it is: one task was retried five times with ever more precise
# instructions and stopped five times; cut to one reviewable step, it passed QA in fourteen minutes.
STOPS_BEFORE_NARROWING = 2
RELAY_NOTE = ('This run continues your own checkpoint in a fresh conversation ({why}). Your files are as you left them and your last '
              'report is in the task: take the next step it names. Do not re-read what you already know or repeat what is done; '
              'submit for QA as soon as this task\'s own checks pass.')
NARROW_REQUIRED = ('#{id} stopped {count} times in a row before submitting ({causes}). It cannot be resumed as it is, however its brief is '
                   'reworded. Cut it: manage_task(action="narrow", step=...) in a board review, or resolve_stall(action="narrow", replacement=...) '
                   'in a diagnosis, with the single next step that can be finished and reviewed on its own (one file or one seam, and the check '
                   'that proves it). The office limits the task to that step and creates the task that carries the rest of its criteria. '
                   'Hold only for a reason outside the team. ')
NARROWED_BRIEF = ('\nNARROWED after {count} runs that stopped before submitting. Do only this step, then submit it for QA: {step}\n'
                  'What remains of the brief above is no longer part of this task: it is task #{successor}.\nReason: {rationale}')
NARROWED_SUCCESSOR = ('This task carries what remains of #{id}, which was cut to one step after {count} runs that stopped before submitting '
                      '(the step: {step}). It starts when #{id} is done. Its criteria are the original ones; the original brief follows.\n')

TECHNICAL_CAUSE = {'context': 'the request exceeded the model’s context or available memory budget', 'output': 'one model turn tried to produce too much at once',
                   'provider': 'the model service failed or timed out', 'stalled': 'the run kept working without converging (turn budget or repeated check-ins without progress)',
                   'diagrams': 'a diagram in the document does not render and the run could not fix it'}


def _recovery(task):
    """The task's live recovery record. A result delivered to QA after a technical stop is
    explained only while QA runs; once QA concludes, its own outcome explains the task. QA that
    could not finish (review_recovery, 0160) explains the current version until QA concludes."""
    retry = task.get('review_recovery') or {}
    if retry.get('task_version') == task.get('version') and (task.get('review') or {}).get('status') in ('pending', 'running', 'failed'):
        return retry
    rec = task.get('orchestration_recovery') or {}
    return {} if rec.get('status') == 'delivered' and (task.get('review') or {}).get('status') not in ('pending', 'running') else rec


def has_issue(task):
    """A task the customer should see an explanation for."""
    return task.get('state') not in ('done', 'cancelled') and bool(_recovery(task) or task.get('error') or task.get('team_hold')
                                                                or (task.get('review') or {}).get('status') in ('failed', 'blocked', 'changes_requested'))


def customer_issue(task):
    """Plain-language account of a stalled task for the customer: what happened and what
    the team is doing. It never asks the customer to act: technical problems stay inside
    the team, and genuine customer decisions arrive separately as Theo's questions."""
    if task.get('team_hold') and (task.get('verification_recovery') or {}).get('status')=='exhausted' and (task.get('verification_recovery') or {}).get('epoch')==task.get('recovery_epoch',0):
        return dict(what='Automatic recovery stopped after three attempts.',doing='Everything saved is kept. Theo must revise the repair plan with the team and resume the task. No customer action is needed.',kind='verification',attempts=TECHNICAL_RECOVERY_ATTEMPTS,max_attempts=TECHNICAL_RECOVERY_ATTEMPTS)
    rec = _recovery(task)
    title = task.get('title', 'this work')
    kind = rec.get('failure_kind') or failure_kind(rec.get('error') or task.get('error'))
    reason = rec.get('reason') or ('qa' if (task.get('review') or {}).get('status') in ('failed', 'blocked') else 'owner')
    subject = f'Testing of “{title}”' if reason == 'qa' else f'Work on “{title}”'
    if reason == 'dependency':
        what = f'Work on “{title}” is waiting for an earlier piece of work that is no longer available.'
    elif task.get('team_hold') and not rec:
        what = f'The team paused “{title}” to settle an internal technical question.'
    elif (task.get('review') or {}).get('status') == 'changes_requested' and not rec:
        what = f'Testing found problems in “{title}”.'
    elif kind == 'context':
        what = f'{subject} ran out of working memory before it finished: the session grew larger than the AI model can hold at once. Everything it saved is kept.'
    elif kind == 'output':
        what = f'{subject} tried to produce too much in a single step and was cut off. Nothing half-finished was applied.'
    elif kind == 'provider':
        what = f'The AI service the team uses stopped responding during {subject[0].lower() + subject[1:]}.'
    elif kind == 'stalled':
        what = f'{subject} kept going without finishing, so it was stopped. Everything it saved is kept.'
    elif kind == 'diagrams':
        what = f'A diagram in “{title}” could not be drawn, so the work stopped before anyone reviews it. Everything it saved is kept.'
    else:
        what = f'{subject} stopped before it finished.'
    attempts, status = rec.get('attempts', 0), rec.get('status')
    if status == 'delivered':
        doing = 'The team is testing the work done so far.'
    elif status == 'requeued':
        doing = 'Riley is testing it again, with the team’s direction from the stopped attempt.'
    elif status == 'escalated':
        doing = 'Mara is settling how to test it with the team; the work done so far is kept.'
    elif status == 'running':
        doing = 'Theo is reviewing what happened with the team right now.'
    elif status in ('dispatched', 'retry_pending'):
        doing = 'The team is restarting the work with a revised plan.'
    elif status == 'held':
        doing = 'Theo has paused this work while the team settles the next step; his reasoning is in the team discussion.'
    elif status == 'failed' and kind and rec.get('decision') in ('retry', 'retest') and attempts < TECHNICAL_RECOVERY_ATTEMPTS:
        doing = f'The team will restart it automatically with a different approach (attempt {attempts + 1} of {TECHNICAL_RECOVERY_ATTEMPTS}).'
    elif status == 'failed' and kind and attempts >= TECHNICAL_RECOVERY_ATTEMPTS:
        doing = (f'The team tried {attempts} different approaches and has paused this work. Everything done so far is saved, '
                 'and the team discussion shows what was tried.')
    elif task.get('team_hold') and not rec:
        doing = 'Mara and the team are resolving it internally; the team discussion has the details.'
    elif (task.get('review') or {}).get('status') == 'changes_requested' and not rec:
        doing = 'The owner is fixing them before Riley tests again.'
    elif not rec:
        doing = 'Theo will review it with the team as soon as he is free.'
    else:
        doing = 'Theo’s last recovery attempt did not finish; the team discussion shows what happened.'
    return dict(what=what, doing=doing, kind=kind or 'other', attempts=attempts, max_attempts=TECHNICAL_RECOVERY_ATTEMPTS)


def refused_tool(error):
    """The tool a provider refused as undefined (`did not define (`edit_file`)`), or None."""
    match = REFUSED_TOOL.search(str(error or ''))
    return match.group(1) if match else None


def mentioned_tasks(text):
    """Task numbers a message names (#6, task 6, tasks #6), in order of first mention."""
    found = re.findall(r'#(\d+)|\btasks?\s+#?(\d+)', str(text or ''), re.IGNORECASE)
    return list(dict.fromkeys(int(a or b) for a, b in found))


def normalised(text):
    """Lower-case words only: the text two nudges are compared by."""
    return ' '.join(re.findall(r'\w+', str(text or '').lower()))


def handoff_title(text, limit=80):
    """A task title from a handoff or an action item: its first sentence, shortened at a word boundary."""
    first = re.split(r'(?<=[.!?])\s|\n', str(text or '').strip(), maxsplit=1)[0].strip().rstrip('.') or 'Handoff'
    return first if len(first) <= limit else first[:limit].rsplit(' ', 1)[0] + '…'


def meeting_outcome(texts):
    """(decisions, [(owner, action)]) from meeting contributions: lines "DECISION: …" and "ACTION: <teammate>: …"."""
    decisions, actions = [], []
    for text in texts:
        for line in str(text or '').splitlines():
            line = re.sub(r'^\s*(?:[-•]\s*|\*\s+|\d+[.)]\s*)?(?:\*\*)?', '', line)   # bullets, numbering, bold
            decision = re.match(r'decision(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.+)', line, re.IGNORECASE)
            action = re.match(r'action(?:\s+item)?(?:\*\*)?\s*:\s*(?:\*\*)?\s*(\w+)\s*[:—–-]\s*(.+)', line, re.IGNORECASE)
            if decision and decision.group(1).strip() not in decisions: decisions.append(decision.group(1).strip())
            elif action and (action.group(1), action.group(2).strip()) not in actions: actions.append((action.group(1), action.group(2).strip()))
    return decisions, actions


# Throughput (0340). A restart is harmless: what it interrupted continues by itself, and a message it cut off is read
# again. Handoffs are messages; QA is automatic and never a handoff. Riley takes the longest-waiting review first, a
# customer's correction before the rest; an internal deliverable on disk under QA is an input for the work built on it.
RESTART_STAGES = ('discussing', 'queued_implementation', 'implementing', 'reviewing')   # revision stages a restart can cut
RESTART_PARKED = 'Revision discussion interrupted; move to To do to resume.'   # what builds before 0340 wrote on the task they parked at a restart
RESTART_STOPPED = 'Interrupted by restart'   # how those builds began the stop they recorded on the revision
RESTART_NOTE = ('This run follows an office restart that interrupted the previous one; its files are saved. Read the project files and '
                'continue from them, without repeating what is already written.')
SERVER_STOPPED = 'Server stopped'   # how a run that was under way when the office stopped is marked at the next start
MESSAGES_HEAD = 'MESSAGES WITH TEAMMATES'          # the block of delivered messages a run's request ends with
ANSWERS_HEAD = 'ANSWERS TO YOUR QUEUED QUESTIONS'  # the replies to queued consultations (0330)
NOTICES_HEAD = 'NOTICES FOR YOUR PLANNING'         # what Theo is told without a conversation (customer feedback sent to an owner)
DRAIN_SECONDS = 90   # on SIGTERM or Ctrl-C, how long runs under way may finish before the office exits (server.py --drain-seconds)
DRAIN_REFUSAL = 'The office is stopping: work under way finishes, nothing new starts. Your request is kept for after the restart.'
HANDOFF_AS_MESSAGE = ('{recipient} does not own an open task for this; your message reaches them with their next run. '
                      'Work for someone else is a task Theo creates.')


def interrupted_revision_stage(revision):
    """The stage of a task's latest revision that an office restart interrupted (0340), or None. A revision saved in a
    stage that a restart cuts (RESTART_STAGES) is one; so is a revision a build before 0340 stopped at a restart (status
    `stopped`, its last timeline entry "Interrupted by restart…"), whose stage before that stop is returned."""
    status = (revision or {}).get('status')
    if status in RESTART_STAGES: return status
    timeline = (revision or {}).get('timeline') or []
    if status != 'stopped' or not timeline or not str(timeline[-1].get('detail', '')).startswith(RESTART_STOPPED): return None
    before = next((e.get('stage') for e in reversed(timeline[:-1]) if e.get('stage') not in ('stopped', None)), None)
    return before if before in RESTART_STAGES else 'queued'


def request_without_delivered(text):
    """A run's request without what the office appended for that run (delivered messages, queued answers, notices), so it
    can be asked again (0340): those are delivered afresh to the run that reads it."""
    text = str(text or '')
    cut = min((i for i in (text.find('\n\n' + head) for head in (MESSAGES_HEAD, ANSWERS_HEAD, NOTICES_HEAD)) if i >= 0), default=len(text))
    return text[:cut]


def customer_correction(task):
    """True when a task's current cycle answers the customer (0340): a revision of the current epoch is the customer's
    (Request changes, feedback from the prototype) or Theo's delegation of customer feedback, and the latest revision
    is not yet ready for or approved by the customer."""
    revisions = task.get('revisions') or []
    if not revisions or revisions[-1].get('status') in ('ready', 'approved'): return False
    epoch = task.get('recovery_epoch', 0)
    return any(r.get('epoch', 0) == epoch and (r.get('author') == 'You' or r.get('feedback_task_id') is not None) for r in revisions)


def review_waiting_since(task):
    """When a pending review was requested (0340): `review_requested_at`, recorded when its review became pending, else
    when the task last changed (saved before 0340, that is when it entered Review)."""
    return str(task.get('review_requested_at') or task.get('modified') or '')


def review_order(task):
    """Riley's queue (0340): a customer's correction first, then the longest-waiting, then the lowest id."""
    return (not customer_correction(task), review_waiting_since(task), task['id'])


def waiting_to_resume(task):
    """A stopped task that waits for someone to resume it (0170): QA failed, its run was interrupted
    (backlog, resume_required) or its recovery failed. Not while QA tests it, not under a team hold, and
    never a feedback coordination, peer review or escalation, which have their own paths."""
    state, review = task.get('state'), (task.get('review') or {}).get('status')
    if state not in ('backlog', 'review') or review in ('pending', 'running') or task.get('team_hold'): return False
    if task.get('feedback_for') is not None or task.get('peer_review') or task.get('escalation_for'): return False
    return ((state == 'review' and review == 'failed') or (state == 'backlog' and bool(task.get('resume_required')))
            or (task.get('orchestration_recovery') or {}).get('status') == 'failed')


def is_implementation(owner, deliverable_type):
    """An implementation task (0150): the engineer's application work, a web app or a program."""
    return owner == 'Linus' and (deliverable_type or 'application') == 'application'


def implementation_dependency(deliverable_type, dependencies):
    """The first dependency a design or document task may not have (0200): an application task that is not done.
    A design never waits for the implementation that will use it; the implementation consumes the design. A finished
    application is an input like any file. `dependencies` are task dicts; None for any other task type."""
    if deliverable_type not in CONSUMER_TYPES: return None
    return next((d for d in dependencies if d and (d.get('deliverable_type') or 'application') == 'application' and d.get('state') != 'done'), None)


def direction_refusal(deliverable_type, dependency):
    """What Theo reads when a design or document would wait for an implementation (0200)."""
    return (f'Refused: a {deliverable_type} task cannot depend on #{dependency["id"]} “{dependency["title"]}”, {dependency["owner"]}\'s application. '
            f'A {deliverable_type} never waits for the implementation that will use it. Invert the dependency — the implementation consumes the {deliverable_type}: '
            f'create this task without #{dependency["id"]}, and list it in the dependencies of the implementation tasks that use it — '
            'or make both independent, each with the inputs it needs (an agreed interface, the architecture, the brief).')


def waits_until(text):
    """[(teammate, task id)] for each "nothing for <name> until #N" in a note of Theo's (0200); "Ada and Mara" names both."""
    names = '|'.join(PARALLEL_TEAM)
    found = []
    for who, tid in re.findall(rf'nothing\s+(?:to\s+start\s+|that\s+can\s+start\s+)?for\s+((?:{names})(?:\s*(?:,|and|or|&)\s*(?:{names}))*)\s+until\s+(?:task\s+)?#?(\d+)',
                               str(text or ''), re.IGNORECASE):
        for name in re.findall(rf'{names}', who, re.IGNORECASE):
            pair = (name.capitalize(), int(tid))
            if pair not in found: found.append(pair)
    return found


def title_words(title):
    """The words a title is compared by (0290): lower-case, small words aside."""
    return {w for w in re.findall(r'\w+', str(title or '').lower())} - TITLE_SMALL_WORDS


def similar_task(title, open_tasks, owner=None):
    """The open task `title` repeats (0290), or None: one whose title is the same once normalised (lower-case words,
    whatever its owner), else one of `owner`'s (every task's when owner is None) whose title shares at least
    DUPLICATE_TITLE of the words of both (token Jaccard, small words aside). `open_tasks` are the tasks to compare with;
    the caller passes the open ones."""
    same = normalised(title)
    exact = next((t for t in open_tasks if same and normalised(t.get('title')) == same), None)
    if exact: return exact
    words = title_words(title)
    if not words: return None
    best, score = None, 0.0
    for t in open_tasks:
        if owner is not None and t.get('owner') != owner: continue
        other = title_words(t.get('title'))
        jaccard = len(words & other) / len(words | other) if other else 0.0
        if jaccard >= DUPLICATE_TITLE and jaccard > score: best, score = t, jaccard
    return best


_PATH = re.compile(r'(?<![\w/.-])((?:[\w.-]+/)*[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{0,7})(?![\w/-])')


def mentioned_paths(*texts):
    """Relative file paths named in texts ("design/dragon-specimen.html", "index.html"), in order of first mention."""
    found = []
    for text in texts:
        for match in _PATH.findall(str(text or '')):
            path = re.sub(r'^(?:\./)+', '', match.rstrip('.'))
            if path and path not in found: found.append(path)
    return found


def is_artifact(path):
    """A file that is one task's deliverable (0290): a design or a document (anything under design/ or docs/, every
    visual and Markdown file). Code (an entry page such as index.html, scripts, styles) is shared implementation that
    several tasks change in turn; which task owns which module is 0140's."""
    path = str(path or '')
    return path.startswith(ARTIFACT_DIRS) or path.lower().endswith(VISUAL_SUFFIXES + MARKDOWN_SUFFIXES)


def produced_artifacts(task):
    """The artifacts a task produces (0290): the designs and documents its runs wrote or edited (evidence of kind file)
    and the page it published, in that order."""
    paths = [str(e['path']) for e in task.get('evidence', []) if e.get('kind') == 'file' and e.get('path')]
    if task.get('preview'): paths.append(str(task['preview']))
    return [p for p in dict.fromkeys(paths) if is_artifact(p)]


def duplicate_refusal(task, title, reason):
    """What the creator reads when a new task repeats an open one (0290): the existing task, and the two ways forward."""
    n, owner, state = task['id'], task.get('owner'), task.get('state')
    add = (f'add what is new to #{n} instead: send_dm(recipient="{owner}", task_id={n}, purpose="handoff", message="<the added acceptance criteria>") '
           f'puts it in the brief of #{n}' if state in ('backlog', 'todo', 'ongoing') else
           f'#{n} is in review, and its review or the customer\'s decision returns it to {owner} with what must change; add what is new then')
    return (f'Refused: “{title}” repeats open task #{n} “{task.get("title")}” ({owner}, {state}): {reason}. One task per piece of work: {add}; '
            f'if this is later work that builds on #{n}, list {n} in dependencies; otherwise make this task distinct: a title, and files, '
            f'that say what it delivers that #{n} does not.')


def is_architecture_file(path):
    """True for the architecture document's index and for each Markdown part under docs/architecture/ (0160)."""
    path = str(path or '')
    return path == ARCHITECTURE_PATH or (path.startswith(ARCHITECTURE_PARTS) and path.lower().endswith('.md'))


def consulting_kind(path):
    """'architecture' or 'design' when looking at this project path means looking at the wall, else None."""
    path = str(path or '')
    if is_architecture_file(path): return 'architecture'
    return 'design' if path.startswith(DESIGN_DIRS) else None


def looks_like_design(task):
    """An Ada task saved as an application that is really visual work (0160): its published preview is under design/,
    or every file it changed is a visual, a Markdown note or JSON asset data (or lies under design/), at least one of them
    a visual; the published HTML presentation itself is part of the design. Code (scripts, styles outside design/)
    keeps it an application."""
    if task.get('owner') != 'Ada' or (task.get('deliverable_type') or 'application') != 'application': return False
    preview = str(task.get('preview') or '')
    if preview.startswith('design/'): return True
    changed = {str(e.get('path')) for e in task.get('evidence', []) if e.get('kind') == 'file' and e.get('path')} - {preview}
    return (any(p.lower().endswith(VISUAL_SUFFIXES) for p in changed)
            and all(p.startswith('design/') or p.lower().endswith(DESIGN_SUFFIXES) for p in changed))


def read_budget(deliverable_type):
    """Turns since the last file change, publication or passing check in which a new look-up still counts as progress (0320)."""
    return READ_BUDGET_ARTIFACT_TURNS if deliverable_type in ('document', 'design') else READ_BUDGET_TURNS


def delivery_rule(deliverable_type):
    """How a task of this deliverable type is delivered (0320)."""
    return DELIVERY_RULE.get(deliverable_type or 'application', DELIVERY_RULE['application'])


ASSERTING_STEPS = ('assert', 'text', 'count', 'visible')


def check_outcome(result):
    """'pass', 'look' or 'fail' for a browser_test or run_program result (0320). A browser check whose only checks are
    asserts sent without an expected value (evaluated, not asserted: `asserted` false) is a look at the page, not a
    passing check."""
    try: report = json.loads(result)
    except (ValueError, TypeError): return 'fail'
    if not isinstance(report, dict) or report.get('passed') is not True: return 'fail'
    steps = [s for s in report.get('steps') or [] if isinstance(s, dict)]
    if any(s.get('asserted') is False for s in steps) and not any(s.get('passed') and s.get('action') in ASSERTING_STEPS and s.get('asserted') is not False for s in steps):
        return 'look'
    return 'pass'


def observed_check_execution(name, result):
    """A distinct executed check yields information, even if its assertion fails."""
    try: report=json.loads(result) if isinstance(result,str) else result
    except (ValueError,TypeError): return False
    if not isinstance(report,dict) or report.get('error') or report.get('launch_failed') or report.get('infrastructure_cached') or report.get('failure_class')=='infrastructure': return False
    if name in ('run_program','run_check'):
        return type(report.get('exit_code')) is int
    if name=='browser_test':
        return any(isinstance(step,dict) and not step.get('preparation') and 'passed' in step for step in (report.get('steps') or []))
    return False


def research_failed(result):
    """Research fetches nest status in metadata; an HTTP failure is not a lookup."""
    try: report = json.loads(result) if isinstance(result, str) else result
    except (ValueError, TypeError): return False
    if not isinstance(report, dict): return False
    status = report.get('metadata') if isinstance(report.get('metadata'), dict) else report
    return status.get('success') is False or (isinstance(status.get('status_code'), int) and status['status_code'] >= 400)


def call_summary(name, args):
    """A one-line account of a tool call's arguments for a check-in: the path, command, recipient or browser actions."""
    args = args if isinstance(args, dict) else {}
    if name == 'browser_test' and isinstance(args.get('actions'), list):
        steps = []
        for a in args['actions'][:8]:
            if not isinstance(a, dict): steps.append(str(a)[:40]); continue
            what = a.get('selector') or a.get('expression') or a.get('key') or a.get('value')
            steps.append(str(a.get('action')) + (f' {str(what)[:40]}' if what not in (None, '') else '') + (' (no expected)' if a.get('action') == 'assert' and 'expected' not in a else ''))
        return '; '.join(steps) + (f'; … {len(args["actions"]) - 8} more' if len(args['actions']) > 8 else '')
    parts = []
    for key in ('path', 'entry', 'command', 'recipient', 'task_id', 'pattern', 'field', 'run_id', 'start_line', 'end_line'):
        if args.get(key) not in (None, '', 0, -1): parts.append(f'{key}={str(args[key])[:80]}')
    return ', '.join(parts) or json.dumps(args, ensure_ascii=False, default=str)[:120]


def unrelated_stop(record):
    """The cause when a failed recovery was stopped by something unrelated to the work (0320): 'sources' (files of the task
    changed under the diagnosis), 'restart' (an office restart) or 'power' (the inferencer was unreachable); else None."""
    record = record or {}
    if record.get('cause') in UNRELATED_CAUSES: return record['cause']
    error = str(record.get('error') or '')
    if error.startswith(DIAGNOSIS_RESTARTED) or error.startswith('Server stopped'): return 'restart'
    if error.startswith(DIAGNOSIS_SOURCES): return 'sources'
    return None


# A setting the provider refuses for this model (a reasoning level the account does not have): no retry can pass, whoever
# makes it. One incident per setting is shown to the operator; work, versions and holds stay as they are, and the team
# resumes when the setting changes. (Room review 2026-12-12: 47 refused runs in 70 minutes, across four kinds of run.)
REJECTED_SETTING = ("reasoning level isn't available", 'reasoning level is not available', 'reasoning level isn’t available', 'unsupported reasoning', 'reasoning effort is not supported',
                    'does not support reasoning', 'unsupported value: \'reasoning')
SETTING_REFUSED = ('The provider refuses the model setting {model} with reasoning “{reasoning}”: {error} Nothing is lost: saved work, versions and holds stay as they are, and the team waits. '
                   'Change the reasoning level or the model in Connections, and work resumes by itself.')
SETTING_HELD = 'Held: the provider refuses this model setting (see the room message). No call was made.'
SETTING_RESUMED = 'The model setting changed: the team resumes.'


def rejected_setting(error):
    text = str(error or '').lower()
    return any(n in text for n in REJECTED_SETTING)


def failure_kind(error):
    """'context', 'output', 'provider', 'stalled' or 'diagrams' for a technical failure; None otherwise."""
    text = str(error or '').lower()
    return next((kind for kind, needles in _TECHNICAL if any(n in text for n in needles)), None)


def _tokens(text):
    return set(re.findall(r'\w+', str(text or '').lower()))


def similarity(a, b):
    """Token Jaccard similarity of two texts, 0..1 (0 when either is empty)."""
    x, y = _tokens(a), _tokens(b)
    return len(x & y) / len(x | y) if x and y else 0.0


class RunWatch:
    """Progress and loop signals of one owner or QA run, observed turn by turn (0070, 0080, 0160, 0320).

    Owner work (kind 'task'): a turn makes progress if a file write or edit succeeded, a preview or program was
    published, or a browser_test / run_program passed (its work). A new successful look-up (read_file, search_files,
    list_files, render_file, project_info, consult_specialist, send_dm, or a browser_test whose asserts carried no
    expected value: a look; same name and arguments not made before in the run) is progress too while the run is within
    its read budget (`read_budget(deliverable_type)` turns since its last work, or since its start).
    QA (kind 'review'): reading, searching, looking and testing are the work. A turn makes progress if it made a tool
    call that succeeded and was not made before in the run (same name and arguments): read_file, search_files,
    list_files, project_info, render_file, an executed browser_test / run_program whether it passes or fails (a
    failing check is information), finish_review.
    A distinct executed diagnostic check can also provide observation progress when it fails; it does not reset the
    read budget or count as a passing test. A rejected or infrastructure-failed call is not progress.
    A failure or loop signal asks for a check-in; counters restart after each check-in so one stall is discussed once."""
    def __init__(self, kind='task', deliverable_type='application'):
        self.kind, self.deliverable_type = kind, deliverable_type or 'application'
        self.budget = read_budget(self.deliverable_type)
        self.turns = self.since_checkin = self.idle = self.directions = self.reading = 0
        self.errors, self.recent, self.window, self.changed = {}, [], [], []
        self.calls = set()   # (name, arguments) of every call made in this run
        self.log = []        # the latest CHECKIN_CALLS calls: {turn, name, summary, ok, error, resolved}
        self.open = {}       # error text -> (tool, count) since the last check-in, until a later success of that tool
        self.turn_progress = self.turn_work = self.progress_since_direction = False

    def tool(self, name, args, result, failed):
        if name in RESEARCH_TOOLS and research_failed(result): failed = True
        key = (name, json.dumps(args or {}, sort_keys=True, default=str))
        new = key not in self.calls; self.calls.add(key)
        self.log = (self.log + [dict(turn=self.turns + 1, name=name, summary=call_summary(name, args), ok=not failed,
                                     error=str(result)[:300] if failed else '', resolved=False)])[-CHECKIN_CALLS:]
        if failed:
            self.errors[result] = self.errors.get(result, 0) + 1
            self.open[result] = (name, self.open.get(result, (name, 0))[1] + 1)
            return
        for entry in self.log[:-1]:
            if entry['name'] == name and not entry['ok']: entry['resolved'] = True
        self.open = {text: (tool, count) for text, (tool, count) in self.open.items() if tool != name}
        if self.kind == 'audit':
            # A manager's distinct successful read or coordination action is useful;
            # repeating the same call is not new board information.
            self.turn_progress = self.turn_progress or new
            return
        if name == 'run_check':
            if new and observed_check_execution(name,result): self.turn_progress = True
            return
        if self.kind == 'review':
            if name in CHECK_TOOLS and check_outcome(result)=='fail':
                self.turn_progress = self.turn_progress or (new and observed_check_execution(name,result))
            else:
                self.turn_progress = self.turn_progress or new
            return
        outcome = check_outcome(result) if name in CHECK_TOOLS else None
        if outcome == 'pass' or name in PROGRESS_TOOLS:
            self.turn_progress = self.turn_work = True
            path = (args or {}).get('path') if name in ('write_file', 'edit_file') else None
            if path and path not in self.changed: self.changed.append(path)
        elif outcome == 'fail' and new and observed_check_execution(name,result):
            self.turn_progress = True
        elif (outcome == 'look' or name in LOOK_TOOLS) and new and self.reading < self.budget:
            self.turn_progress = True

    def end_turn(self, response, context_share=None):
        """Close a turn; return the signal that calls for a check-in, or None."""
        self.turns += 1; self.since_checkin += 1
        progress, self.turn_progress = self.turn_progress, False
        work, self.turn_work = self.turn_work, False
        self.reading = 0 if work else self.reading + 1
        self.idle = 0 if progress else self.idle + 1
        self.progress_since_direction = self.progress_since_direction or progress
        repeat = 0.0
        if response:
            if len(_tokens(response)) >= SIMILAR_MIN_TOKENS:
                repeat = max([similarity(response, old) for old in self.window[-SIMILAR_WINDOW:] if len(_tokens(old)) >= SIMILAR_MIN_TOKENS] or [0.0])
            self.window.append(response); self.recent = (self.recent + [response])[-SIMILAR_WINDOW:]
        error, count = max(self.errors.items(), key=lambda item: item[1], default=(None, 0))
        if count >= REPEATED_ERROR:
            signal = dict(signal='repeated_error', kind='technical', text=f'The same tool error came back {count} times: {error[:400]}')
        elif repeat > SIMILAR_RESPONSE:
            signal = dict(signal='similar_response', kind='loop', text=f'The latest response repeats an earlier one (similarity {repeat:.2f}).')
        elif self.idle >= NO_PROGRESS_TURNS:
            signal = dict(signal='no_progress', kind='loop', text=(f'{self.idle} turns in a row without a new read, look, test or verdict (no tool call, or only calls already made in this run).'
                                                                if self.kind in ('review','audit') else
                                                                f'{self.idle} turns in a row without a file change, a publication, a passing test or a new read within the read budget '
                                                                f'({self.budget} turns since the last file change, publication or passing test).'))
        else:
            return None
        if context_share is not None and context_share >= CONTEXT_PRESSURE:
            signal.update(kind='technical', text=signal['text'] + f' The conversation fills {context_share:.0%} of the model’s input budget.')
        return dict(signal, turn=self.turns)

    def checked(self, direction, counted=True):
        """A check-in happened: the stall it discussed is settled, its counters restart. A direction counts toward
        MAX_DIRECTIONS (and asks for progress since it) only when it answered a stall signal (`counted`)."""
        self.since_checkin = self.idle = 0; self.errors.clear(); self.window.clear(); self.open.clear()
        if direction and counted:
            self.directions += 1; self.progress_since_direction = False
            self.reading = 0  # A new direction gets one bounded window; seen lookups remain seen.

    def progress_rule(self):
        """What counted as progress for this run, in the words a stop uses."""
        return ('no new read, look, test or decision' if self.kind in ('review','audit') else
                f'no file change, publication, passing test or new read within the read budget ({self.budget} turns since the last change)')

    def calls_text(self):
        """The latest tool calls, oldest first, for the check-in prompt; an error a later success of the same tool
        resolved is said to be resolved instead of repeated."""
        return '\n'.join(f'- turn {c["turn"]}: {c["name"]}({c["summary"]}) → '
                         + ('ok' if c['ok'] else 'failed, then succeeded on a later call' if c['resolved'] else 'ERROR: ' + c['error'].removeprefix('ERROR: ')[:240])
                         for c in self.log) or '(no tool call yet)'

    def open_errors(self):
        """Tool errors since the last check-in that no later success of the same tool resolved: {text: count}."""
        return {text: count for text, (_, count) in self.open.items()}


def prune_repeated_failures(history):
    """Drop earlier assistant turns whose tool calls all failed exactly as a later turn's did.

    A model shown a dozen copies of its own rejected call copies the pattern instead of the
    correction (Riley kept emitting `expected_value_is` while reasoning that the key is
    `expected`). Keeping only the latest occurrence of each repeated failure leaves the
    correction in view and removes the attractor. Returns the number of turns removed."""
    turns = []   # (assistant index, [tool message indices], frozenset of error texts) for tool-call turns
    for i, message in enumerate(history):
        if message.get('role') != 'assistant' or not message.get('tool_calls'): continue
        ids = {c.get('id') for c in message['tool_calls']}
        results = [j for j in range(i + 1, len(history)) if history[j].get('role') == 'tool' and history[j].get('tool_call_id') in ids]
        errors = [str(history[j].get('content', '')) for j in results]
        if results and len(results) == len(ids) and all(e.startswith('ERROR:') for e in errors):
            turns.append((i, results, frozenset(errors)))
    seen, drop = set(), set()
    for i, results, errors in reversed(turns):
        if errors in seen: drop.add(i); drop.update(results)
        else: seen.add(errors)
    if drop: history[:] = [m for k, m in enumerate(history) if k not in drop]
    return len({i for i, _, _ in turns if i in drop})


DESIGN_WRITE_DIRS = ('design', 'assets')   # where Ada writes on a design task (distinct from DESIGN_DIRS, where consultations look)
DESIGN_STEWARDS = ('Ada', 'Theo')   # who may retire a design (retire_design, 0310): the designer and the product manager
ASSET_SUFFIXES = ('.svg', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.css', '.md', '.json', '.txt', '.csv')
QA_DIRS = ('tests', 'qa', 'test')


def write_allowed(agent_name, task, path):
    """Who may write what: Ada designs, Riley tests, Linus (and Mara, for documents and scaffolds) build.
    Returns (True, '') or (False, reason). The reason tells the teammate what to do instead."""
    rel = str(path).replace('\\', '/').strip('/')
    top = rel.split('/', 1)[0] if '/' in rel else ''
    suffix = '.' + rel.rsplit('.', 1)[-1].lower() if '.' in rel.rsplit('/', 1)[-1] else ''
    implementation = (task or {}).get('deliverable_type') == 'application' and (task or {}).get('owner') == agent_name
    if agent_name == 'Ada' and not implementation:
        if top in DESIGN_WRITE_DIRS or suffix in ASSET_SUFFIXES: return True, ''
        return False, (f'{rel} needs assigned interface implementation ownership (deliverable_type=application). Ada can write CSS and visual assets on a design task. Write a specimen under design/ or assets/ '
                       '(SVG, PNG, HTML presentations, Markdown, JSON data) and hand it to Linus with send_dm(purpose="handoff") naming the task, '
                       'or ask Theo for an implementation task if you are meant to build it.')
    if agent_name == 'Riley' and not implementation:
        if top in QA_DIRS or suffix in ('.md', '.json', '.txt'): return True, ''
        return False, (f'Riley verifies; {rel} is the product, which its owner changes. Record the defect with finish_review (changes_requested) '
                       'or write the test under tests/ or qa/.')
    return True, ''


def parse_checkin(text):
    """('continue', '') or ('direction', text) for a manager's check-in answer."""
    text = str(text or '').strip()
    return ('continue', '') if re.fullmatch(r'[\W_]*continue[\W_]*', text, re.IGNORECASE) else ('direction', text)
def allowed_tools(agent, run, task=None):
    names=set(agent['tools'])
    from theoffice.customer_delegate import NAME as delegate, RUN_KIND, OWN_TOOLS, tools as delegate_tools
    # The customer's delegate is not on the team: her own runs look at the product, use it and record one thing, and
    # nothing else reaches her; no other run carries her two tools.
    if agent['name']==delegate or run['kind']==RUN_KIND:
        return (names|OWN_TOOLS)&delegate_tools(run.get('stage')) if agent['name']==delegate and run['kind']==RUN_KIND else set()
    names-=OWN_TOOLS
    names.discard('task_details')  # derived from task read permission only on item runs
    if agent['name']!='Ada': names.discard('make_image'); names.discard('make_sound')   # the art and sound stations are the art director's (art_station.py, sound_station.py)
    if agent['name'] in ('Theo','Riley'): names.discard('install_kit')   # the kits are installed by those who build with them
    # Diagnostic execution inherits the existing program-run permission exactly.
    if 'run_program' in names: names.add('run_check')
    else: names.discard('run_check')
    if agent['name']!='Theo' or run['kind'] not in ('chat','audit','task'):
        names -= {'update_dashboard','manage_task','revise_task','plan_items'}
    if run['kind']!='task': names.discard('report_progress')
    if agent['name']=='Theo': names -= WRITE_TOOLS
    if agent['name'] not in DESIGN_STEWARDS: names.discard('retire_design')
    kind=run['kind']
    # A consultation answers one question and may look things up to ground it (0330): the DM's read-only tools.
    if kind=='consultation':
        return names & (DM_TOOLS | ({'run_program','run_check'} if run.get('task_id') else set()))
    if kind=='orchestration':
        return ((names & (READ_TOOLS | {'consult_specialist'})) | {'resolve_stall'} | ({'create_replacement'} if 'create_task' in names else set())) if agent['name']=='Theo' else set()
    if kind=='audit':
        # The board audit fixes the board, nudges owners and retires obsolete designs; it never does the work or involves the customer.
        return names & (READ_TOOLS | {'consult_specialist','create_task','plan_items','send_dm','retire_design','update_dashboard','manage_task','revise_task'}) if agent['name']=='Theo' else set()
    if kind=='architecture_review':
        # One short read of the architecture (0150): look and answer; never write, delegate or consult.
        return names & ARCHITECTURE_REVIEW_TOOLS
    if kind=='dm':
        # A conversation (0170): look things up to answer, never write, publish, run, delegate, message or meet.
        return names & DM_TOOLS
    names.discard('resolve_stall'); names.discard('create_replacement')
    if kind=='task' and (task or {}).get('item'):
        from theoffice.content_plan import ITEM_TOOLS   # an item run reads, writes, exercises and reports: nothing else
        if 'project_info' in names: names.add('task_details')
        return names & ITEM_TOOLS
    if agent['name']=='Theo' and kind=='task' and (task or {}).get('feedback_for') is not None:
        names -= WRITE_TOOLS
    else:
        names.discard('delegate_feedback')
    if kind=='review' and (task or {}).get('build_check'):
        from theoffice.content_plan import CHECK_TOOLS   # the check of the whole build: use the product, report what was measured
        return (names | {'finish_check'}) & CHECK_TOOLS
    names.discard('finish_check')
    if kind in ('review','meeting','peer_review'):
        names &= READ_TOOLS | VIEW_TOOLS | {'validate_files','consult_specialist'} | ({'browser_test','run_program','run_check','finish_review'} if kind=='review' else {'browser_test','run_program','run_check','resolve_review'} if kind=='peer_review' else set())
    if kind=='meeting': names.discard('consult_specialist')
    if kind not in VIEW_RUNS: names -= VIEW_TOOLS
    if kind!='review': names.discard('finish_review')
    if not (agent['name']=='Mara' and kind=='peer_review' and (task or {}).get('escalation_for')): names.discard('resolve_review')
    if agent['name']!='Theo' or kind in ('review','meeting','peer_review'): names.discard('ask_customer')
    return names

TEST_RUNNER = re.compile(r'(^|[\s/\\])(test|tests|spec|check|verify)[\w.-]*\.(m?js|cjs|ts|py|sh)\b|(^|[\s/\\])(tests?|specs?|__tests__|qa)[/\\]'
                         r'|\bpytest\b|\bnpm (run )?test\b|\bnode --test\b|\bunittest\b|\bvitest\b|\bjest\b|\bmocha\b', re.I)


def test_runner_only(task):
    """True when the only runnable published for a task is its own test runner: a module the team verifies, which
    reaches the customer through the build that uses it. A page (preview) or a program the customer would use is theirs to try."""
    if task.get('preview'): return False
    command = str((task.get('program') or {}).get('command', '')).strip()
    return bool(command) and bool(TEST_RUNNER.search(command))


def test_runner_reason(task):
    return 'the program published for it is a test runner (%s), not something to use' % str((task.get('program') or {}).get('command', '')).strip()


def customer_attention(tasks, questions, status):
    # A question of the customer's delegate is hers and advisory: shown and answerable, and the room does not wait for it.
    return [dict(id='question:'+q['id'],kind='question',agent='Cleo' if q.get('delegate') else 'Theo',message=q['question'],question_id=q['id'],**({'advisory':True} if q.get('advisory') else {})) for q in questions if not q.get('answer')] + [dict(id='task:'+str(t['id']),kind='result',agent='Theo',message=t['title'],task_id=t['id']) for t in tasks if status(t)['action']=='decide']
