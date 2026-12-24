"""A product built as a base plus content items.

Why (room review of 2026-12-12/13, untracked/office-recovery/design.md): the model writes one compact pass per
conversation and then reports the work finished. A finished build sent back whole comes back with small patches; a
fresh conversation per content item, each a new file that the running product already reads, adds a working pass
every time (same model, same brief: 13 KB after six reviews of the whole, 50 to 75 KB as items). And a product whose
parts reach it through one engineer and one file stops at that engineer.

So a project is built in this order:
  1. the BASE: the central journey of the product on a minimal case, one sitting's work, whose content is registered and not hard-coded, with a self-check
     that lists every registered unit and runs each on a tiny case (`selfcheck.json` tells the office how to run it);
  2. the PLAN: content items, one new file each, written by Theo with plan_items;
  3. ITEMS: a fresh run per item; its builder registers the unit themselves; the office runs the self-check when the
     builder says the item is ready, and that is its acceptance: no review run per item.
What the base decides, the items inherit (adversarial review of the design, same date): items multiply units of
whatever shape the base's interface allows, and nothing in a list of units touches the parts of the brief that are not
plural (a report, a statistic, a comparison). So the architecture shows two deliberately different units per kind, the
base is reviewed against every line of the brief, and the plan holds three sorts of item: a unit (a new file), a core
item (a change to the core that a line of the brief needs) and a fix (from a check of the whole build).
This module holds the texts and the pure functions; the Office methods that use them are in engine.py.
"""
import hashlib
import theoffice.quality_path as quality_path
import os
import json
import posixpath
import re
from pathlib import PurePosixPath

SELFCHECK_FILE = 'selfcheck.json'
BUILDERS = ('Linus', 'Ada', 'Mara')
PLAN_LIMIT = 30                 # items one plan_items call may create
SELFCHECK_TIMEOUT = 120         # seconds
SELFCHECK_OUTPUT = 1500         # characters of a failing self-check the builder is shown
ITEM_CONTEXT_FILE = 16000       # characters of one core file an item run sees
ITEM_CONTEXT_FILES = 60000      # characters of core files an item run sees in all
# What an item run needs: read, write, exercise, report. Planning, messaging and research tools stay with the other runs.
ITEM_TOOLS = frozenset({'task_details', 'read_file', 'list_files', 'search_files', 'task_experiments', 'write_file', 'edit_file', 'browser_test', 'run_program', 'run_check', 'render_file', 'make_image', 'make_sound', 'install_kit', 'validate_files', 'report_progress'})

SELFCHECK_SHAPE = ('{"ok": true or false, "units": {"<kind>": ["<unit name>", ...]}, "used": {"<kind>": ["<unit name>", ...]}, "failed": [{"unit": "<unit name>", "error": "<what went wrong>"}]}')
SELFCHECK_HOW = (f'`{SELFCHECK_FILE}` at the project root tells the office how to run the product\'s self-check: '
                 '{"run": "python -m <package> selfcheck"} for a program, or {"page": "index.html", "call": "window.__selfcheck()"} for a page. '
                 'The self-check goes through every registered unit of every kind, runs each unit\'s own known-answer check (inputs whose correct result is known, compared with the expected value), '
                 'and prints (a program) or returns (a page) one JSON object: '
                 + SELFCHECK_SHAPE + ' where "units" lists every registered unit and "used" the ones the product\'s default run reaches (its default stages, battery, commands or sample)')

# The architecture document: what replaces the module-ownership table (collaboration_policy.ARCHITECTURE_CRITERIA).
INTERFACE_CRITERIA = (
    'The content interface. Everything the brief asks for in the plural or in variety (stages, enemies, experiments, subjects, extractors, rules, queries, views, '
    'report sections, sample data) is content: the core never hard-codes it and reads it from registries, one per kind. For each kind the document gives its name, '
    'what a unit provides (functions or fields) and what the core gives it, where a unit registers (one line in one marked place, or a folder the core scans), and one complete example. '
    'A teammate adds a unit as one new file without rewriting the core: a program scans a folder for units; a page lists them in ONE marked place, one line per unit. '
    'Every unit carries its own check on inputs whose answer is known, and the self-check runs it. The check tests what the unit is FOR, on a control where a unit that does nothing, or does '
    'the obvious wrong thing, gives a different value: a measurement recovers an effect planted in a stub input and shows none on a stub without it; an opponent stepped a fixed number of ticks '
    'has moved and attacked where the player is; a query returns the answer computed by hand on a small graph where the naive answer differs. Arithmetic on constants is not such a check. '
    'A unit\'s check may define the stubs it needs in its own file (a subject with a planted effect, a tiny world); it never needs a teammate\'s unit. An assembler\'s check runs the default '
    'combination end to end and compares what an expert would predict of it (each effect shows with the expected sign for the subject that has it; the last stage can be reached). '
    'The interface says what the check of each kind compares. Checks run without any network, localhost included: '
    'what talks to a server takes its transport as a parameter so that its check can pass a fake one. '
    'For each kind the document also describes two deliberately different units the brief implies and shows that the interface can express both '
    '(for example an experiment scored by accuracy and one measured as a shift in a numeric estimate; an enemy that tracks the player and a boss with phases; '
    'a table extractor and a free-text extractor), so the interface is not shaped around the simplest unit. Units that are assembled by others (stage lists, a default battery, '
    'a sample dataset) are named as assemblers: only their own item edits them',
    'A unit is whole: its behaviour, its look and its sound are in its one file, and it passes the self-check without any other unit having to exist. What units share (a palette, drawing '
    'helpers, a sound helper, text styles) is a theme module of the base that Ada designs and every unit uses; a thing is never split into a logic unit for one builder and a look unit for another. '
    'Who builds what: Linus builds the base (the core, the entry point, the theme module from Ada\'s design, and one working example of each kind); then all three builders build whole units '
    'of every kind in parallel: Linus those heavy in logic, Ada those heavy in what the user sees and hears (and the screens, backgrounds and effects), Mara those heavy in data and structure. '
    'Every builder registers their own unit; nobody waits for someone else to wire it in',
    'The self-check and the quick checks: ' + SELFCHECK_HOW + '. And the quick ways to reach any unit: for a page, URL switches that start anywhere '
    '(a stage, a screen, an invulnerable or deterministic mode) and a read-only window.__state(); for a program, a seed and a small-size option',
)
INTERFACE_SPEC = ('the content interface (every kind of content the brief asks for in the plural or in variety, what a unit of that kind provides, where it registers, one complete example each, '
                  'and two deliberately different units per kind that the interface must be able to express), '
                  'the rule that a unit is whole (behaviour, look and sound in its one file, using a theme module of the base; never a logic unit plus a separate look unit), '
                  'who builds what (Linus the base, then all three builders whole units in parallel, each registering their own), '
                  f'the self-check and how the office runs it ({SELFCHECK_FILE}), and the quick ways to reach any unit (URL switches and window.__state() for a page, a seed and a small-size option for a program)')

# The base task: the office adds these to whatever Theo wrote, so the contract with the office does not depend on a paraphrase.
BASE_GAPS_TITLE = 'Not in the base yet'     # the README section where the base's builder lists what the brief names and the base leaves out
BASE_MAX_CRITERIA = 6           # what Theo may ask of the base: its journey, not the product
BASE_CRITERIA = (
    'The base is the central journey of the product, end to end, on a minimal case: the customer starts it, does once the main thing the brief is about and reaches its result or its ending, '
    'with nothing stubbed on that path. It is one sitting\'s work: in a small product that is every command or screen of the brief; in a large one it is the spine, and what the brief names '
    f'beyond it (further screens, modes, systems, reports) is listed in the README under "{BASE_GAPS_TITLE}" and built afterwards by the team, in parallel',
    'Content is registered, not hard-coded: the core reads each kind of content from its registry as docs/architecture.md says, and one working example unit of each kind ships with the base',
    f'The self-check works: {SELFCHECK_FILE} is at the project root, and running what it names lists at least one unit of each kind and reports ok. It runs each unit\'s own known-answer check '
    '(a control whose correct result is known, compared with the expected value), and each example unit of the base has one; a unit whose check gives a wrong value is reported in "failed"',
    'The quick ways to reach any unit exist as the architecture says (for a page: URL switches and window.__state(); for a program: a seed and a small-size option), and a README gives the commands',
)
BASE_BRIEF = ('THIS TASK IS THE BASE of the product: its central journey, end to end, small in content. It is ONE SITTING of work, for you alone; the team then builds everything else on it, in parallel. '
              'Build the core that owns the flow (entry point, commands or screens, how data moves, the output) '
              'and make it read ALL content from the registries of the content interface in docs/architecture.md; ship ONE simple working example of each kind of content. '
              f'Do not build what the brief names beyond the central journey (further screens, modes, systems): list each in the README under "{BASE_GAPS_TITLE}" and leave the obvious place where it plugs in. '
              'Teammates then add the rest as new files, each registering itself, without rewriting your files: keep the registration place obvious and the core small. '
              + SELFCHECK_HOW + '. When you call report_progress(status="ready") the office runs that self-check and refuses the submission while it fails. '
              'Write the files first, several per turn when you can, then run the product and the self-check, then report ready: do not report progress in between. '
              'Report ready as soon as the central journey works from the entry point and the self-check passes: Riley then uses the base once as a whole, and what is missing is planned. '
              'A page the program writes is kept with run_program(args=[...], save_files=["<path>"]) and opened with browser_test(page="run-output/<path>"); '
              'a page with URL switches is opened with browser_test(page="index.html?<switches>"). '
              'You may write any file the base needs.')
BASE_TURNS = 2                  # the base is many files: it gets this many times the room's turn limit
KEEP_BUILDING = ('No progress reports in this run: each one costs a turn and changes nothing. Write the next file now (several files in one turn when you can). '
                 'Call report_progress only with status="ready" when the work is complete and exercised, or status="blocked" with what is missing.')
BASE_WHOLE = ('The base is not cut into steps: everything is built on it whole, and a step could be accepted in its place. If its run stopped, resume it with manage_task(action="resume"); '
              'if its brief asks too much for one sitting, revise the brief with revise_task so that the base is the central journey only: what it leaves out is planned as items.')
BASE_HALF = ('HALF OF THIS SITTING IS USED ({writes} file writes so far{unused}). A base is the central journey of the product, end to end, on a minimal case: it is not the whole product. '
             'From now on add nothing new. Run the product from its entry point (browser_test for a page, run_program for a program), follow the central journey once as the customer would, '
             'fix what stops it, make the self-check pass, list in the README under "' + BASE_GAPS_TITLE + '" everything this task asks that is not built, and call report_progress(status="ready"). '
             'What is missing is then built by the team in parallel, as items: it is not yours to build alone.')
