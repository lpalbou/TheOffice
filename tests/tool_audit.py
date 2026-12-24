"""Tool audit: every tool each role can receive, called through the path a run takes, on this machine.

Run as a script (no model needed): `.venv/bin/python tests/tool_audit.py [--root DIR] [--json OUT] [--no-network]`.

It builds a throwaway project, walks a realistic delivery (Theo's kickoff, Mara's architecture with Mermaid diagrams,
Ada's design, the initialization gate, Linus's web page and CLI, Riley's reviews, Mara's escalation, Theo's feedback,
audit and stall recovery, and every teammate's conversations), and for each role and run kind calls every tool that
`sent_tools` offers, as `Office._run` dispatches it: the `allowed_tools` check, the room lock for fast tools, the diagram
note after a write, and `tool_error_feedback` for what the model reads on an error. Each call states what should
happen (a result, or a refusal that tells the model what to do instead). The report is a role x run kind x tool matrix:
works, refused (an expected, actionable refusal), BROKEN (unexpected), or never offered. Consultations use a scripted
model; everything else is the real tool on this machine (sandbox, Node, Chromium, Mermaid, the web).
"""
import argparse
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.engine as engine  # noqa: E402
from theoffice.engine import Office, SLOW_TOOLS, TOOL_META  # noqa: E402
from theoffice.collaboration_policy import allowed_tools  # noqa: E402
from theoffice.research_tools import RESEARCH_TOOLS  # noqa: E402
from theoffice.tool_feedback import tool_error_feedback  # noqa: E402
from theoffice.tool_offer import RUN_AGENTS, RUN_KINDS, sent_tools  # noqa: E402

DEFAULT_ROOT = '/private/tmp/claude-501/s/597668488377/scratchpad/tools-audit'
ARCHITECTURE = '''# Architecture

The counter is one static page and one command-line companion.

```mermaid
flowchart LR
  UI["index.html"] --> APP["app.js"]
  CLI["cli.py"] --> STORE["counter.json"]
```

## Modules

- `index.html` / `app.js`: the page (Linus).
- `cli.py`: the terminal companion (Linus).
'''
BROKEN_DIAGRAM = '''

```mermaid
flowchart LR
  A[one -->
```
'''
PRESENTATION = '''<!doctype html><html><head><meta charset="utf-8"><title>Counter design</title>
<style>body{font-family:sans-serif;margin:40px}#count{font-size:64px}</style></head>
<body><h1>Counter</h1><p id="count">0</p><button id="inc">+1</button><img src="palette.svg" alt="palette" width="200"></body></html>
'''
PALETTE = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80"><rect width="100" height="80" fill="#e98e9c"/><rect x="100" width="100" height="80" fill="#79bde8"/></svg>'
PAGE = '''<!doctype html><html><head><meta charset="utf-8"><title>Counter</title></head>
<body><h1>Counter</h1><p id="count">0</p><button id="inc">+1</button><script src="app.js"></script></body></html>
'''
APP_JS = '''const count = document.getElementById('count');
document.getElementById('inc').addEventListener('click', () => { count.textContent = String(Number(count.textContent) + 1); });
'''
CLI = '''import sys
if len(sys.argv) > 1 and sys.argv[1] == '--once':
    print('count: 1'); sys.exit(0)
n = 0
print('ready> ', end='', flush=True)
for line in sys.stdin:
    line = line.strip()
    if line == 'quit': print('bye'); break
    if line == 'inc': n += 1; print('count:', n)
    print('ready> ', end='', flush=True)
'''


class ScriptedModel:
    """Answers a consultation in one turn (no tool call): consult_specialist's real sub-run, without a provider."""
    def __init__(self): self.calls = []

    def generate(self, *args, **kwargs):
        self.calls.append(sorted(getattr(f, '__name__', str(f)) for f in kwargs.get('tools') or []))
        return SimpleNamespace(content='Keep the counter in app.js; read index.html first.', tool_calls=[], finish_reason='stop', metadata={})