ITEM_HALF = ('HALF OF THIS SITTING IS USED ({writes} file writes so far{unused}). An item is one sitting: it is delivered in this run, or everything planned after it waits for it. '
             'From now on do only what the item itself asks: finish it, use it once in the product from the entry point, run its check, and call report_progress(status="ready"), '
             'naming under verification_pending what you did not check. Do not widen the item and do not write further tests of your own: the whole build is checked after the round.')
BASE_HALF_UNUSED = ', and the product has not been run once from its entry point'
BASE_SITTING = ('THIS BASE HAS ALREADY TAKEN {n} RUN(S). A base is one sitting: the central journey of the product, end to end, with the registries and the self-check; it is not the whole product. '
                'In this run: make the self-check pass, see the central journey work once from the entry point, list in the README under "' + BASE_GAPS_TITLE + '" everything this task asks that is '
                'not built, and call report_progress(status="ready"). Riley then uses the base once as a whole and the team builds what is missing in parallel, as items: it is not yours to build alone.')
BASE_TOO_MUCH = ('The base takes at most {max} acceptance criteria and this has {n}. The base is the central journey of the product on a minimal case, one sitting\'s work for one builder: '
                 'say what the customer starts, does once and reaches. Do not copy the product\'s acceptance criteria into it: everything else the brief names is planned after the base, '
                 'as items the whole team builds in parallel.')
BASE_FIRST = ('The base (#{base}) is not accepted yet, and content is planned on top of it. When it passes you are asked for the content plan and write it with plan_items: '
              'one item per unit of content, each a new file through the content interface. Until then Ada and Mara wait; do not create application tasks.')
SIGNOFF_BASE = ('(2) Create ONE application task: the base, for Linus (owner="Linus", deliverable_type="application"). The base is the central journey of the product on a minimal case, '
                'one sitting\'s work for one builder: the customer starts it, does once the main thing the brief is about and reaches its result or its ending; the core reads its content from the '
                'registries of the content interface and ships one working example of each kind, and the self-check and the quick checks exist. Give it at most five acceptance criteria, about '
                'that journey: do NOT copy the product\'s acceptance criteria into it. Everything else the brief names (further screens, modes, systems, quantities) is planned after the base, as '
                'items the whole team builds in parallel: a base that tries to hold it all keeps the team waiting on one builder. Give docs/architecture.md and the design files in input_paths; '
                'the office adds the rest of the base contract. Create no other application task now: content comes after the base. ')
SIGNOFF_AFTER = ('(3) End with a two-sentence note. When the base passes QA you are asked for the content plan: the list of content items, one new file each, that makes the product as rich as the '
                 'brief deserves; the team builds them in parallel, each builder registering their own item. ')
SIGNOFF_REMINDER = ('The sign-off creates the base task, and this run created no application task. Create it now: create_task(owner="Linus", deliverable_type="application", title="Base: <the product>"), '
                    'the central journey of the product on a minimal case, with its content read from the registries of the content interface. If it cannot be built yet, say exactly what is missing and who provides it.')

# Theo's plan.
PLAN_ROUND = ('CONTENT PLAN{round}. {level}What the product contains now, as its own self-check reports it: {inventory}.\n'
              '{findings}'
              '{critique}'
              'Write this round of the plan with ONE call to plan_items. Work in this order.\n'
              '1. Coverage: go through the customer brief sentence by sentence and ask what a demanding customer would expect of each. What the build does not fully do yet becomes items. '
              'Read the brief generously: more variety and depth than the least that matches each sentence.\n'
              '2. Items are of three sorts, each done by one teammate in one sitting:\n'
              '- a unit (kind: one of the kinds of the content interface): one new unit of content as ONE new file, registered by its builder. A unit is whole: its behaviour, its look and its sound '
              'are built together by one teammate, so never split one thing into two items (its logic for one builder, its look for another), and never plan a unit that needs another unit to exist '
              'before it can pass. Never plan a unit that replaces one the base already has: improve that one with a core item instead;\n'
              '- a core item (kind: "core"): a change to the core or to a part of the product that is not plural (the report, a statistic, the comparison, an export, the interface itself when a unit '
              'needs more than it offers), in an existing file;\n'
              '- a fix (kind: "fix"): a defect found in the build, in the file that has it.\n'
              'For each item give title; kind; owner: any of Linus, Ada or Mara for a unit (spread them evenly so the three build in parallel: Linus the units heaviest in logic, Ada those heaviest in '
              'look and sound, Mara those heaviest in data), Linus for most core items; file: the new file of a unit, or the existing file a core item '
              'or fix changes; unit: for a unit, the exact name it registers under (the office looks for that name in the self-check); build: two to five sentences saying exactly what it is and does, '
              'with numbers and specifics (behaviour, parameters, inputs and outputs, the method, the cases it handles, sizes or timings), ending with its known-answer check: the control it is run on '
              'and the value a correct unit gives, chosen so that a unit which does nothing or does the obvious wrong thing fails it (for example: "run on a stub subject that shifts its estimate '
              'toward the anchor it recovers a positive shift whose interval excludes 0, and on a subject that ignores the anchor a shift of 0"; "stepped 120 ticks with the player below it, it has '
              'moved down and its 2 shots were aimed at the player"; "on a 6-node graph where the direct edge is missing it returns the 3-hop path, not none"). Arithmetic on constants is not a check. '
              'An expert must be able to tell from the check that the unit does what it is for. No "TODO", no "basic version".\n'
              '3. Every unit must be reached by the product\'s default run. An item that names other units (a stage that lists its enemies and boss, a battery that lists experiments, sample data '
              'that several readers share) is an assembler: plan it as its own item, give it `after` with the title of EVERY unit it uses that is in this plan, and let it use only units that '
              'exist already or are in this plan. Only assemblers and items that need another item\'s result have `after`; everything else is independent and built in parallel. '
              'What the product already registers (above) is not planned again as a unit: improve it with a core item on its file.\n'
              'Plan as much as the level asks: {items} in a round, spread across the three builders so that all three build at the same time. '
              'A product whose brief has nothing in the plural, or a build that neither the check nor the specialists would improve, needs none: then call plan_items with an '
              'empty list and say so.\n'
              'Items change the product. Never plan an item whose purpose is to prove, verify, re-test, measure or document something: checking is Riley\'s, on the whole build, after the round.\n'
              'Do not create these as separate tasks and do not do the work yourself. Then keep the dashboard true with update_dashboard and end with a two-sentence note. '
              'When every item of the round is done the build is checked as a whole, and you plan the next round or commission the final.')
PLAN_FIRST = ': the base is built and checked, and nothing else is built yet'
PLAN_NEXT = ', round {next}: every item planned so far is done ({done} item(s) in {rounds} round(s))'
FINAL_OPTION = ('If the build now does everything the brief asks, at the depth a demanding customer expects, do not plan another round: commission the final from this build with '
                'create_task(delivery_scope="final", audience="customer", owner="{owner}", acceptance_criteria=[every product criterion]). Otherwise plan the round that closes the largest gaps.\n')
BOARD_BASE = ('In this run, in order:\n'
              '1. Read what changed: the last_report and the review of the base, #{base} (project_info).\n'
              '2. The base must pass before anything else is built. If it stopped or QA asked for changes, resume it with manage_task or revise it with revise_task; '
              'do not create other application tasks and do not split the base.\n'
              '3. Keep the dashboard true with update_dashboard.\n'
              '4. End with one sentence on what happens next. Ada and Mara wait for the content plan: that is expected.')
BOARD_ROUND = ('In this run, in order:\n'
               '1. These items stopped or are blocked:\n{stuck}\n'
               '2. Act on those items only: resume one with manage_task, revise its build text with revise_task, or cancel it and plan a replacement with plan_items. '
               'Items that are running or waiting for their builder need nothing from you.\n'
               '3. Keep the dashboard true with update_dashboard.\n'
               '4. End with one sentence on what happens next.')
PLAN_DONE = ('Planned {created} content item(s): {ids}. Each builder takes their items in order, in a fresh run, and registers the unit themselves; the office runs the self-check when an item is reported ready. '
             'You are woken when the round is done or an item is blocked.')
PLAN_REFUSED = 'Not planned: {reasons}. Send those again, corrected, in another plan_items call.'
ROUND_FULL = ('this round is full: {have} items are planned, the most a {label} round takes, and {n} more were not planned. A round is what one check measures, and everything in it is '
              'built before that check; what is left is planned in the next round, after the check: send it again then')
PLAN_EMPTY = 'No item planned: the base already covers the brief. The build is now checked as a whole.'
PLAN_NEEDS_BASE = 'plan_items plans content on top of an accepted base, and this project has none yet. The first application task of a project is its base.'

# An item: the task's own criterion, the request, the short rules.
ITEM_CRITERION = 'The unit is registered through the content interface, the product\'s self-check lists it and passes, and no unit that was there before is gone'
ITEM_INDEPENDENCE = 'A content item: its own new file through the content interface.'
ITEM_REQUEST = ('ITEM #{id}: {title} (kind: {kind}; {sort}: {file}).\n{build}\n\n'
                'You are on a small team building this product. The base runs and other content already exists; the content interface, the entry and the core files are in your context. '
                '{how} '
                'Build all of what the item says, with its numbers; write as much code as it takes; no placeholders. '
                'Then exercise the result for real: {exercise}. Fix what fails, and call report_progress(status="ready", summary="what you built", next_step="none"). '
                'The office then runs the product\'s self-check: if it fails you get its output back and go on; when it passes the item is done. '
                'Do not write documents or reports about the work, do not message teammates, and do not wait for a review.')
ITEM_HOW_UNIT = ('Build this ONE unit completely, as a new file through the content interface, and register it yourself as the interface says (the scanned folder, or its one line in the marked place), '
                 'under exactly the name `{unit}`: the office looks for that unit in the self-check. '
                 'If the unit names other units (a stage its enemies, a battery its experiments), use only units the product already lists (THE PRODUCT NOW, in your context): never name one that is not there. '
                 'Write the unit\'s own known-answer check with it, as the interface says and as the item states it: the control inputs and the values a correct unit gives; the self-check runs it. '
                 'The unit is whole: its behaviour, its look and its sound are all yours and all in this file, using the base\'s theme helpers; do not wait for a teammate\'s unit and do not leave a part to one. '
                 'A rich unit is 100 to 300 lines. If the core lacks something this unit needs, add it to the core with small exact edits, without breaking the other units. '
                 'Do not edit an assembler (a stage list, a default battery, the sample data): its own item wires your unit in.')
ITEM_HOW_CORE = ('Make this ONE change completely, in the file named, with exact edits: find the place, change it, and keep every existing unit working. '
                 'If it changes what units must provide, update the interface document and the example unit in the same sitting.')
ITEM_EXERCISE_PAGE = ('open it with browser_test(page="<entry>?<the URL switches of the interface>", actions=[...]), send real keys or clicks (the play action holds the keys an expression returns from '
                      'window.__state() until a condition is true), and read window.__state() and window.__selfcheck(). '
                      'For a visible change, use inspect_frame=true on browser_test at the moment the user should notice it. '
                      'Compare what is visible at ordinary size with what the user needs to understand. Fix a missed cue and look again')
ITEM_EXERCISE_PROGRAM = ('run it with run_program (the published entry with arguments), with a seed and a small size, and read what it prints; a page the program writes (a report, a browser view) '
                         'is kept with run_program(args=[...], save_files=["<path it writes>"]) and opened with browser_test(page="run-output/<path>", actions=[...])')
ITEM_RULES = ('You build one content item of a product in one sitting. The request names the item; the context below has the customer brief, the content interface, the product\'s files and what it contains now.\n'
              'Read only what you need, write a new file in full with write_file, change an existing one with edit_file, exercise the result, fix it, report ready. '
              'Teammates are adding their own items to the same product at the same time. So: create new files freely; change a file that already exists only with edit_file(pattern=<exact text>, '
              'replacement=<new text>), one small exact edit at a time; never rewrite a whole file you did not create in this run. If an edit says its pattern was not found, read the file again: '
              'someone changed it. '
              'A tool error tells you what to change: read it and act on it. '
              'Programs run without any network, localhost included: code that talks to a server takes its transport as a parameter, and its check passes a fake one; never try to open a socket in a check. '
              'When the self-check fails after your change, your change is the first suspect; if another unit is broken by someone else\'s work, say so in report_progress(status="blocked", blocker=...).\n')
OFFICE_SUBMIT_SUMMARY = 'Submitted by the office: the run used its {turns} turns without reporting ready, and the product\'s self-check passes on what is saved.'
OFFICE_SUBMIT_NEXT = 'The check of the whole build measures it.'
OFFICE_SUBMITTED = '#{id}: its run used all {turns} turns without reporting ready, so the office ran the product\'s self-check on what is saved; it passes, and the item is in.'
OFFICE_SUBMIT_FAILED = 'The office ran the product\'s self-check on what is saved: {why}'
SELFCHECK_EXCUSED = ('#{id} is done on its own units. Units failing in a file a teammate is writing right now ({units}) are theirs to finish: their report cannot pass while they fail ({tasks}). '
                     'The check of the whole build measures what is left.')
SELFCHECK_FAILED = ('The product\'s self-check does not pass, so this is not ready yet. {why}\nOutput:\n{output}\n'
                    'Fix it and call report_progress(status="ready") again.')
SELFCHECK_MISSING = (f'{SELFCHECK_FILE} is missing or cannot be read ({{why}}). ' + SELFCHECK_HOW + '. Write it (the base owns it), then report ready again.')
SELFCHECK_LOST = 'These units were listed before your change and are gone now: {units}. Put them back: your edit removed or broke their registration.'
SELFCHECK_EMPTY = 'It reports ok but lists no unit. The base ships one working example of each kind of content, and the self-check lists every registered unit by kind.'
BASE_DONE = '#{id} “{title}”: the base is built and its self-check passes ({count} unit(s)). Riley now uses it as a whole; what she finds goes into the first round.'
ITEM_DONE = '#{id} “{title}” is in the product: the self-check passes and lists {count} unit(s){added}.'
OUTSIDE_ITEM = ('{path} already exists and this run did not create it. Change an existing file with edit_file(pattern=<exact text>, replacement=<new text>): teammates are editing the same product now, '
                'and write_file would overwrite their work.')
EXACT_EDITS = ('While teammates edit the same product, change a file with edit_file(pattern=<exact text as it is in the file now>, replacement=<new text>), one match at a time: '
               'line numbers, regular expressions, replace_all and diffs can land on text someone else just changed. Read the file again and send the exact text.')
STALE_EDIT = ('{path} changed since you last read it: a teammate edited it. Read it again with read_file, then send your edit against the text as it is now.')
PROTECTED_CHECK = (f'{SELFCHECK_FILE} tells the office how to check the product and belongs to the base: an item does not change it. '
                   'If the self-check itself is wrong, say so with report_progress(status="blocked", blocker=...).')
SELFCHECK_NO_UNIT = ('It does not list this item\'s unit: a {kind} named `{unit}`. It lists for that kind: {seen}. Register the unit under exactly that name, as the content interface says, '
                     'so that the self-check lists it and runs its check, then report ready again.')
ITEM_MOVED = 'The item\'s file changed while the self-check was running, so that result is not for the file as it is now. Report ready again.'
ITEM_CHANGED = 'Its file changed after its self-check passed; the next run reports it ready again.'
OTHER_ITEM = '{path} is the new file of #{id} ({owner}), which is being built now. Leave it to its builder.'


def selfcheck_spec(text):
    """What selfcheck.json asks the office to run: dict(run=command) or dict(page=path, call=expression). Raises ValueError saying what is wrong."""
    try: data = json.loads(text)
    except ValueError as exc: raise ValueError(f'not valid JSON: {exc}')
    if not isinstance(data, dict): raise ValueError('it must be a JSON object')
    run, page, call = (str(data.get(k) or '').strip() for k in ('run', 'page', 'call'))
    if run and not page: return dict(run=run)
    if page and not run:
        if '://' in page or page.startswith('/') or '..' in PurePosixPath(page.split('?')[0]).parts: raise ValueError('"page" is a path inside the project, for example index.html')
        return dict(page=page, call=call or 'window.__selfcheck()')
    raise ValueError('it needs either "run" (a program) or "page" with "call" (a page)')


def parse_selfcheck(output):
    """The self-check's result from what it printed or returned: dict(ok, units, failed). Raises ValueError saying what is wrong.
    A program may print other lines: the last JSON object that has "ok" is the result."""
    data = output if isinstance(output, dict) else None
    if data is None:
        text, at, decoder = str(output or ''), 0, json.JSONDecoder()
        while True:
            at = text.find('{', at)
            if at < 0: break
            try: candidate, end = decoder.raw_decode(text[at:])
            except ValueError: at += 1; continue
            if isinstance(candidate, dict) and 'ok' in candidate: data = candidate
            at += end                                         # past the whole object: what it contains is not a result of its own
    if data is None: raise ValueError('it did not print or return a JSON object with "ok". Expected: ' + SELFCHECK_SHAPE)
    units = data.get('units')
    if not isinstance(units, dict) or not all(isinstance(v, list) for v in units.values()):
        raise ValueError('"units" must be an object of kind → list of unit names. Expected: ' + SELFCHECK_SHAPE)
    units = {str(kind): sorted({str(u if not isinstance(u, dict) else u.get('name') or u.get('id') or u) for u in names}) for kind, names in units.items()}
    failed = [dict(unit=str(f.get('unit') or f.get('name') or '?'), error=str(f.get('error') or f.get('reason') or '')[:300]) if isinstance(f, dict) else dict(unit=str(f), error='')
              for f in (data.get('failed') or [])]
    used = data.get('used') if isinstance(data.get('used'), dict) else {}
    used = {str(kind): sorted({str(u) for u in names}) for kind, names in used.items() if isinstance(names, list)}
    return dict(ok=data.get('ok') is True and not failed, units=units, used=used, failed=failed)


def plain(text):
    """A name reduced to its letters and digits, to match a unit with the item that builds it ('sparkSkater', 'spark-skater.js', 'Spark Skater')."""
    return re.sub(r'[^a-z0-9]', '', str(text).lower())


def same_name(unit, names):
    """The unit carries one of these (already plain) names, or one of them carries the unit's."""
    u = plain(unit)
    return bool(u) and any(n and (u in n or n in u) for n in names)


def digest(path):
    """A file's content hash, or '' when it cannot be read."""
    try: return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError: return ''


def kind_key(kind):
    """A kind's name whatever its number: 'enemies' and 'enemy', 'bosses' and 'boss', 'queries' and 'query' are the same kind."""
    k = plain(kind)
    return k[:-3] + 'y' if k.endswith('ies') else k[:-2] if k.endswith(('sses', 'xes', 'ches', 'shes')) else k[:-1] if k.endswith('s') and not k.endswith('ss') else k


def known_kind(kind, kinds):
    """The kind as the product's registries name it ('experiments' for 'experiment'), or '' when no registry has that name."""
    return next((k for k in kinds if kind_key(k) == kind_key(kind)), '')


def unit_names(units):
    """Every unit as 'kind/name', sorted."""
    return sorted(f'{kind}/{name}' for kind, names in (units or {}).items() for name in names)


def lost_units(before, after):
    return sorted(set(unit_names(before)) - set(unit_names(after)))


def inventory_line(units, used=None):
    """The inventory in one line: '3 enemies (drone, skater, miner); 1 boss (warden)', and what the default run does not reach."""
    if not units: return 'nothing yet'
    line = '; '.join(f'{len(names)} {kind} ({", ".join(names[:12])}{", …" if len(names) > 12 else ""})' for kind, names in sorted(units.items())) or 'nothing yet'
    idle = sorted(set(unit_names(units)) - set(unit_names(used))) if used else []
    return line + (f'. Registered but not reached by the default run: {", ".join(idle[:12])}' if idle else '')


CORE_KINDS = ('core', 'fix')
# Titles of items that exist to prove something (rooms of 13 December: "Default itinerary whole-run reachability", "Independent
# six-task scoring controls", "Inspectable comparison quality fixtures", "… natural wave coverage"). A test suite is product
# work and keeps its name ("regression suite", "tests for …").
PROOF_WORDS = re.compile(r'\b(prov(e|es|ing)|proof|verif\w*|demonstrat\w*|re-?test\w*|replay\w*|reachab\w*|coverage|evidence|inspect\w*|independent\w*|captured?)\b', re.I)


def object_row(required, **fields):
    """Make the tool's wire contract explicit. Some providers infer list[dict] as a string array."""
    properties = {name: ({'type': spec} if isinstance(spec, str) else spec) for name, spec in fields.items()}
    return dict(type='object', properties=properties, required=required.split(), additionalProperties=False)


PLAN_ROW = object_row('title kind owner file build', title='string', kind='string',
                      owner=dict(type='string', enum=list(BUILDERS)), file='string', build='string', unit='string',
                      after=dict(type='array', items={'type': 'string'}))
CHECK_ROWS = {
    'brief': object_row('n status observed', n='integer', asks='string', status=dict(type='string', enum=['works', 'fails', 'not observed']), ok='boolean', observed='string'),
    'items': object_row('id status observed', id='integer', observed='string',
                        status=dict(type='string', enum=['as written', 'thin', 'missing', 'not observed'])),
    'defects': object_row('title where steps severity', title='string', where='string', steps='string',
                          severity=dict(type='string', enum=['high', 'medium', 'low'])),
    'thin': object_row('what measured expected', what='string', measured='string', expected='string'),
    'expert': object_row('test status observed', test='string', status=dict(type='string', enum=['works', 'fails', 'not observed']), observed='string'),
}