class Audit:
    def __init__(self, root, network=True):
        self.network = network
        self.root = Path(tempfile.mkdtemp(prefix='audit-', dir=root))
        self.model = ScriptedModel()
        self.o = Office(self.root, llm=self.model)
        self.o.new_project('Tool audit', brief='A tiny counter: a web page with a +1 button, and a terminal companion that counts "inc" lines.')
        with self.o.lock: self.o.project.setdefault('initialization', dict(started=engine.now()))   # as kickoff() records it
        self.results = []      # dict(agent, kind, shape, tool, status, expect, text)
        self.offered = {}      # (agent, kind, shape) -> offered tool names

    # ---- the run path --------------------------------------------------------------------------------------------
    def start(self, agent, kind, task_id=None, extra=None):
        with self.o.lock:
            run = self.o._start(self.o.agents[agent], f'Tool audit {kind}', kind, task_id, extra=extra, defer=True)
            self.o.agents[agent].update(busy=False, state='idle', task_id=None)   # nothing runs it: the audit calls its tools
        return run

    def finish(self, run):
        with self.o.lock:
            run.update(status='completed', finished=engine.now(), result=run.get('result') or 'audit')
            self.o.agents[run['agent']].update(busy=False, state='idle', task_id=None)
            self.o.meetings.clear()   # the scheduler holds queued meetings; the audit does not

    def shape(self, run):
        t = self.o.task(run['task_id']) if run.get('task_id') else None
        return 'feedback' if t and t.get('feedback_for') is not None else 'escalation' if t and t.get('escalation_for') else ''

    def call(self, run, name, expect='ok', contains=None, **args):
        """Call `name` as Office._run does; check the outcome against `expect` ('ok' or 'error') and `contains`."""
        a = self.o.agents[run['agent']]
        task = self.o.task(run['task_id']) if run.get('task_id') else None
        available = self.o.tools_for(a, run)
        offered = sent_tools(a, run, task, available)
        key = (a['name'], run['kind'], self.shape(run))
        self.offered[key] = offered
        row = dict(agent=a['name'], kind=run['kind'], shape=key[2], tool=name, expect=expect)
        if name not in offered:
            row.update(status='not offered', text=''); self.results.append(row); return None
        started = time.monotonic()
        try:
            if name == 'finish_review' and run['kind'] == 'review': self.o._prepare_review_diagrams(run)
            with self.o.lock:
                self.o._guard(a, run)
                if name not in allowed_tools(a, run, task): raise ValueError('Tool is not authorized in this work phase: ' + name)
                if name not in SLOW_TOOLS: result = available[name](**args)
            if name in SLOW_TOOLS: result = available[name](**args)
            if name in ('write_file', 'edit_file'):
                note = self.o.diagram_write_note(args.get('path', ''))
                if note: result = str(result) + '\n' + note
            ok, text = True, str(result)
        except Exception as exc:   # noqa: BLE001 - what the model reads
            ok, text = False, tool_error_feedback(name, available.get(name), args, exc)
            if not isinstance(exc, (ValueError, TypeError)): text += '\n' + ''.join(traceback.format_exception(exc))[-1500:]
        elapsed = round(time.monotonic() - started, 1)
        good = (expect == 'any' or ok == (expect == 'ok')) and (contains is None or (contains(text) if callable(contains) else contains in text))
        status = ('works' if ok else 'refused') if good else 'BROKEN'
        row.update(status=status, ok=ok, text=text[:1500], seconds=elapsed)
        self.results.append(row)
        print(f'{status:8} {a["name"]:5} {run["kind"]:19} {key[2]:10} {name:18} {elapsed:5}s  {text[:150]!r}', flush=True)
        return text if ok else None

    def probe(self, run, skip=()):
        """Call every offered tool of this run not exercised yet, with ordinary arguments."""
        a = self.o.agents[run['agent']]
        task = self.o.task(run['task_id']) if run.get('task_id') else None
        offered = sent_tools(a, run, task, self.o.tools_for(a, run))
        done = {r['tool'] for r in self.results if (r['agent'], r['kind'], r['shape']) == (a['name'], run['kind'], self.shape(run))}
        for name in offered:
            if name in done or name in skip: continue
            generic = GENERIC.get(name)
            if generic is None: print('no generic probe for', name); continue
            args, expect, contains = generic(self, run)
            self.call(run, name, expect, contains, **args)

    # ---- the delivery --------------------------------------------------------------------------------------------
    def scenario(self):
        o, c = self.o, self.call
        # Theo's kickoff chat: dashboard, the two first plans, the gate, the customer, the team.
        chat = self.start('Theo', 'chat')
        c(chat, 'project_info')
        c(chat, 'project_info', 'ok', 'Tool audit', project_field='title')
        c(chat, 'update_dashboard', objective='A counter people can use in a browser and a terminal.', acceptance_criteria=['Clicking +1 increments the count', 'The terminal companion counts inc lines'], next_milestone='Architecture and first design')
        arch = json.loads(c(chat, 'create_task', title='Architecture', owner='Mara', architecture=True, acceptance_criteria=['Modules, interfaces and file ownership', 'Diagrams render']) or '{}').get('id')
        design = json.loads(c(chat, 'create_task', title='First design: counter screen', owner='Ada', deliverable_type='design', acceptance_criteria=['Counter screen and states in design/presentation.html']) or '{}').get('id')
        c(chat, 'create_task', 'error', 'review', title='Counter page', owner='Linus', acceptance_criteria=['+1 works'])   # initialization gate
        c(chat, 'consult_specialist', 'ok', 'replied', recipient='Mara', question='Is one static page plus a Python CLI the simplest viable architecture?')
        c(chat, 'consult_specialist', 'error', 'already consulted', recipient='Mara', question='Again?')
        c(chat, 'send_dm', 'ok', None, recipient='Mara', message='Please include file ownership in the architecture.', task_id=arch, purpose='handoff')
        c(chat, 'send_dm', 'error', 'task', recipient='Mara', message='Hello')   # no task_id
        c(chat, 'go_talk_to', 'ok', None, recipient='Ada', topic='Counter screen states', task_id=design)
        c(chat, 'go_talk_to', 'error', 'task_id', recipient='Ada', topic='Anything')
        c(chat, 'whiteboard_write', 'ok', 'Note queued', text='Initialization: architecture (Mara) and first design (Ada) in progress.')
        c(chat, 'task_experiments', task_id=arch)
        c(chat, 'retire_design', 'error', None, reason='obsolete', path='design/none.svg')
        c(chat, 'browser_test', 'error', None, actions=[{'action': 'visible', 'selector': 'body'}])
        c(chat, 'ask_customer', 'ok', 'customer', question='Should the count persist between visits?', choices=['Yes', 'No'])
        o.project['customer_questions'][-1].update(answer='No', answered=engine.now())
        self.probe(chat)
        self.finish(chat)

        # Mara's architecture task: the document, its diagrams (a broken one first), a look at it, probes in the sandbox.
        run = self.start('Mara', 'task', arch)
        c(run, 'write_file', 'ok', 'Diagrams: 1 of 1 render', path='docs/architecture.md', content=ARCHITECTURE)
        c(run, 'edit_file', 'ok', lambda t: 'Diagrams: 1 of 2 render' in t and 'fix each one now' in t, path='docs/architecture.md', pattern='- `cli.py`: the terminal companion (Linus).\n', replacement='- `cli.py`: the terminal companion (Linus).\n' + BROKEN_DIAGRAM)
        c(run, 'edit_file', 'ok', 'Diagrams: 1 of 1 render', path='docs/architecture.md', pattern=BROKEN_DIAGRAM, replacement='')
        c(run, 'render_file', 'ok', '"rendered"', path='docs/architecture.md')
        c(run, 'read_file', 'ok', 'flowchart', path='docs/architecture.md')
        c(run, 'search_files', 'ok', 'architecture.md', pattern='flowchart')
        c(run, 'run_check', 'ok', '"passed": true', command='python3 -c "import sys; print(sys.version)"', expect_output='3.')
        c(run, 'run_check', 'ok', '"passed": true', command='node -e "console.log(process.version)"', expect_output='v')
        c(run, 'run_check', 'ok', '"passed": true', command='npm --version')
        c(run, 'run_check', 'ok', '"passed": true', command='/bin/sh -c "echo shell-ok"', expect_output='shell-ok')
        c(run, 'run_check', 'error', 'argument list', command='FOO=1 python3 -c "print(1)"')
        c(run, 'browser_test', 'error', 'preview', actions=[{'action': 'visible', 'selector': 'body'}])
        c(run, 'run_program', 'error', 'publish_program')
        c(run, 'create_task', 'error', 'review', title='Counter page', owner='Linus')
        c(run, 'report_progress', 'ok', None, summary='Architecture written; its diagram renders.', next_step='Team review', status='ready')
        self.probe(run, skip={'publish_preview', 'publish_program'})
        self.finish(run)

        # Ada's first design: the specimen, the presentation, Ada refused a product file, a look, the preview, a browser check.
        run = self.start('Ada', 'task', design)
        c(run, 'write_file', path='design/palette.svg', content=PALETTE)
        c(run, 'write_file', path='design/presentation.html', content=PRESENTATION)
        c(run, 'write_file', path='design/old-take.svg', content=PALETTE)
        c(run, 'write_file', 'error', 'design/', path='src/app.js', content='x')
        c(run, 'render_file', 'ok', '"rendered"', path='design/palette.svg')
        c(run, 'render_file', 'ok', '"rendered"', path='design/presentation.html', width=900, height=500)
        c(run, 'render_file', 'error', 'File not found: docs/architecture.md.bak', path='docs/architecture.md.bak')
        c(run, 'write_file', path='design/notes.txt', content='palette notes')
        c(run, 'render_file', 'error', 'render_file shows', path='design/notes.txt')
        c(run, 'validate_files', 'ok', 'PASS')
        c(run, 'publish_preview', 'ok', 'Preview ready', entry='design/presentation.html', instructions='Open the counter screen.')
        c(run, 'browser_test', 'ok', '"passed": true', actions=[{'action': 'visible', 'selector': '#count'}, {'action': 'text', 'selector': 'h1', 'value': 'Counter'}])
        c(run, 'report_progress', 'ok', None, summary='Counter screen drawn in design/presentation.html.', next_step='Team review', status='ready')
        self.probe(run, skip={'publish_program'})
        self.finish(run)
        o.task(design).update(state='done')

        # The team reviewed both plans: the gate opens (the scheduler's job, simulated).
        o.project['initialization']['gate_opened'] = True
        o.task(arch).update(state='done')

        # Theo plans the product (chat) and maintains the board (task, audit).
        chat = self.start('Theo', 'chat')
        page = json.loads(c(chat, 'create_task', title='Counter page', owner='Linus', acceptance_criteria=['Clicking +1 increments the count'], output_paths=['index.html', 'app.js'], dependencies=[arch, design]) or '{}').get('id')
        cli = json.loads(c(chat, 'create_task', title='Terminal companion', owner='Linus', acceptance_criteria=['inc lines increment the count'], output_paths=['cli.py']) or '{}').get('id')
        c(chat, 'create_task', 'error', 'Riley', title='QA the page', owner='Riley')
        c(chat, 'create_task', 'error', 'task numbers', title='Counter docs', owner='Mara', deliverable_type='document', dependencies=[{'id': arch}])
        c(chat, 'ask_customer', 'error', 'short answers', question='Which colour?', choices='Pink or blue')
        extra = json.loads(c(chat, 'create_task', title='Counter themes study', owner='Ada', deliverable_type='design', output_paths=['design/themes']) or '{}').get('id')
        c(chat, 'revise_task', 'ok', None, task_id=extra, context='Two colour themes for the counter.', acceptance_criteria=['Two themes'], dependencies=[], owner='Ada', expected_version=o.task(extra)['version'])
        c(chat, 'revise_task', 'error', 'version', task_id=extra, context='x', acceptance_criteria=['x'], dependencies=[], owner='Ada', expected_version=0)
        c(chat, 'manage_task', 'ok', None, task_id=extra, action='postpone', reason='After the page works.', expected_version=o.task(extra)['version'])
        c(chat, 'manage_task', 'error', None, task_id=extra, action='explode', reason='x')
        c(chat, 'update_dashboard', 'ok', None, objective='A counter people can use in a browser and a terminal.', acceptance_criteria=['Clicking +1 increments the count', 'The terminal companion counts inc lines'], next_milestone='Counter page', integration_task_id=page, expected_revision=o.project.get('delivery_plan', {}).get('revision', -1))
        c(chat, 'retire_design', 'ok', None, reason='Superseded by the presentation.', path='design/old-take.svg')
        self.finish(chat)

        # Linus builds the page and the terminal companion.
        run = self.start('Linus', 'task', page)
        c(run, 'write_file', path='index.html', content=PAGE)
        c(run, 'write_file', path='app.js', content=APP_JS)
        c(run, 'edit_file', 'ok', None, path='app.js', pattern="String(Number(count.textContent) + 1)", replacement="String(Number(count.textContent) + 1) /* +1 */")
        c(run, 'edit_file', 'error', "found in 'app.js'", path='app.js', pattern='not in the file', replacement='x')
        c(run, 'edit_file', 'ok', None, path='app.js', diff='--- a/app.js\n+++ b/app.js\n@@ -1,1 +1,1 @@\n-const count = document.getElementById(\'count\');\n+const count = document.getElementById("count");\n')
        c(run, 'write_file', 'error', 'read-only', path='accepted-builds/x.js', content='x')
        c(run, 'write_file', 'error', None, path='../escape.txt', content='x')
        c(run, 'validate_files', 'ok', 'PASS syntax: app.js')
        c(run, 'publish_preview', 'error', '.html', entry='app.js', instructions='x')
        c(run, 'publish_preview', 'ok', 'Preview ready', entry='index.html', instructions='Click +1 and watch the count.')
        c(run, 'browser_test', 'ok', '"passed": true', actions=[{'action': 'click', 'selector': '#inc'}, {'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '2'}])
        c(run, 'browser_test', 'ok', '"passed": false', actions=[{'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '5'}])
        c(run, 'browser_test', 'ok', '"origin": "file"', origin='file', actions=[{'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '1'}])
        c(run, 'browser_test', 'ok', '"passed": true', actions=[{'action': 'press', 'selector': '#inc', 'key': 'Enter'}, {'action': 'assert', 'expression': 'document.getElementById("count").textContent', 'expected': '1'}])
        c(run, 'render_file', 'ok', '"rendered"', path='index.html')
        c(run, 'run_check', 'ok', '"passed": true', command='node --check app.js')
        c(run, 'run_check', 'ok', '"passed": true', command='python3 -c "import json; print(json.dumps({\'ok\': 1}))"', expect_output='"ok": 1', observe_files=['app.js'])
        c(run, 'report_progress', 'ok', None, summary='Counter page published; +1 verified in Chrome.', next_step='QA', status='ready', verification_pending=['Count increments on click'])
        self.probe(run, skip={'publish_program', 'run_program'})
        self.finish(run)

        run = self.start('Linus', 'task', cli)
        c(run, 'write_file', path='cli.py', content=CLI)
        c(run, 'publish_program', 'error', 'toolchain', command='python3 cli.py', instructions='Type inc, then quit.', toolchain='Python 3')
        c(run, 'publish_program', 'ok', 'Program published', command='python3 cli.py', instructions='Type inc, then quit.', toolchain='python3 --version')
        c(run, 'run_program', 'ok', '"passed": true', args=['--once'], expect_output='count: 1')
        c(run, 'run_program', 'ok', '"passed": true', stdin='inc\ninc\nquit\n', expect_output='count: 2')
        c(run, 'run_program', 'ok', '"passed": true', terminal_actions=[{'action': 'wait_for', 'text': 'ready>'}, {'action': 'send', 'text': 'inc'}, {'action': 'press', 'key': 'Enter'}, {'action': 'wait_for', 'text': 'count: 1'}, {'action': 'send', 'text': 'quit'}, {'action': 'press', 'key': 'Enter'}, {'action': 'wait_exit'}])
        c(run, 'run_program', 'ok', '"passed": true', args='["--once"]', expect_output='count: 1')   # a list sent as JSON text
        c(run, 'run_program', 'ok', '"failure_class": "evaluation"', terminal_actions=[{'action': 'wait_for', 'text': 'ready>'}, {'action': 'send', 'text': 'quit'}, {'action': 'press', 'key': 'Enter'}, {'action': 'wait_for', 'text': 'bye'}, {'action': 'press', 'key': 'Ctrl+D'}, {'action': 'wait_exit'}])   # input after the program exited
        c(run, 'run_check', 'ok', '"passed": true', command='python3 cli.py', terminal_actions=[{'action': 'wait_for', 'text': 'ready>'}, {'action': 'send', 'text': 'quit'}, {'action': 'press', 'key': 'Enter'}, {'action': 'wait_exit'}])
        c(run, 'run_check', 'ok', '"passed": true', command='python3 cli.py', terminal_actions=[])
        o.agents['Linus']['tools'].append('execute_command')   # opt-in tool
        c(run, 'execute_command', 'ok', '"success": true', command='ls && python3 -c "print(42)"')
        c(run, 'execute_command', 'ok', '"success": true', command='node -e "console.log(1)"')
        o.agents['Linus']['tools'].remove('execute_command')
        c(run, 'report_progress', 'ok', None, summary='Terminal companion published and checked.', next_step='QA', status='ready', verification_pending=['inc increments'])
        self.finish(run)

        # Riley: a task run (writes only tests), then QA reviews of the page and the program.
        qa = json.loads(self.start_and(lambda r: c(r, 'create_task', title='Verification notes for the counter', owner='Riley', deliverable_type='document', output_paths=['qa/counter.md', 'tests']), 'Theo', 'chat') or '{}').get('id')
        if qa:
            run = self.start('Riley', 'task', qa)
            c(run, 'write_file', 'error', 'output_paths', path='app.js', content='x')
            c(run, 'write_file', 'ok', None, path='qa/counter.md', content='# Counter verification\n\n- +1 increments.\n')
            c(run, 'write_file', 'ok', None, path='tests/counter.test.js', content='console.log("ok")\n')
            c(run, 'run_check', 'ok', '"passed": true', command='node tests/counter.test.js', expect_output='ok')
            self.probe(run, skip={'publish_preview', 'publish_program', 'run_program'})
            self.finish(run)

        for tid in (page, cli): o.task(tid).update(state='review', review={'status': 'running'})
        run = self.start('Riley', 'review', page)
        c(run, 'read_file', 'ok', 'addEventListener', path='app.js')
        c(run, 'finish_review', 'error', 'browser', verdict='pass', summary='Looks fine.')
        c(run, 'browser_test', 'ok', '"passed": true', actions=[{'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '1'}])
        c(run, 'browser_test', 'ok', '"origin": "file"', origin='file', actions=[{'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '1'}])
        c(run, 'run_program', 'ok', 'Cross-task', task_id=cli, args=['--once'], expect_output='count: 1')
        c(run, 'consult_specialist', 'ok', 'replied', recipient='Linus', question='Which file holds the click handler?')
        self.probe(run, skip={'finish_review'})
        c(run, 'finish_review', 'ok', 'Verdict recorded', verdict='pass', summary='+1 increments the count in Chrome.')
        self.finish(run)

        run = self.start('Riley', 'review', cli)
        c(run, 'finish_review', 'error', 'run_program', verdict='pass', summary='Should work.')
        c(run, 'run_program', 'ok', '"passed": true', stdin='inc\nquit\n', expect_output='count: 1')
        c(run, 'run_program', 'ok', lambda t: '"passed": true' in t and '"invocation": 2' in t, args=['--once'], then=[{'args': ['--once'], 'expect_output': 'count: 1'}])
        c(run, 'run_program', 'error', 'then[1]', then=[{'argv': ['--once']}])
        c(run, 'finish_review', 'ok', 'Verdict recorded', verdict='pass', summary='inc increments; quit exits.')
        self.finish(run)

        # Mara resolves an internal QA escalation (peer review).
        o.task(page).update(state='review', review={'status': 'blocked'})
        with o.lock: escalation = o.escalate_review(o.task(page), 'QA could not decide whether the count must persist.')
        run = self.start('Mara', 'peer_review', escalation['id'])
        c(run, 'read_file', 'ok', None, path='app.js')
        c(run, 'browser_test', 'ok', '"passed": true', actions=[{'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '1'}])
        c(run, 'resolve_review', 'error', 'retest', action='approve', rationale='x', instructions='y')
        self.probe(run, skip={'resolve_review'})
        c(run, 'resolve_review', 'ok', 'Internal decision recorded', action='retest', rationale='The customer said the count does not persist.', instructions='Retest +1 without persistence.')
        self.finish(run)
        for name in ('Ada', 'Linus', 'Riley'):   # a peer review that is not an escalation: never resolve_review
            other = self.start(name, 'peer_review', page) if o.task(page)['state'] != 'cancelled' else None
            if other: self.probe(other); self.finish(other)

        # Theo's customer-feedback task: delegate_feedback to the page's owner.
        o.task(page).update(state='done', review={'status': 'complete', 'verdict': 'pass'})
        feedback = o.create_task('Customer feedback on the counter', owner='Theo', state='todo', deliverable_type='document', audience='internal', context='Make the +1 button bigger.')
        feedback.update(feedback_for=page, feedback_target_version=o.task(page)['version'])
        run = self.start('Theo', 'task', feedback['id'])
        self.probe(run, skip={'delegate_feedback', 'ask_customer', 'create_task', 'report_progress', 'manage_task', 'revise_task', 'retire_design', 'update_dashboard'})
        c(run, 'delegate_feedback', 'ok', None, instructions='Make the +1 button at least 48px tall; keep the counter behaviour.')
        self.finish(run)

        # Theo's board audit.
        run = self.start('Theo', 'audit')
        c(run, 'send_dm', 'ok', None, recipient='Ada', message='The themes study is postponed until the page ships.', task_id=extra, purpose='question')
        c(run, 'manage_task', 'ok', None, task_id=extra, action='resume', reason='The page shipped.', expected_version=o.task(extra)['version'])
        self.probe(run)
        self.finish(run)

        # Theo's stall recovery: a task whose dependency was cancelled.
        dep = o.create_task('Icon set', owner='Ada', state='todo', deliverable_type='design', output_paths=['design/icons'])
        stalled = o.create_task('Counter with icons', owner='Linus', state='todo', dependencies=[dep['id']], output_paths=['icons.js'])
        dep.update(state='cancelled')
        stalled['orchestration_recovery'] = dict(status='running', reason='dependency', task_version=stalled['version'], source_files=o.review_sources(stalled), attempts=1, agents=['Theo'])
        run = self.start('Theo', 'orchestration', stalled['id'])
        c(run, 'project_info', 'ok', None, task_id=stalled['id'])
        replacement = c(run, 'create_replacement', 'ok', 'Replacement task #', dependency_id=dep['id'], context='Same icons, as SVG.')
        new_id = int(replacement.rsplit('#', 1)[1]) if replacement else 0
        c(run, 'resolve_stall', 'error', 'Consult Linus', action='replan', rationale='The icon set was cancelled; the replacement covers it.', replacement='Icon set (SVG)', replacement_ids=[new_id])
        o.agents['Linus']['busy'] = True   # consult_specialist in recovery walks Theo to the desk (needs the live tick); the owner is busy instead
        c(run, 'resolve_stall', 'ok', None, action='replan', rationale='The icon set was cancelled; the replacement covers it.', replacement='Icon set (SVG)', replacement_ids=[new_id])
        o.agents['Linus']['busy'] = False
        self.probe(run, skip={'consult_specialist', 'resolve_stall', 'create_replacement'})
        self.finish(run)

        # Conversations and reads: DMs, meetings, consultations, architecture reviews for every teammate who gets them.
        for name in o.agents:
            for kind in ('dm', 'meeting', 'consultation', 'architecture_review'):
                if name not in RUN_AGENTS.get(kind, (name,)): continue
                if kind == 'architecture_review' and name not in engine.ARCHITECTURE_REVIEWERS: continue
                task_id = page if kind in ('consultation', 'architecture_review') else None
                extra_run = {'parent_run_id': 'audit', 'queued_consultation': True} if kind == 'consultation' else None
                run = self.start(name, kind, task_id if kind != 'architecture_review' else arch, extra=extra_run)
                if kind in ('consultation',) and name != 'Theo':
                    c(run, 'run_program', 'ok', 'advisory', task_id=cli, args=['--once'], expect_output='count: 1')
                    c(run, 'run_check', 'ok', 'advisory', command='python3 -c "print(1)"')
                self.probe(run)
                self.finish(run)
            # and a chat for each non-Theo teammate (their chat sends write and run tools without a task)
            if name != 'Theo':
                run = self.start(name, 'chat'); self.probe(run); self.finish(run)

    def start_and(self, fn, agent, kind):
        run = self.start(agent, kind)
        try: return fn(run)
        finally: self.finish(run)

    # ---- the report ----------------------------------------------------------------------------------------------
    def matrix(self):
        cells = {}
        for r in self.results:
            if r['status'] == 'not offered': continue
            cell = cells.setdefault((r['agent'], r['kind'] + (':' + r['shape'] if r['shape'] else ''), r['tool']), [])
            cell.append(r)
        return cells

    def report(self):
        cells = self.matrix()
        broken = [r for r in self.results if r['status'] == 'BROKEN']
        print('\n==== BROKEN (%d) ====' % len(broken))
        for r in broken: print(f'{r["agent"]} {r["kind"]}{":" + r["shape"] if r["shape"] else ""} {r["tool"]} expected {r["expect"]}: {r["text"][:600]!r}')
        print('\n==== matrix: role x run kind -> tools (W works, R refused as expected, B broken) ====')
        keys = sorted({(a, k) for a, k, _ in cells}, key=lambda x: (list(self.o.agents).index(x[0]), x[1]))
        for agent, kind in keys:
            tools = sorted(t for a, k, t in cells if (a, k) == (agent, kind))
            marks = []
            for t in tools:
                st = {r['status'] for r in cells[(agent, kind, t)]}
                marks.append(t + '[' + ''.join(sorted({'works': 'W', 'refused': 'R', 'BROKEN': 'B'}[s] for s in st)) + ']')
            base = kind.split(':')[0]; shape = kind.split(':')[1] if ':' in kind else ''
            offered = self.offered.get((agent, base, shape), [])
            missing = [t for t in offered if t not in tools]
            print(f'{agent:5} {kind:22} ' + ' '.join(marks) + (f'   NOT EXERCISED: {missing}' if missing else ''))
        never = {}
        for name in self.o.agents:
            got = {t for (a, k, s), offered in self.offered.items() if a == name for t in offered}
            never[name] = sorted(set(TOOL_META) - got)
        print('\n==== never offered in the runs audited ====')
        for name, tools in never.items(): print(name, tools)
        return dict(broken=broken, results=self.results, never_offered=never)


def note_path(r):
    task = next((t for t in AUDIT.o.tasks if t['id'] == r.get('task_id')), None) if AUDIT else None
    folders = [p for p in (task or {}).get('output_paths') or [] if '.' not in p.rsplit('/', 1)[-1]]
    if folders: return folders[0] + '/' + r['agent'].lower() + '-' + r['kind'] + '.md'   # inside the task's own files
    return ('design/' if r['agent'] == 'Ada' else 'qa/' if r['agent'] == 'Riley' else 'notes/') + r['agent'].lower() + '-' + r['kind'] + '.md'


def ensure_note(s, r):
    p = s.o.path(note_path(r)); p.parent.mkdir(parents=True, exist_ok=True)
    if not p.is_file(): p.write_text('# Note\n')


def research_ok(text):
    """A research result the model can use: success, and every result URL absolute (a relative /go/v1/... link cannot be fetched)."""
    try: value = json.loads(text)
    except ValueError: return False
    urls = [x.get('url', '') for x in value.get('results', []) if isinstance(x, dict)]
    return value.get('success') is True and all(u.startswith(('http://', 'https://')) for u in urls)


AUDIT = None
GENERIC = {
    'project_info': lambda s, r: (dict(), 'ok', None),
    'task_experiments': lambda s, r: (dict(task_id=r.get('task_id') or s.o.tasks[0]['id']), 'ok', None),
    'read_file': lambda s, r: (dict(path='docs/architecture.md'), 'ok', 'Architecture') if s.o.path('docs/architecture.md').is_file() else (dict(path='docs/architecture.md'), 'ok', 'does not exist'),
    'search_files': lambda s, r: (dict(pattern='counter', file_pattern='*.md'), 'ok', None),
    'list_files': lambda s, r: (dict(), 'ok', None),
    'render_file': lambda s, r: (dict(path='design/palette.svg'), 'ok', '"rendered"'),
    'validate_files': lambda s, r: (dict(), 'ok', None),
    'web_search': lambda s, r: (dict(query='mermaid flowchart syntax', num_results=3), 'ok', research_ok),
    'skim_websearch': lambda s, r: (dict(query='playwright locator text', num_results=3), 'ok', research_ok),
    'skim_url': lambda s, r: (dict(url='https://example.com'), 'ok', research_ok),
    'fetch_url': lambda s, r: (dict(url='https://example.com'), 'ok', 'Example Domain'),
    'consult_specialist': lambda s, r: (dict(recipient='Mara' if r['agent'] != 'Mara' else 'Linus', question='One sentence: what is the riskiest part?'), 'ok', 'replied'),
    'send_dm': lambda s, r: (dict(recipient='Theo' if r['agent'] != 'Theo' else 'Linus', message='Status of the counter?', task_id=r.get('task_id') or s.o.tasks[0]['id'], purpose='question'), 'ok', None),
    'go_talk_to': lambda s, r: (dict(recipient='Theo' if r['agent'] != 'Theo' else 'Mara', topic='Counter scope', task_id=r.get('task_id') or next(t['id'] for t in s.o.tasks if t['state'] not in ('done', 'cancelled'))), 'ok', None),
    'whiteboard_write': lambda s, r: (dict(text='Counter: page first, then the CLI.'), 'ok', 'Note queued'),
    'write_file': lambda s, r: (dict(path=note_path(r), content='# Note\n'), 'ok', None),
    'edit_file': lambda s, r: ensure_note(s, r) or (dict(path=note_path(r), pattern='# Note', replacement='# Note (edited)'), 'ok', None),
    'run_check': lambda s, r: (dict(command='python3 -c "print(7)"', expect_output='7'), 'ok' if r.get('task_id') else 'error', '"passed": true' if r.get('task_id') else 'task'),
    'run_program': lambda s, r: (dict(), 'ok' if (s.o.task(r['task_id']).get('program') if r.get('task_id') else False) else 'error', None),
    'browser_test': lambda s, r: (dict(actions=[{'action': 'visible', 'selector': 'body'}]), 'ok' if (r.get('task_id') and s.o.task(r['task_id']).get('preview')) else 'error', None),
    'publish_preview': lambda s, r: (dict(entry='index.html' if s.o.path('index.html').is_file() else 'design/presentation.html', instructions='Open it.'), 'ok' if r.get('task_id') else 'error', None),
    'publish_program': lambda s, r: (dict(command='python3 cli.py', instructions='Type inc.'), 'ok' if r.get('task_id') else 'error', None),
    'create_task': lambda s, r: (dict(title='Probe task from ' + r['agent'] + ' ' + r['kind'], owner='Mara' if r['agent'] != 'Mara' else 'Linus', deliverable_type='document', output_paths=['notes/probe-' + r['agent'].lower() + '-' + r['kind'] + '.md']), 'any', lambda t: '"id"' in t or 'repeats open task' in t),
    'ask_customer': lambda s, r: (dict(question='Which colour do you prefer?', choices=['Pink', 'Blue']), 'ok', None),
    'retire_design': lambda s, r: (dict(reason='The palette study is replaced by the presentation.', path='design/palette.svg'), 'any', lambda t: 'Retired' in t or 'not a print on the wall' in t),
    'update_dashboard': lambda s, r: (dict(objective='A counter.', acceptance_criteria=['+1 works'], next_milestone='Ship',
                                           decision='The criteria are merged into one for this probe.'), 'ok', None),   # fewer criteria need a recorded decision
    'report_progress': lambda s, r: (dict(summary='Working.', next_step='Continue.', status='working'), 'ok', None),
    'manage_task': lambda s, r: (dict(task_id=s.o.tasks[-1]['id'], action='postpone', reason='Probe.', expected_version=s.o.tasks[-1]['version']), 'any', None),
    'revise_task': lambda s, r: (dict(task_id=s.o.tasks[-1]['id'], context='Probe.', acceptance_criteria=['x'], dependencies=[], owner=s.o.tasks[-1]['owner'], expected_version=s.o.tasks[-1]['version']), 'any', None),
    'finish_review': lambda s, r: (dict(verdict='blocked', summary='Probe.'), 'ok', None),
}
GENERIC = {k: (lambda f: (lambda s, r: f(s, r) or (dict(), 'ok', None)))(f) for k, f in GENERIC.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--root', default=DEFAULT_ROOT)
    parser.add_argument('--json', default='')
    parser.add_argument('--no-network', action='store_true')
    args = parser.parse_args()
    os.makedirs(args.root, exist_ok=True)
    global AUDIT
    audit = AUDIT = Audit(args.root, network=not args.no_network)
    try:
        audit.scenario()
    finally:
        out = audit.report()
        if args.json: Path(args.json).write_text(json.dumps(out, indent=1, default=str))
        audit.o.pool.shutdown(wait=False); audit.o.preview_sites.shutdown()
    print('\nproject root:', audit.root)
    return 1 if out['broken'] else 0


if __name__ == '__main__':
    sys.exit(main())