def retry_advice(task, runs):
    """Tell the planner when three attempts in a row produced neither a change nor a solution.
    Keep the assignment live. Diagnostics can lead to recovery even without any edits."""
    if not task: return ''
    history = [r for r in runs if r.get('kind') == 'task' and r.get('task_id') == task['id'] and r.get('finished')]
    changes = {'write_file', 'edit_file', 'move_file', 'delete_file', 'publish_preview', 'publish_program'}
    count = tokens = 0
    for r in sorted(history, key=lambda x: x.get('created', ''), reverse=True):
        if r.get('agent') != task.get('owner') or (r.get('task_submission') or {}).get('status') != 'blocked': break
        if any(e.get('kind') == 'tool_result' and e.get('name') in changes and e.get('text') and
               not str(e['text']).lstrip().lower().startswith(('error', 'tool error', 'exception', 'traceback')) for e in r.get('trace', ())):
            break
        count += 1
        tokens += (r.get('usage') or {}).get('input_tokens', 0)
    if count < 3: return ''
    return (f'\n#{task["id"]} has {count} consecutive blocked attempts by {task["owner"]} with no recorded file or publication change '
            f'({tokens:,} owner input tokens). Inspect prior evidence with task_experiments. Identify a new method, input, capability '
            'or owner before resuming. Keep the requested outcome open until it has evidence.')


def decode_row(row):
    """Handle a row encoded according to the former string schema, then validate it as usual."""
    if isinstance(row, str):
        try:
            return json.loads(row)
        except ValueError:
            pass
    return row


def check_items(items, open_files, exists, owners=BUILDERS, kinds=(), planned=(), writers=None, units=None, reserved=()):
    """Split plan_items' list into (accepted, refusals), accepted in an order in which every item comes after what it
    waits for. `open_files` are the new files of items that are not done; `exists(path)` says whether a project file is
    already there; `kinds` are the kinds the product's registries have (empty: not known yet); `planned` are the titles
    of items already on the board; `writers` maps an existing file to the title of the open core item or fix that is
    changing it. A unit names a new file; a core item or a fix (CORE_KINDS) names the existing file it changes, and two
    of them on one file are done one after the other. An accepted item is dict(title, kind, owner, file, build, after),
    where `after` holds titles of this call or of the board. `units` is what the product already registers and
    `reserved` the (kind, unit) of unit items still open: a unit that is already there or already planned is not planned
    again (to improve it: a core item on its file)."""
    if not isinstance(items, list): raise ValueError('items must be a list of objects: {title, kind, owner, file, build}; an empty list when the base already covers the brief.')
    if len(items) > PLAN_LIMIT: raise ValueError(f'At most {PLAN_LIMIT} items in one call; send the rest in a second call.')
    accepted, refused, files, titles, writers, claimed = [], [], {f.lower() for f in open_files}, set(), {k.lower(): v for k, v in (writers or {}).items()}, set()   # paths compare case-folded: two spellings are one file on this machine
    for index, raw in enumerate(items, 1):
        raw = decode_row(raw)
        if not isinstance(raw, dict): refused.append(f'item {index} is not an object'); continue
        title, kind, owner, path, build = (str(raw.get(k) or '').strip() for k in ('title', 'kind', 'owner', 'file', 'build'))
        label = title or f'item {index}'
        path = posixpath.normpath(path.replace('\\', '/')) if path else ''
        core = kind.lower() in CORE_KINDS
        named = kind.lower() if core else known_kind(kind, kinds) if kinds else kind
        after = [str(x).strip() for x in (raw.get('after') or []) if str(x).strip()] if isinstance(raw.get('after'), list) else []
        unit = '' if core else (str(raw.get('unit') or '').strip() or PurePosixPath(path).stem)
        taken = {(kind_key(k), plain(n)) for k, names in (units or {}).items() for n in names} | {(kind_key(k), plain(n)) for k, n in reserved} | claimed
        why = ('it has no title' if not title else 'it has no kind' if not kind else
               f'“{kind}” is not a kind of the content interface (the product has: {", ".join(sorted(kinds))}; or "core", or "fix")' if not named else
               f'its owner must be one of {", ".join(owners)}' if owner not in owners else
               'it has no file' if not path or path == '.' else 'its file must be a path inside the project' if path.startswith('/') or path.startswith('..') else
               f'{path} does not exist: a core item or a fix names the existing file it changes' if core and not exists(path) else
               f'{path} already exists: a unit is a new file (to improve what is there, plan a core item on that file)' if not core and exists(path) else
               f'{path} is already the new file of another open item' if path.lower() in files else
               f'a {named} named “{unit}” is already in the product or already planned: a unit is new (to improve the one that is there, plan a core item on its file)' if not core and named and (kind_key(named), plain(unit)) in taken else
               'another item has the same title' if title.lower() in titles or title.lower() in {t.lower() for t in planned} else
               PROOF_ITEM if PROOF_WORDS.search(title) else
               'its build text must say exactly what it is and does, with numbers (at least two sentences)' if len(build) < 60 else '')
        if why: refused.append(f'“{label}”: {why}'); continue
        if core:
            if path.lower() in writers: after = after + [writers[path.lower()]]      # one writer at a time for a file that exists
            writers[path.lower()] = title
        else: files.add(path.lower()); claimed.add((kind_key(named), plain(unit)))
        titles.add(title.lower())
        accepted.append(dict(title=title, kind=named, owner=owner, file=path, build=build, after=list(dict.fromkeys(after)), unit=unit))
    # What an item waits for must be in this plan or on the board; an item that waits for a refused one is refused with it.
    known = {t.lower() for t in planned}
    while True:
        here = {a['title'].lower() for a in accepted}
        lost = [a for a in accepted if any(x.lower() not in here and x.lower() not in known for x in a['after'])]
        if not lost: break
        for a in lost:
            missing = next(x for x in a['after'] if x.lower() not in here and x.lower() not in known)
            refused.append(f'“{a["title"]}”: it waits for “{missing}”, which is not in this plan'); accepted.remove(a)
    ordered, placed = [], set(known)
    while accepted:
        ready = [a for a in accepted if all(x.lower() in placed for x in a['after'])]
        if not ready:
            for a in accepted: refused.append(f'“{a["title"]}”: it waits for an item that waits for it')
            break
        for a in ready: ordered.append(a); placed.add(a['title'].lower()); accepted.remove(a)
    return ordered, refused


# ---- The check of the whole build -------------------------------------------------------------------------------
# After each round Riley uses the build as the customer would and reports what she measured. Nothing is sent back
# whole: what she finds becomes items of the next round. A clean check, or the check of the last round, is what the
# customer is shown as the final. (Published evidence, untracked/office-recovery/evidence.md: the largest measured gain
# in multi-agent systems came from one check of the result against the task's objective; a reviewer of the same model
# approves what it is asked to judge and reports what it is asked to count.)
MAX_ROUNDS = 100                # the default cap on rounds of items (the owner, 22 December: a cap of eight made no sense; 100 by default, any N per room, or none): a room ends
                                # when its build is settled or the customer's delegate finds it enough, and only otherwise at its cap, delivered with its limits
ROUNDS_LINE = 'THIS ROOM\'S ROUNDS: {cap}. A round ends with a check of the whole build; the room ends when the build is settled or the delegate finds it enough, not at a count.\n'
ROUNDS_CAP = 'at most {n} round(s) of items, then the last checked build is delivered with its limits'
ROUNDS_NONE = 'no cap on rounds'
ROUNDS_SET = 'The cap on rounds of this room is now {what}.'
# How far a room takes its product (project['level'], chosen when the room is created and changeable in Room settings).
# The same flow at three depths: how many rounds, whether a clean check is still followed by a round of improvement,
# whether the specialists are heard before a round is planned, how full a round is, and how much the check must show.
#   rounds:  rounds of items before the build is presented as it is
#   improve: after a clean check with a round left: 'never' (present it), 'findings' (a round when the check found
#            something thin or wrong), 'always' (a round every time: the specialists say what would raise the product)
#   expert, works: expert tests a check must report, and how many must have been seen working for a clean check
LEVELS = {
    'prototype': dict(label='Prototype', rounds=2, improve='never', critique=False, items='between 4 and 10 items', most=10, expert=3, works=2,
                      hint='A first working version that shows the idea end to end. One round of content, one check.',
                      says='a PROTOTYPE: the smallest version that shows the idea working end to end. Build only what the brief needs to be tried; one round of content, then a check; no polish.'),
    'standard': dict(label='Standard', rounds=MAX_ROUNDS, improve='findings', critique=True, items='between 10 and 24 items', most=24, expert=3, works=2,
                     hint='A complete product that does everything the brief asks. Rounds while its check finds something thin or wrong, up to the room\'s cap (100 by default, or none).',
                     says='a STANDARD product: complete, doing everything the brief asks, and improved while its check finds something thin or wrong.'),
    'full': dict(label='Full', rounds=MAX_ROUNDS, improve='always', critique=True, items='between 20 and 30 items', most=30, expert=5, works=4,
                 hint='A fully featured, polished, competitive product. Rounds until the customer\'s delegate finds it enough, up to the room\'s cap (100 by default, or none): after every checked build the specialists say what would raise it, technically, visually and in use.',
                 says='a FULL product: fully featured, fully tested, polished and competitive with what professionals ship. Every round is used: after each checked build the specialists say what '
                      'would most raise it technically, in its design and visuals, and in how it is to use or play, and the team builds that. Its own automated tests, its performance and its '
                      'robustness are part of the product.'),
}
DEFAULT_LEVEL = 'standard'
LEVEL_LINE = 'THE LEVEL THE CUSTOMER ASKED FOR: {says}\n'


# What a level asks beyond its rounds. rank: to compare two levels. least: the checked rounds before an empty plan can
# send the build out. seen: the share of the brief's lines a check must have seen working to be clean.
for _name, _more in (('prototype', dict(rank=0, least=0, seen=(2, 3), parts=False)), ('standard', dict(rank=1, least=0, seen=(2, 3), parts=False)), ('full', dict(rank=2, least=3, seen=(5, 6), parts=True))):
    LEVELS[_name].update(_more)


def level(name):
    """The settings of a level; a room saved before levels existed is a standard room."""
    return LEVELS.get(name) or LEVELS[DEFAULT_LEVEL]


def level_name(name):
    return name if name in LEVELS else DEFAULT_LEVEL
CHECK_USES = 6                  # real uses of the product (browser tests, program runs) before a check may be reported
CHECK_PART_LINES = 5            # a check in parts: about this many lines of the brief in one run
TEAMMATE_WAITS = 6              # times the office runs the self-check again while a teammate is changing the file a failing unit is named in
TEAMMATE_WAIT = 20              # seconds between two of them
CHECK_PART = ('THIS CHECK IS MADE IN {n} RUNS, each a fresh look at a part of the product. THIS RUN IS PART {k}: {what}. Report only on that: the rest belongs to the other runs. '
              'Go deep rather than wide: for each line, every part it names, with the switches, fixtures and accelerated play the product offers.\n')
CHECK_PART_LINES_ONLY = 'lines {lines} and the {items} item(s) listed below; no expert test in this run (pass expert=[])'
CHECK_PART_HARD = 4             # at most this many lines the last check could not observe get a run of their own
CHECK_PART_HARD_LINE = ('line {lines} alone, which the last check could not observe, and the {items} item(s) listed below: this whole run is for observing that line (the entry\'s URL switches, '
                        'the invulnerable switch, play to the ending with step, the print step); report it works or fails, and "not observed" only for what no tool can observe (sound is observed with the listen step: loudness, silence, events, a fingerprint per stage); '
                        'no expert test in this run (pass expert=[])')
CHECK_PART_EXPERT = ('no numbered line and no item (pass brief=[] and items=[]): the customer\'s first use, the whole product used from its start to its end, what a first-time user '
                     'stumbles on, and the expert tests (steps 1, 4, 5 and 6)')
CHECK_SEEN = '   [the check of round {round} said {status}: {observed}]'
CHECK_PART_LOST = 'Part {k} of the check of round {round} ended twice without a report: its lines count as not observed.'
CHECK_PART_AGAIN = 'Part {k} of the check of round {round} ended without a report; Riley takes it once more.'
CHECK_PART_DONE = 'Check of round {round}, part {k} of {n} reported ({ok} of {asked} lines seen working). Riley goes on with part {next}.'
CHECK_PLAY = ('When you play by a policy: a game lost says nothing about the product if the policy did not play. Read the state and move: toward what must be hit or collected, away from '
              'what hurts, using everything the game gives (dash, bombs, charge); look often (10 ticks a step is a player, 30 is not). Report how far it got, how it ended, and how many keys it pressed. '
              'A policy that dies before the first target appears is to be changed, not reported.\n')
CHECK_TOOLS = frozenset({'read_file', 'list_files', 'search_files', 'browser_test', 'run_program', 'run_check', 'render_file', 'finish_check'})
CHECK_TITLE = 'Check of the whole build, round {round}'
BASE_CHECK_TITLE = 'Check of the base'
BASE_ROUND = 0                  # the check of the base: before any round of items
CHECK_CRITERION = 'Every sentence of the customer brief and every item of the round is reported with what was observed when the product was used'
CHECK_RULES = ('You check a whole product by using it, as the customer would. You did not build it and you do not fix it. '
               'You report measurements: what you did, what you saw, with numbers. A statement with no observation behind it does not count, and "it looks fine" is not an observation. '
               'Use the product through its real entry with real input; the quick ways to reach any part (URL switches and window.__state() for a page, a seed and a small size for a program) are '
               'in the content interface below. Read the code only to find how to reach something or to locate a defect you observed.\n')
CHECK_BASE_NOTE = ('THIS IS THE BASE: the central journey of the product on a minimal case, before the rest is planned. Judge each line on that: a line works when the journey does it on the '
                   'minimal case (one stage where the brief wants five, one example of each kind). What the brief names and the base does not have yet (number, depth, and the screens, modes or '
                   'systems its README lists under "' + BASE_GAPS_TITLE + '") is work for the coming rounds: list it under thin, never as a failure. A line fails when the central journey itself '
                   'does not do it. Report every defect you find in one go: the base is not sent '
                   'back to its builder; your findings become the first fixes. Rate a defect high only when it stops the central journey (the product does not open, its content does not '
                   'register, or its central action cannot be completed): the content waits for the fix of a high defect, of a line that fails and of an expert test that fails, '
                   'and you replay the base once that fix is in. An expert test at the base tests the central journey on the minimal case; a test that needs the whole product (win the whole race, every stage, the music of every world) is not a test of the base: write what it would need under thin.\n')
CHECK_REPLAY = 'FOUND BY THE PREVIOUS CHECK (replay each of these first; one that is still there is a defect of this build, under the same title):\n{lines}\n'
CHECK_REQUEST = ('BUILD CHECK{round}. The team finished a round of work; use the build now and report what you measure.\n'
                 '{level}{base}'
                 'What the product says it contains (its self-check): {inventory}\n'
                 'What the product must do (report on EVERY line, with its number):\n{criteria}\n'
                 'Items built since the last check:\n{items}\n\n'
                 'Do this, in order:\n'
                 '1. The customer\'s first use: follow the README or the first screen exactly as written and say what happens.\n'
                 '2. Line by line: for each numbered line, make the product do it and note what you observed (counts, times, values, what was on screen or printed). '
                 'A line is about what the customer gets: judge whether the product does it, by any means you have, whatever tool or procedure the line may name.\n'
                 '3. Each item of the round: reach it in the product\'s default run (a switch may take you there faster), make it do what its text says, and note the measurement. '
                 'An item the default run never reaches is missing for the customer; an item you cannot tell apart from another is thin.\n'
                 '4. {whole}\n'
                 '5. Look for what a first-time user would stumble on: a dead end, a crash, a wrong result, a key or command that does nothing.\n'
                 '6. What an expert would test before trusting this product: at least {expert} tests of whether it does what it is FOR, each on a case where the right answer is known and not trivial, '
                 'and none of them a repeat of a line above. A measurement must show an effect on an input that has it and none on one that has not; a game must be winnable by playing, without an '
                 'assist (drive it with the play action and say how it ended; a game too long to play in real time is played with step, the product\'s own way to advance its clock, '
                 'e.g. {{"action":"play","expression":...,"until":...,"step":"__step(30)"}}: the same rules, faster; invulnerability or skipping a stage is an assist and proves nothing; a product played in turns or by clicks is played to its end by ONE evaluate that reads its state and takes '
                 'its own actions, the buttons or its documented action function, in a loop, following a sensible policy, and returns how it ended and in how many turns); a search or computation must be right on a case you worked out by hand that is larger than the sample. '
                 'Run each test and report it under expert.\n'
                 'Use the product at least {uses} times with distinct inputs. Open the published entry or run its program. '
                 'You can also inspect files kept by your own program runs. Report failed attempts as findings. Then call finish_check:\n'
                 '- brief: one entry per numbered line above: {{"n": its number, "status": "works" or "fails" or "not observed", "observed": what you measured}}. '
                 'A line often names several things (a count, a mode, an ending): it works only when EVERY one of them has been seen working; if one is absent or wrong the line fails, and if one '
                 'could not be seen the line is not observed and you name that part. "24 missions" seen as 25 cards is not 24 missions flown: say what you flew. '
                 'Where a line shows what the last check saw, that part is seen unless this round changed it: say "seen in round N" for it, spend this run on what was NOT seen, and '
                 'the line works once every part has been seen, in this check or an earlier one. '
                 'works: you saw the product do what the line asks. fails: you saw it do something else, or not do it: say what happened. '
                 'not observed: you tried and the tools here cannot show it (a live service while the network is off, how something sounds, a whole run too long to drive): say what you tried. '
                 '"I did not try", "not independently inspected" or "only the team\'s own test checked it" is not a result: try it yourself, then say works or fails;\n'
                 '- items: one entry per item above: {{"id": ..., "status": "as written" or "thin" or "missing" or "not observed", "observed": the measurement that shows it}}. '
                 'as written: what you saw of it does what its text says. thin: you saw it do LESS than its text says, or you cannot tell it apart from another: say what is less. '
                 'missing: the default run never reaches it. not observed: you could not reach it or see enough of it. An item you saw working in part and did not finish looking at is '
                 '"as written" with what you saw, or "not observed": never "thin". thin is work for the team;\n'
                 '- defects: {{"title": ..., "where": the screen, command or file, "steps": how to see it, "severity": "high" (the customer cannot finish, or gets a wrong result) or "medium" or "low"}};\n'
                 '- expert: at least {expert} entries {{"test": what an expert would check, "status": "works" or "fails" or "not observed", "observed": what you ran and measured}}. '
                 'works: the test gave the right result. An attempt that did not reach its goal (a game not won, a run that timed out) is "not observed", or "fails" when the product is the reason: '
                 'never "works";\n'
                 '- thin: what a demanding customer would find too little IN THE PRODUCT (too few, too short, hard to tell apart): {{"what": ..., "measured": the count or duration you measured, '
                 '"expected": what the brief deserves}}. Never list here what you did not get round to checking.\n'
                 'What fails, every defect and what is thin become the team\'s next round of work; what you could not observe is told to the customer as a limit and is nobody\'s work. '
                 'So be exact about which is which.')
CHECK_OBSERVE = ('This report is not taken yet: {n} entr{y} "not observed": {lines}. Try each one now with the tools you have: the published entry and its URL switches (browser_test page="<entry>?<switches>"), '
                 'a seed and a small size, run_program with save_files and browser_test(page="<saved_as>") for a page the product writes, run_check for the product\'s own tests or a file you want to compare. '
                 'Then report again: works or fails for what you could see. Only what no tool here can show at all stays "not observed".')
CHECK_WHOLE_PAGE = ('The whole product once: from the first screen to the end and say how long it took. For anything that reacts in real time (a game), drive it with browser_test\'s play action: '
                    'its expression reads window.__state() and returns the keys to hold now (follow the target, dodge, fire), and it runs until the ending; use the invulnerable switch for one full run, '
                    'then play the first part without it.')
CHECK_WHOLE_PROGRAM = ('The whole product once: every command the brief names, in the order a user would run them, on the shipped sample or defaults, and say what each printed or wrote '
                       '(a page it writes: run_program(args=[...], save_files=["<path>"]) keeps it, browser_test(page="run-output/<path>", actions=[...]) opens it: look at it and use it); '
                       'then check two results by hand or against a case whose answer you know (a perfect and a random input, a planted duplicate, a corrupted file).')
CHECK_FEW_USES = ('You have used the product {done} time(s) in this run. Use the published page, its program or outputs kept in this run. '
                  'Only distinct successful uses can support a clean result. '
                  'Use it at least {uses} times, covering every line and every item, then report.')
CHECK_UNCOVERED = 'Report on every line the product must do; missing: {lines}. Give each its number in "n".'
CANDIDATE_QUESTION = ('After {rounds} checked round(s) the build does not yet do everything asked. It is in the Prototype screen as Riley last checked it. Still open: {limits}. How should we go on?')
CANDIDATE_CHOICES = ('Accept it as it is', 'Continue with another round on these points', 'Stop here')
DELIVERED_AFTER_ROUNDS = ('The rounds of this room are used up. The build Riley checked in round {round} is delivered as it stands, with what is still open told as known limits: {limits}. The customer is not asked how to go on; they can write at any time.')
COPY_CHECK_AGAIN = ('The rounds are used up and no measured copy of the last build can be delivered (the copy failed, changed, or the requirements changed since it was measured): Riley checks the build again so that the build delivered is one she measured.')
NO_COPY_KEPT = ('No measured copy of the build could be kept after two more checks: nothing is delivered. The team has stopped; the customer can write at any time.')
SETTLED = ('The build of round {round} is settled: its check found no defect and no failing line (only lines nobody could observe here), and the customer\'s delegate asked nothing of it '
           'twice in a row. It goes to the customer as the final, with what could not be observed told as a known limit.')
DELIVERED_FINAL_KEPT = ('The rounds of this room are used up and this build is delivered to the customer as it stands, with its limits: the team does not cancel or replace it. The customer decides on it; they can write at any time.')
PLAN_AFTER_DELIVERY = ('The rounds of this room are used up and the build Riley checked last is delivered to the customer with its limits. Nothing more is planned unless the customer asks for it.')
CANDIDATE_SHOWN = 'The build of round {round} is shown to the customer as a candidate with what is still open; the team waits for their decision.'
BASE_CHECK_OPENED = 'The base is built. Riley now uses it as a whole and reports what she measures; the first round is planned from that.'
CHECK_OPENED = 'Round {round} is built ({count} item(s)). Riley now uses the whole build and reports what she measures; the next round is planned from that.'
CHECK_CLOSED = 'Check of round {round}: {ok} of {asked} things the brief asks for work, {fails} fail, {unseen} could not be observed; {defects} defect(s) ({high} high); {thin} thin or missing. {then}'
CHECK_MOVES = 2                 # times a check is made again because the files changed under it; after that it is treated as a check without a report
CHECK_MOVED = ('The files changed while Riley checked round {round}: a teammate was writing, so what she measured is not the build as it stands. '
               'The check is made again when nobody is writing, and it does not count against her.')
CHECK_NO_REPORT = 'The check of round {round} ended without a report ({why}). The round is treated as checked with nothing measured; the next round or the final goes on.'
BASE_FINDINGS = ('WHAT THE CHECK OF THE BASE FOUND (Riley):\n{lines}\n'
                 'Every defect and every line that fails is a fix or a core item of this first round, beside the content; what is listed as thin is what the content of this round is for.\n')
BASE_GAPS = ('What the base left out is listed in README.md under "' + BASE_GAPS_TITLE + '": every entry is work of this first round, a unit where a registry takes it and a core item otherwise, '
             'spread over Linus, Ada and Mara so that they build at the same time.\n')
BASE_FINDINGS_HIGH = ('THE CENTRAL JOURNEY IS STOPPED: {points}. The fix goes first: plan it as a fix or core item with no "after". Everything else you plan waits until it is in the product '
                      'and Riley has replayed the base.\n')
BASE_REPLAYS = 2                # replays of a base whose central journey was stopped: the fix goes back once, then the content starts
BASE_REPLAY_TITLE = 'Replay of the base'
BASE_HOLD_REPLAY = 'The fix of the base is in ({fixes}). Riley replays what stopped the central journey before the content starts.'
BASE_HOLD_RELEASED = 'The central journey of the base works. {n} item(s) that waited start now.'
BASE_HOLD_UNVERIFIED = ('The replay of the base did not show whether what stopped the central journey is fixed ({why}): {points}. It is NOT verified. The content starts so that the room '
                        'does not stop on it; the next check replays it first.')
CRITERIA_KEPT = ('The product criteria are the customer\'s lines: they would go from {before} to {after}. In this project they are not merged, shortened or dropped in a board review: Riley reports on '
                 'each line, and a bundle of five things reads as done when one of them is. Resend all {before} lines as they are (you may add lines). What the customer no longer wants is '
                 'changed with them, in a conversation.')
CRITERIA_RESTORED = 'The product criteria are the customer\'s lines: the {first} first recorded are back in place of the {now} they had been merged into. Riley reports on each of them.'
BASE_HOLD_AGAIN = 'The replay of the base still shows what stopped the central journey: {points}. The fix goes back to its builder once; the content keeps waiting.'
BASE_HOLD_GIVEN_UP = ('The replay of the base still shows what stopped the central journey after a second fix: {points}. The content starts so that the room does not stop on it; '
                      'the check of the round reports it again.')
BASE_FIX_AGAIN = ('RILEY REPLAYED THE BASE AFTER YOUR FIX AND IT STILL FAILS: {points}. Reproduce it yourself from the entry point (browser_test or run_program), fix the cause, '
                  'see it work, then report ready.')
CHECK_REPLAY_BASE = 'THIS IS A REPLAY OF THE BASE after a fix; the content waits for it. First replay exactly what stopped the central journey:\n{lines}\nThen judge the base as below.\n'
PLAN_FINDINGS_LEFT = ('This plan leaves {n} finding(s) of the last check without an item: {points}. A defect stays in the product until a fix item names it, and a unit the default run never '
                      'reaches is missing for the customer until an item puts it there (the campaign, schedule or list that uses it); a change the customer\'s delegate asked for stays asked until an item '
                      'names the very thing she saw, and a line of the brief that fails stays failing until an item builds what it asks (name it in the item\'s title or build). Add those items and call plan_items again with the whole '
                      'round; call it again as it is only if a finding is wrong or is covered under another name.')


def _words(text):
    return {w for w in re.findall(r'[a-z0-9]+', str(text).lower()) if len(w) >= 5}


def uncovered_lines(report, items):
    """The brief's lines the last check found failing that no item of a plan names (by words, asked once): a full room planned three and seven items
    at rounds 4 and 5 while thirteen lines of seventeen failed (Lunar · art 3, 22 December), and the campaign the lines ask for was never planned."""
    plan = set()
    for i in items: plan |= _words(str(i.get('title')) + ' ' + str(i.get('build')))
    out = []
    for l in (report or {}).get('brief') or []:
        if line_state(l) != 'fails': continue
        w = _words(l.get('asks'))
        if w and len(w & plan) < min(3, len(w)): out.append(f'line {l.get("n")} fails, ' + str(l.get('asks'))[:120])
    return out


def uncovered_changes(verdict, items):
    """The delegate's changes on the last build that no item of a plan names (by words, asked once): three Lunar rooms heard "the rocket stays at the pad with
    zero altitude while a log dominates" at every verdict, and no wide round ever carried an item for it."""
    plan = set()
    for i in items: plan |= _words(str(i.get('title')) + ' ' + str(i.get('build')))
    out = []
    for c in (verdict or {}).get('changes') or []:
        w = _words(c)
        if w and len(w & plan) < min(3, len(w)): out.append('her change, ' + str(c)[:140])
    return out


def uncovered_findings(report, titles, items):
    """Defects of a check, and items it found missing from the default run, that no item of a plan names. A match is by
    words, so it is asked for once and never enforced: a finding fixed under another name is the planner's to say."""
    plan = set()
    for i in items: plan |= _words(str(i.get('title')) + ' ' + str(i.get('build')))
    out = []
    for d in report.get('defects') or []:
        w = _words(d.get('title'))
        if w and len(w & plan) < min(2, len(w)): out.append('defect, ' + str(d.get('title'))[:120])
    for i in report.get('items') or []:
        w = _words(titles.get(i.get('id'), ''))
        if i.get('status') == 'missing' and w and not w & plan: out.append(f'not in the default run, #{i.get("id")} {titles.get(i.get("id"), "")[:60]}')
    return out


PLAN_NUDGES = 6                 # board reviews started only because a round is due, before the office stops asking
PLAN_NUDGE_DELAY = 45           # seconds after Theo's last review before he is asked again
PLAN_NUDGE_BACKOFF = 20         # after PLAN_NUDGES asks, he is asked every PLAN_NUDGE_DELAY×this instead: a room never dies silently (The Hollow Crown stood 1 h after six refused plans)
PLAN_LAST_REFUSED = '\nYOUR LAST PLAN WAS REFUSED, in these words: “{text}”. Send a plan that answers them, in one call.\n'
PLAN_DUE = ('THE ROOM IS WAITING FOR YOUR PLAN. Nothing is being built or checked, and nobody else can move the project on. Every answer you asked for has arrived: read them '
            '(your conversations with Ada, Mara and Linus are above), then call plan_items in THIS review. Do not end it to wait for anything.\n')
PLAN_FINDINGS_OPEN = 'The check found {n} point(s) to work on: {points}. An empty plan leaves them in the product: plan the round that addresses them.'


def base_blocking(report):
    """What a check of the base found that stops the central journey: a high defect, a line of the brief that fails, an
    expert test that fails. The content waits for the fix of these, and for its replay."""
    out = [d['title'][:140] + (f' [{d["where"][:80]}]' if d.get('where') else '') + (f'. Steps: {d["steps"][:200]}' if d.get('steps') else '') for d in report.get('defects', []) if d.get('severity') == 'high']
    out += [f'“{str(l.get("asks", ""))[:110]}” fails: {str(l.get("observed", ""))[:220]}' for l in report.get('brief', []) if line_state(l) == 'fails']
    out += [f'an expert\'s test fails, {t["test"][:110]}: {t["observed"][:220]}' for t in report.get('expert') or [] if t.get('status') == 'fails']
    return out


def base_contract(context, criteria):
    """What a base task asks: Theo's own lines, at most BASE_MAX_CRITERIA, then the office's contract, each once. The
    same for a new base and for a revised one."""
    own = [c for c in criteria or [] if c not in BASE_CRITERIA]
    if len(own) > BASE_MAX_CRITERIA: raise ValueError(BASE_TOO_MUCH.format(max=BASE_MAX_CRITERIA, n=len(own)))
    text = re.sub(r'(?:^|\s+)[.!?]+$', '', str(context or '').replace(BASE_BRIEF, '').strip())   # what a revision left after the office's text
    return (text + '\n\n' if text else '') + BASE_BRIEF, own + list(BASE_CRITERIA)
PLAN_BASE_CHECK_FIRST = 'Riley is using the base as a whole; the first round is planned from what she reports. Plan when her check is recorded.'
PLAN_CHECK_OPEN = 'Riley is checking the whole build; the next round is planned from what she reports. Plan when her check is recorded.'
PLAN_FIX_FIRST = ('The check of the base found {n} thing(s) that stop the central journey: {points}. The content waits for the fix: put in this plan a fix or core item for each, with no "after"; '
                  'the other items start when those are in the product and Riley has replayed the base.')
PLAN_FIXES_HELD = ' {n} item(s) wait until the fix of the base ({fixes}) is in the product and Riley has replayed it.'
PLAN_TO_CHECK = ('No item planned. The base was judged on its minimal case only, so Riley now checks the build against the whole brief: it goes to the customer if that check is clean, '
                 'and what it finds is planned otherwise.')
PLAN_MORE_ROUNDS = ('This is a {label} room: the product goes to the customer after at least {least} checked rounds of work, and {done} are checked. Ask Ada, Mara and Linus '
                    '(consult_specialist) for the three changes that would most raise the checked build in their field, and plan the round that makes it better.')
PLAN_HEAR_FIRST = ('No specialist has been heard since the check of round {round}. Before planning, ask Ada, Mara and Linus (consult_specialist, one question each) for the three changes '
                   'that would most raise the checked build in their field, then call plan_items again with a round made of the findings and of their answers. '
                   'Call it again as it is only if they cannot answer.')
FINDINGS = ('WHAT THE CHECK OF THE WHOLE BUILD FOUND (Riley, round {round}):\n{lines}\n'
            'Plan this round from it: every defect is a fix item (in the file that has it), everything thin or missing is a unit or a core item that makes it as written or better, '
            'and every thing the brief asks for that fails is covered by an item. Items change the product. Never plan an item whose purpose is to prove, verify, re-test, measure or document '
            'something: checking is Riley\'s, on the whole build, after the round.\n')
FINDINGS_CLEAN = ('THE CHECK OF THE WHOLE BUILD WAS CLEAN (Riley, round {round}): nothing the brief asks for fails, and the build can go to the customer. Before it does, this is what the check found thin or wrong:\n{lines}\n'
                  'Plan a round that makes the product better on these points: a fix item for every defect, and a unit or a core item for everything thin or missing. Items change the product; '
                  'never plan an item to prove, verify, re-test or document something.\n')
FINDINGS_NONE = ('THE CHECK OF THE WHOLE BUILD WAS CLEAN (Riley, round {round}) and found nothing thin or wrong. The build can go to the customer: it does when you call plan_items with an empty list. '
                 'First decide with the specialists whether a round would make it clearly better.\n')
PLAN_TO_FINAL = 'No item planned after a clean check: the build Riley measured goes to the customer as the final.'
FINAL_EARLIER = ' A later round did not pass its check, so this is the build of round {round}, the last one measured clean.'
# Before a round is planned from a checked build, each specialist says what would most raise it in their field. A team is
# worth having when the product gets better than its first acceptable version: the check finds what is wrong, the
# specialists say what would make it good.
CRITIQUE = ('Before you plan, hear the specialists on this build, each once, with consult_specialist: Ada on how it looks, moves and sounds against her design{shots}; '
            'Mara on the variety and depth of its content against the brief; Linus on how it feels to use or to play, on its performance and on what is fragile. Ask each for the three changes that would most raise '
            'the product in their field, with specifics and numbers. This round is made of the check\'s findings and of their answers: a product that only meets its lines is the least the '
            'customer asked for, and the team is here to do better than that.\n')
CRITIQUE_SHOTS = ' (screenshots taken during the check, which she opens with read_file: {paths})'
AFTER_BASE = ('After the base, work on the product is planned with plan_items: a unit (a new file), a core item (a change to an existing file) or a fix. '
              'Verification, re-testing, route-finding and documents about the work are not tasks: Riley checks the whole build after each round, and what cannot be observed is told to the customer as a limit.')
BLOCKED_AGAIN = ('This work was already reported blocked {n} time(s) on this brief and given back. Do not report blocked again for a check you cannot run or a tool that is not here: that is a limit, not a blocker. '
                 'Finish everything the tools here allow, write the unit\'s own known-answer check, and call report_progress(status="ready", summary=...) saying in the summary what you could not verify; '
                 'Riley checks the whole build. Report blocked only for a missing input that a teammate or the customer must give (name it and who).')
BLOCKED_TWICE = ('#{id} was reported blocked {n} times on its present brief, so it is not resumed as it is. Change what it asks with revise_task (drop or reword the part that cannot be done or verified with the tools here){cancel}. '
                 'A blocker that is only "cannot verify" is a limit: say so in the brief and let the work be submitted.')
KICKOFF_LEVEL = ('{line}Size the objective, the criteria and every plan to that level. ')
KICKOFF_SPEC = ('with update_dashboard record the product objective and the acceptance criteria: one line per thing the customer brief asks for, saying what the customer can do and get, '
                'with a quantity wherever the brief gives or implies one (how many, how long, which commands or screens), and keeping every qualifier of the brief (a subject "with human-like limits", '
                'stages "each ending with a boss"): a line that drops one asks for less than the customer did. Write outcomes for the customer, not test procedure: name no tool and do not say '
                'how it will be checked. Riley checks every line by using the whole build after each round of work; what no tool here can observe is reported to the customer as a limit. ')
SIGNOFF_SPEC = ('(1) With update_dashboard record every line that is still open as a decision or a risk, and keep the acceptance criteria as outcomes for the customer: one line per thing the brief asks for, '
                'what they can do and get, with quantities; no tool names and no test procedure. ')
FINAL_BY_CHECK = ('In this project the final is the build that Riley\'s check of the whole build measured: the office presents it to the customer when a check is clean, '
                  'or after the last round with what is still open. Do not commission a final: plan the round that closes the gaps with plan_items, or an empty plan when nothing is missing.')
FINAL_TITLE = 'Final: {title}'
FINAL_CONTEXT = ('The product as Riley checked it in round {round}, presented to the customer. {state}')
FINAL_CLEAN = 'Nothing the brief asks for fails, no expert test fails, and no defect that stops the customer was found.'
EXPERT_TESTS = 3                # tests of what the product is for, beyond the lines of the brief, in every check
CHECK_NO_EXPERT = ('expert needs at least {n} tests of whether the product does what it is FOR, each on a case where the right answer is known and not trivial, with what you ran and measured: '
                   'for example an effect shown on an input that has it and absent on one that has not, a game won by playing without a test switch, an answer right on a case worked out by hand.')
PLAN_NOT_EMPTY = ('The check was clean, and it found {n} point(s) that make the product better: {points}. Plan the round that addresses them (a fix for each defect, a unit or core item for each thin point); '
                  'the build goes to the customer after that round is checked.')
PROOF_ITEM = ('it reads as proving, verifying or re-testing something. An item changes the product: say what changes in the product, or leave it out; checking is Riley\'s, on the whole build')
NO_NARROW_ITEM = 'An item is one sitting of work and is not cut into steps. Revise what it asks with revise_task, or cancel it and plan a smaller item with plan_items.'
FINAL_OPEN = 'After {rounds} rounds these points are still open and are told to the customer as known limits: {limits}'
FINAL_READY = 'The final is ready for you in the Prototype screen: the build Riley checked in round {round}.{limits}'


def criterion_key(value):
    """Preserve words, numbers, case, punctuation, units, non-Latin scripts and mathematical signs."""
    return ' '.join(str(value or '').split())


def previous_observations(previous, criteria):
    """Use a unique, unchanged customer requirement, even when its position moved.

    Stored reports can abbreviate the wording. Prefer the actual requirement saved at that
    position when the check was made. Never let a duplicate replace a different observation.
    """
    prior = previous.get('criteria') or []
    current = [criterion_key(c) for c in criteria]
    results = {}
    for line in previous.get('brief') or []:
        number = line.get('n')
        if prior:
            if type(number) is not int or not 1 <= number <= len(prior): continue
            key = criterion_key(prior[number - 1])
            if sum(criterion_key(c) == key for c in prior) != 1: continue
        else:
            key = criterion_key(line.get('asks'))
        if key and current.count(key) == 1:
            results[key] = None if key in results else line
    return {key: value for key, value in results.items() if value is not None}


def check_report(brief, items, defects, thin, expected, criteria=(), expert=None, need=None, lines=None):
    """Riley's report, cleaned: dict(brief, items, defects, thin). Raises ValueError saying what is missing.
    `expected` are the ids of the items since the last check; `criteria` are the lines the product must do: each needs
    an entry, named by its number `n` or by its text."""
    only = lines
    def rows(value, name):
        if isinstance(value, list): value = [decode_row(row) for row in value]
        if not isinstance(value, list) or not all(isinstance(x, dict) for x in value): raise ValueError(f'{name} must be a list of objects.')
        return value
    said = lambda row, *keys: next((str(row[k]).strip() for k in keys if str(row.get(k) or '').strip()), '')
    criteria = [str(c) for c in criteria]
    lines = []
    for r in rows(brief, 'brief'):
        asks, number = said(r, 'asks', 'what'), None
        exact = [i for i, c in enumerate(criteria, 1) if asks and criterion_key(c) == criterion_key(asks)]
        if r.get('n') is not None:
            if not str(r['n']).strip().isdecimal() or not 1 <= int(r['n']) <= len(criteria):
                raise ValueError('Give the number of a line in this check.')
            number = int(r['n'])
            if exact and number not in exact:
                raise ValueError(f'The wording for line {number} names line {exact[0]}. Measure line {number} separately.')
        else:
            # An abbreviated report can cite the number. A text-only report must identify one exact line.
            matches = exact
            if len(matches) == 1: number = matches[0]
        status = line_status(said(r, 'status'), r.get('ok'))
        lines.append(dict(n=number, asks=asks or (criteria[number - 1] if number else ''), status=status, ok=status == 'works', observed=said(r, 'observed')))
    asked = None if only is None else set(only)           # a check in parts: this run reports on these lines
    if asked is not None: lines = [l for l in lines if l['n'] in asked]
    if not lines and asked != set(): raise ValueError('brief needs one entry per line the product must do.')
    uncovered = [f'{i}. {c[:80]}' for i, c in enumerate(criteria, 1) if not any(l['n'] == i for l in lines) and (asked is None or i in asked)]
    if uncovered: raise ValueError(CHECK_UNCOVERED.format(lines='; '.join(uncovered[:12])))
    bare = [l['asks'][:60] for l in lines if len(l['observed']) < 15]
    if bare: raise ValueError('Say what you observed for: ' + '; '.join(bare[:6]) + '. An entry without a measurement does not count.')
    if criteria and any(l['n'] is None for l in lines): raise ValueError('Give each measured line its number in "n".')
    if len({l['n'] for l in lines}) < len(lines) and criteria:
        raise ValueError('Report each numbered line once.')
    seen = []
    for r in rows(items, 'items'):
        try: number = int(str(r.get('id')).strip().lstrip('#'))
        except ValueError: raise ValueError(f'items: each row\'s id is the item\'s number (3 or "#3"), not {str(r.get("id"))[:40]!r}.')
        status = said(r, 'status').lower()
        status = 'not observed' if plain(status) in ('notobserved', 'unobserved') else status
        if status not in ('as written', 'thin', 'missing', 'not observed'): raise ValueError(f'Item #{number}: status is "as written", "thin", "missing" or "not observed".')
        seen.append(dict(id=number, status=status, observed=said(r, 'observed')))
    absent = sorted(set(expected) - {i['id'] for i in seen})
    if absent: raise ValueError('Report on every item built since the last check; missing: ' + ', '.join(f'#{i}' for i in absent[:20]) + '.')
    bare = [f'#{i["id"]}' for i in seen if i['status'] == 'as written' and len(i['observed']) < 15]
    if bare: raise ValueError('“as written” needs the measurement that shows it; missing for: ' + ', '.join(bare[:20]) + '.')
    found = [dict(title=said(r, 'title'), where=said(r, 'where'), steps=said(r, 'steps'), severity=severity_word(said(r, 'severity')))
             for r in rows(defects or [], 'defects') if said(r, 'title')]
    found = list({plain(d['title']): d for d in reversed(found)}.values())[::-1]   # one defect a title: a check listed the same brief line four times as four defects
    less = [dict(what=said(r, 'what'), measured=said(r, 'measured', 'why'), expected=said(r, 'expected', 'better')) for r in rows(thin or [], 'thin') if said(r, 'what')]
    tests = None
    if expert is not None:
        tests = [dict(test=said(r, 'test', 'what', 'asks'), status=line_status(said(r, 'status'), r.get('ok')), observed=said(r, 'observed')) for r in rows(expert, 'expert')]
        distinct = {}
        for t in tests:
            key = plain(t['test'])
            if key and len(t['observed']) >= 15: distinct.setdefault(key, t)
        if len(distinct) < (need or EXPERT_TESTS): raise ValueError(CHECK_NO_EXPERT.format(n=need or EXPERT_TESTS))
        # Short reports cannot earn credit. A reported failure still counts against a pass,
        # regardless of where a duplicate success occurs in the list.
        for t in tests:
            if t['status'] != 'fails': continue
            key = plain(t['test'])
            if not key or not t['observed']: raise ValueError('Name the failing expert test and say what failed.')
            previous = distinct.get(key)
            if not previous or previous['status'] != 'fails' or len(t['observed']) > len(previous['observed']):
                distinct[key] = t
        tests = list(distinct.values())
    return dict(brief=lines, items=[i for i in seen if i['id'] in set(expected)], defects=found, thin=less, **({} if tests is None else dict(expert=tests)))


def real_uses(trace, *, preview, program_id, task_id, include_failures=False):
    """Count distinct paired uses of this entry or outputs kept by a program run in this review."""
    calls, kept, seen, diagnostics = {}, set(), set(), set()
    delegate_views = set()
    for e in trace:
        key, name = e.get('tool_call_id'), e.get('name')
        if not key or name not in ('browser_test', 'run_program', 'run_check'): continue
        if e.get('kind') == 'tool_call':
            calls[key] = e
            continue
        call = calls.pop(key, None) if e.get('kind') == 'tool_result' else None
        if not call or call.get('name') != name: continue
        args = call.get('arguments')
        if not isinstance(args, dict): continue
        try: result = json.loads(e.get('text') or '')
        except (TypeError, ValueError): continue
        if not isinstance(result, dict) or type(result.get('passed')) is not bool or result.get('stale'): continue
        passed = result['passed'] and not any(result.get(k) for k in ('error', 'errors', 'timed_out'))
        if name == 'browser_test':
            if any(obj.get('target', 'implementation') != 'implementation' for obj in (args, result)): continue
            page = posixpath.normpath(str(args.get('page') or preview).partition('?')[0])
            if page not in kept and (not preview or page != posixpath.normpath(preview)): continue
            if any(isinstance(s, dict) and s.get('passed') is False for s in result.get('steps') or []): passed = False
            # Real browser evidence, only for a delegate's verdict. Retain the distinct-call rule too.
            view = result.get('delegate_view')
            if passed and isinstance(view, str) and re.fullmatch('[a-f0-9]{64}', view):
                if view in delegate_views: continue
                delegate_views.add(view)
        elif name == 'run_program':
            if not program_id or args.get('task_id', 0) not in (0, task_id) or result.get('program_identity', program_id) != program_id: continue
            if passed:
                kept.update(f['saved_as'] for f in result.get('kept_files') or [] if isinstance(f, dict) and f.get('saved_as'))
        elif not any(path in str(args.get('command','')) or path in str(args.get('args',[])) for path in kept):
            # A diagnostic (e.g. the project's unit suite) can help substantiate an
            # incomplete report once the reviewer actually tried the product.
            if include_failures: diagnostics.add((name,json.dumps(args,sort_keys=True,default=str)))
            continue
        if passed or include_failures: seen.add((name, json.dumps(args, sort_keys=True, default=str)))
    return len(seen | diagnostics) if seen else 0


LINE_STATES = ('works', 'fails', 'not observed')


def severity_word(text):
    """high, medium or low from what the tester wrote; critical and blocking are high, minor and cosmetic low, anything else medium."""
    word = str(text or '').strip().lower()
    if word in ('high', 'critical', 'blocker', 'blocking', 'severe', 'major'): return 'high'
    if word in ('low', 'minor', 'cosmetic', 'nit', 'trivial'): return 'low'
    return 'medium'


def line_status(text, ok=None):
    """works, fails or not observed from what the tester wrote; a row with only `ok` reads as works or fails. Anything
    else is refused: an unknown word must not silently become a failure, which is work for the builders."""
    word = plain(text)
    if word in ('works', 'work', 'pass', 'passes', 'ok'): return 'works'
    if word in ('fails', 'fail', 'failed', 'broken'): return 'fails'
    if word in ('notobserved', 'unobserved', 'notobservable'): return 'not observed'
    if isinstance(ok, str) and ok.strip().lower() in ('true', 'false'): ok = ok.strip().lower() == 'true'
    if not word and ok is not None: return 'works' if ok is True else 'fails'
    raise ValueError('status is "works", "fails" or "not observed".')


def line_state(line):
    """works, fails or not observed; a record from before the three states has only `ok`."""
    return line.get('status') if line.get('status') in LINE_STATES else 'works' if line.get('ok') else 'fails'


def saved_check(project, task_id=None):
    """Last closed check on this exact task, or the latest one for the project."""
    checks = (project.get('content_plan') or {}).get('checks') or []
    return next((row for row in reversed(checks) if row.get('task_id') and
                 (task_id is None or row['task_id'] == task_id)), None)


def check_headline(check):
    """Bounded, derived view of the combined finding. Keep every individual observation in the saved check."""
    number = check.get('round')
    prefix = 'Base build' if number == BASE_ROUND else f'Round {number}'
    if check.get('unreported'):
        return f'{prefix} unverified. No valid check report was recorded.'
    lines = [line_state(row) for row in check.get('brief') or []]
    counts = (f'{len(lines)} requirements, {lines.count("works")} working, {lines.count("fails")} failing, '
              f'{lines.count("not observed")} unobserved.') if lines else 'No requirement results recorded.'
    defects = check.get('defects') or []
    result = 'passed' if check.get('clean') else 'incomplete'
    text = (f'{prefix} {result}. {check.get("uses", 0)} product uses. {counts} '
            f'{len(defects)} defect reports. {len(check.get("thin") or [])} thin or missing.')
    titles = []
    for row in sorted(defects, key=lambda d: {'high': 0, 'medium': 1}.get(d.get('severity'), 2)):
        title = ' '.join(str(row.get('title') or '').split())[:110]
        if title and title not in titles:
            titles.append(title)
            if len(titles) >= 2:
                break
    if titles:
        text += ' Findings include ' + ' / '.join(titles) + '.'
    return text


def check_page(check):
    """Lead with the result, then the findings, before the larger file manifest. No lost keys or rows."""
    order = ('task_id', 'round', 'time', 'run_id', 'clean', 'unreported', 'uses', 'attempts', 'level',
             'defects', 'thin', 'brief', 'expert', 'items', 'shots')
    return dict(combined_summary=check_headline(check),
                check={**{k: check[k] for k in order if k in check}, **check})


def unobserved(report):
    """What the check could not observe: lines and items. A limit for the customer, never work for the builders."""
    return ([f'line {l.get("n") or "?"} “{l["asks"][:90]}”' for l in report.get('brief', []) if line_state(l) == 'not observed']
            + [f'item #{i["id"]}' for i in report.get('items', []) if i['status'] == 'not observed']
            + [f'expert test “{t["test"][:90]}”' for t in report.get('expert') or [] if t['status'] == 'not observed'])


def check_clean(report, works=2, seen=(2, 3)):
    """The build does what the brief asks and nothing stops the customer: no line fails, no defect is high, and at least
    two lines in three were seen working (five in six in a full room: a check that observed little is not a pass). With
    expert tests: none fails and at least `works` of them were seen working (two; four in a full room)."""
    lines = report.get('brief') or []
    tests = report.get('expert')
    return (bool(lines) and not any(line_state(l) == 'fails' for l in lines) and seen[1] * sum(line_state(l) == 'works' for l in lines) >= seen[0] * len(lines)
            and not any(d['severity'] == 'high' for d in report.get('defects', []))
            and (tests is None or (not any(t['status'] == 'fails' for t in tests) and sum(t['status'] == 'works' for t in tests) >= works)))


def findings_lines(report, titles=None, for_plan=False):
    """What the check found, one line each. For Theo's plan (`for_plan`): what fails, the defects, what is thin or
    missing: work for the builders. For the customer's known limits: the same, and what could not be observed."""
    titles = titles or {}
    out = [f'- The brief asks for “{l["asks"][:140]}”: fails. Observed: {l["observed"][:260]}' for l in report.get('brief', []) if line_state(l) == 'fails']
    out += [f'- An expert\'s test fails: {t["test"][:140]}. Observed: {t["observed"][:260]}' for t in report.get('expert') or [] if t['status'] == 'fails']
    out += [f'- Defect ({d["severity"]}): {d["title"][:140]}' + (f' [{d["where"][:80]}]' if d['where'] else '') + (f'. Steps: {d["steps"][:220]}' if d['steps'] else '') for d in report.get('defects', [])]
    out += [f'- Item #{i["id"]} {titles.get(i["id"], "")[:60]} is {i["status"]}: {i["observed"][:220]}' for i in report.get('items', []) if i['status'] in ('thin', 'missing')]
    out += [f'- Thin: {t["what"][:140]} (measured: {t["measured"][:100]}; expected: {t["expected"][:140]})' for t in report.get('thin', [])]
    out += quality_path.user_findings(report)   # the quality path: where a first-time user would stop or grumble is work for the team
    if not for_plan:
        out += [f'- Not observed by the check: “{l["asks"][:140]}”. {l["observed"][:220]}' for l in report.get('brief', []) if line_state(l) == 'not observed']
        out += [f'- Not observed by the check (an expert\'s test): {t["test"][:140]}. {t["observed"][:220]}' for t in report.get('expert') or [] if t['status'] == 'not observed']
    return out
