"""Every diagram must render (0290). The office draws each ```mermaid fence with its own pipeline (check-diagrams.mjs:
static/markdown.js and the vendored mermaid, as the wall draws it): a write result says which diagram does not render
and why, the architecture's agreement round does not start and a document review cannot pass while one fails, and the
state carries each diagram's verdict. The real pipeline runs in headless Chrome where the behaviour is the check
itself; elsewhere a fake checker keeps the tests fast."""
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.engine as engine
from theoffice.engine import Office, ROLES, DiagramCheckUnavailable
from theoffice.collaboration_policy import DIAGRAM_STOP, DIAGRAM_CHECK_TURNS, failure_kind, customer_issue

CHECK = engine.run_diagram_check   # the real one, for the tests that replace it
# Mara's default role text before 0290 (engine.ROLES at 869bb48): saved rooms that still have it upgrade on load.
MARA_BEFORE = 'Independently challenge technical proposals and failure assumptions. Compare at least three credible options, including the simplest reversible approach; identify tradeoffs and recommend a concrete course. Own technical escalations separately from Linus implementation and Riley verification. Investigate evidence and constraints; never invent results. Keep technical decisions within the team. Ask Theo to involve the customer only for preferences, scope, budget or outcome tradeoffs. Own the architecture: write and keep docs/architecture.md current before and during implementation, so Linus builds against it and Riley tests against it. Hold it to a top-tier bar, C4-style from the outside in: a context diagram (the product, the people who use it, every external system), then a module/component diagram, then one sequence diagram per key flow; name every interface between modules with its inputs, outputs and contract; give a module-ownership table (module → owner → files) and the acceptance hooks QA will use. Draw every diagram as a fenced ```mermaid block and check that each renders with render_file before you deliver. When the team answers your architecture, address each point: change the document or explain why not.'

GOOD = 'flowchart LR\n  Player --> Game'
BROKEN = 'sequenceDiagram\n  participant P as Player\n  participant S as Rules\n  P->>S: Arrow key\n  S->>S: Tick dtMs; move, collide, eat\n  S-->>P: board'
FIXED = BROKEN.replace('Tick dtMs; move, collide, eat', 'Tick dtMs: move, collide, eat')


def document(second=BROKEN, title='Notes'):
    return f'# {title}\n\n## Context\n```mermaid\n{GOOD}\n```\n\n## Key flows\n```mermaid\n{second}\n```\n'


# The broken flow is the Snake room's: a ';' ends a mermaid statement. Mermaid names line 5 of the diagram, which is line 15
# of the document (the diagram starts on line 11).
NAMED = 'diagram 2 “Key flows” (docs/notes.md line 15): Parse error on line 5: ...>>S: Tick dtMs; move, collide, eat S-- unexpected \',\''


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


def call(name, cid, **arguments):
    return dict(name=name, arguments=arguments, call_id=cid)


class Scripted:
    """Plays each teammate from a script per (agent, kind of request): the n-th model turn of a run gets the n-th entry;
    past the end, the last one. Anything else answers briefly."""
    def __init__(self, scripts):
        self.scripts, self.calls, self.lock = scripts, [], threading.Lock()

    def generate(self, *args, **kwargs):
        system, messages = kwargs.get('system_prompt', ''), kwargs.get('messages', [])
        if 'checking in on' in system: return response('continue')
        agent = system.split(',', 1)[0].replace('You are ', '')
        request = '\n'.join(str(m.get('content')) for m in messages if m.get('role') == 'user')
        turn = sum(1 for m in messages if m.get('role') == 'assistant')
        kind = next((k for k in ('ARCHITECTURE REVISION', 'ARCHITECTURE REVIEW', 'ARCHITECTURE AGREED', 'BOARD AUDIT', 'REVIEW task', 'TASK:') if k in request), '?')
        with self.lock: self.calls.append(dict(agent=agent, kind=kind, turn=turn, request=request))
        script = self.scripts.get((agent, kind))
        if not script: return response('Board in order.' if agent == 'Theo' else 'Done.')
        step = script[min(turn, len(script) - 1)]
        return response(calls=[step]) if isinstance(step, dict) else response(step)


def verdicts(results):
    return [(r['index'], r['ok']) for r in results]


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def office(self, model=None):
        self.model = model or Scripted({})
        self.o = Office(self.tmp.name, llm=self.model); self.o.new_project('Snake')
        self.o.project['board_audit_at'] = time.time() + 3600   # no board audit during a test
        return self.o

    def write(self, rel, content):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
        return p

    def until(self, condition, seconds=90):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition(): return
            self.o.tick(1); time.sleep(.01)
        self.fail('The office did not reach the expected state')

    def results(self, run, name):
        return [e['text'] for e in run['trace'] if e['kind'] == 'tool_result' and e['name'] == name]


class FakeChecker:
    """run_diagram_check without Chrome: a source with BROKEN in it fails on its second line; `unavailable` makes the
    check fail to run. Counts what it is asked to judge."""
    def __init__(self):
        self.asked, self.unavailable = [], None

    def __call__(self, diagrams):
        self.asked.append([d['mermaid'] for d in diagrams])
        if self.unavailable: raise DiagramCheckUnavailable(self.unavailable)
        return [dict(file=d['file'], index=d['index'], title=d['title'], start=d['start'], ok=False, line=d['start'] + 1,
                     error="Parse error on line 2:\n...BROKEN\n---^\nExpecting 'NEWLINE', got 'NODE'") if 'BROKEN' in d['mermaid'] else
                dict(file=d['file'], index=d['index'], title=d['title'], start=d['start'], ok=True, line=None, error=None) for d in diagrams]


class TheRealPipeline(Room):
    def test_a_write_names_the_diagram_that_does_not_render_with_its_line(self):
        model = Scripted({('Mara', 'TASK:'): [call('write_file', 'w', path='docs/notes.md', content=document()),
                                              call('write_file', 'p', path='docs/plain.md', content='# Plain\n\nNo diagram here.'),
                                              call('edit_file', 'e', path='docs/notes.md', pattern='Tick dtMs; move', replacement='Tick dtMs: move'),
                                              call('report_progress', 'ready', status='ready', summary='Research note written and both diagrams render.', next_step='Review the note.')]})
        o = self.office(model)
        o.create_task('Research the game loop', owner='Mara', deliverable_type='document')
        self.until(lambda: any(r['agent'] == 'Mara' and r['status'] == 'completed' for r in o.runs.values()))
        [run] = [r for r in o.runs.values() if r['agent'] == 'Mara']
        written, edited = self.results(run, 'write_file'), self.results(run, 'edit_file')
        self.assertIn('\nDiagrams: 1 of 2 render; ' + NAMED, written[0])
        self.assertTrue(written[0].endswith('A document or design passes review only when every diagram in it renders: fix each one now with edit_file.'), written[0])
        self.assertNotIn('Diagrams:', written[1])   # Markdown without a fence: nothing to check
        self.assertTrue(edited[0].endswith('\nDiagrams: 2 of 2 render.'), edited[0])
        # The engine's own wrapper says the same, from the results it keeps.
        self.assertEqual(verdicts(o.diagram_results(['docs/notes.md'])), [(1, True), (2, True)])

    def test_the_round_waits_for_every_diagram_and_the_run_stops_when_mara_cannot_fix_it(self):
        architecture = document(title='Architecture: Snake').replace('docs/notes.md', 'docs/architecture.md')
        model = Scripted({('Mara', 'TASK:'): [call('write_file', 'w', path='docs/architecture.md', content=architecture), 'Architecture delivered.']})
        o = self.office(model)
        t = o.create_architecture_task('Theo')
        self.write('index.html', '<h1>Snake</h1>'); t['preview'] = 'index.html'   # a published result does not send it to QA
        self.until(lambda: any(r['agent'] == 'Mara' and r['status'] == 'failed' for r in o.runs.values()))
        [run] = [r for r in o.runs.values() if r['agent'] == 'Mara']
        named = NAMED.replace('docs/notes.md', 'docs/architecture.md')
        checks = [e for e in run['trace'] if e['kind'] == 'diagram_check']
        self.assertEqual(len(checks), DIAGRAM_CHECK_TURNS)
        self.assertTrue(checks[0]['text'].startswith('DIAGRAM CHECK: ' + named), checks[0]['text'])
        self.assertIn("The agreement round and Riley's review wait until every diagram renders. Fix each one now with edit_file", checks[0]['text'])
        # Mara saw it after each of her endings, then the run stopped: the round never started.
        endings = [c for c in model.calls if c['agent'] == 'Mara']
        self.assertTrue(all('DIAGRAM CHECK: ' + named in c['request'] for c in endings[2:]), [c['request'][-300:] for c in endings])
        self.assertTrue(run['error'].startswith(DIAGRAM_STOP + ' (the run was told 2 times): ' + named), run['error'])
        self.assertEqual(failure_kind(run['error']), 'diagrams')
        with o.lock:   # the stopped run is settled
            self.assertNotIn('architecture_round', t)
            self.assertFalse([r for r in o.runs.values() if r['kind'] == 'architecture_review'])
            # Parked for the team's technical recovery, never sent to QA as it stands although a page is published.
            self.assertEqual((t['state'], t.get('orchestration_recovery')), ('backlog', None))
        self.assertIn('could not be drawn', customer_issue(t)['what'])
        state = o.snapshot()['architecture']
        self.assertEqual([(d['title'], d['ok']) for d in state['diagrams']], [('Context', True), ('Key flows', False)])
        self.assertTrue(state['diagrams'][1]['error'].startswith('Parse error on line 5:'))
        self.assertIsNone(state['diagrams'][0]['error'])

    def test_after_a_fix_the_round_starts_and_riley_passes_the_architecture(self):
        architecture = document(title='Architecture: Snake')
        model = Scripted({
            ('Mara', 'TASK:'): [call('write_file', 'w', path='docs/architecture.md', content=architecture), 'Architecture delivered.',
                                call('edit_file', 'e', path='docs/architecture.md', pattern='Tick dtMs; move', replacement='Tick dtMs: move'), call('report_progress', 'ready', status='ready', summary='Fixed the key flow and checked the diagrams.', next_step='Review the architecture.')],
            ('Mara', 'ARCHITECTURE REVISION'): [call('report_progress', 'revision-ready', status='ready', summary='Nothing to change: the answers agree.', next_step='Review the architecture.')],
            **{(n, 'ARCHITECTURE REVIEW'): [f'{n}: I agree.'] for n in ('Linus', 'Ada', 'Riley')},
            ('Riley', 'REVIEW task'): [call('read_file', 'r', path='docs/architecture.md'),
                                       call('finish_review', 'v', verdict='pass', summary='Context, flows and ownership are covered.')]})
        o = self.office(model)
        t = o.create_architecture_task('Theo')
        self.until(lambda: t['state'] == 'done')
        [run] = [r for r in o.runs.values() if r['agent'] == 'Mara' and not r.get('architecture_revision')]
        self.assertEqual(len([e for e in run['trace'] if e['kind'] == 'diagram_check']), 1)
        self.assertTrue(self.results(run, 'edit_file')[0].endswith('Diagrams: 2 of 2 render in the architecture.'))
        self.assertEqual(run['diagram_check']['failing'], [])
        reviews = [c for c in model.calls if c['kind'] == 'ARCHITECTURE REVIEW']
        self.assertTrue(reviews and all('The office checked its 2 diagrams: each renders.' in c['request'] for c in reviews))
        self.assertEqual(o.project['architecture']['agreed_by'], ['Linus', 'Ada', 'Riley'])
        [review] = [r for r in o.runs.values() if r['kind'] == 'review']
        self.assertEqual(review['verdict']['diagrams'], dict(checked=2, render=2))
        self.assertEqual([d['ok'] for d in o.snapshot()['architecture']['diagrams']], [True, True])


    def test_the_check_returns_what_it_had_no_time_for_as_unavailable(self):
        self.office()
        diagrams = [dict(file='docs/a.md', index=i, title=f'D{i}', mermaid=GOOD, start=1) for i in (1, 2)]
        self.assertEqual([r['unavailable'] for r in CHECK(diagrams, budget=0)], ['the check ran out of time before this diagram'] * 2)
        self.assertEqual([(r['ok'], r.get('unavailable')) for r in CHECK(diagrams)], [(True, None)] * 2)


class TheReviewGate(Room):
    def delivered(self, content):
        """A Mara research note written outside the tools (so nothing checked it), delivered and waiting for Riley."""
        t = self.o.create_task('Research the game loop', owner='Mara', deliverable_type='document', state='backlog')
        self.write('docs/notes.md', content)
        t['evidence'].append(dict(kind='file', path='docs/notes.md', time=engine.now()))
        t.update(state='review', review={'status': 'pending'})
        return t

    def test_riley_cannot_pass_a_document_while_a_diagram_does_not_render_then_can_after_the_fix(self):
        model = Scripted({('Riley', 'REVIEW task'): [call('read_file', 'r', path='docs/notes.md'),
                                                     call('finish_review', 'p', verdict='pass', summary='The note reads well.'),
                                                     call('finish_review', 'c', verdict='changes_requested', summary='A flow does not draw.', defects=['diagram 2 does not render']),
                                                     'Changes requested.']})
        o = self.office(model)
        t = self.delivered(document())
        self.until(lambda: (t.get('review') or {}).get('status') == 'changes_requested' or t['state'] == 'todo')
        [run] = [r for r in o.runs.values() if r['kind'] == 'review']
        refused = self.results(run, 'finish_review')[0]
        self.assertTrue(refused.startswith(f'ERROR: #{t["id"]} cannot pass while a diagram does not render: ' + NAMED), refused)
        self.assertIn('Request changes instead: finish_review(verdict="changes_requested", defects=[each diagram with its error]) sends it back to Mara.', refused)
        self.assertEqual(run['verdict']['verdict'], 'changes_requested')
        # After the fix the same review passes.
        self.write('docs/notes.md', document(FIXED))
        review = dict(id='again', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], cancel=False,
                      trace=[dict(kind='tool_result', name='read_file', text='…')])
        o.runs['again'] = review
        tools = o.tools_for(o.agents['Riley'], review)
        with self.assertRaisesRegex(ValueError, r'The office has not checked the diagrams of docs/notes\.md for their current content: call finish_review again'):
            tools['finish_review']('pass', 'Fixed.')
        o._prepare_review_diagrams(review)
        self.assertEqual(tools['finish_review']('pass', 'Fixed.'), 'Verdict recorded. Finish with a concise account of evidence and remaining limits.')
        self.assertEqual(review['verdict']['diagrams'], dict(checked=2, render=2))


class Results(Room):
    def setUp(self):
        super().setUp()
        self.checker = FakeChecker()
        self.patch = patch('theoffice.engine.run_diagram_check', self.checker); self.patch.start()

    def tearDown(self):
        self.patch.stop(); super().tearDown()

    def test_ready_submission_cannot_bypass_a_broken_architecture_diagram(self):
        model = Scripted({('Mara', 'TASK:'): [
            call('write_file', 'write', path='docs/architecture.md', content=document('flowchart TB\n  A --> BROKEN')),
            call('report_progress', 'ready', status='ready', summary='Architecture delivered.', next_step='Review it.')
        ]})
        o = self.office(model)
        t = o.create_architecture_task('Theo')
        self.until(lambda: any(r['agent'] == 'Mara' and r['status'] == 'failed' for r in o.runs.values()), seconds=10)
        # A run status is written before the task transition under the same lock.
        with o.lock:
            run = next(r for r in o.runs.values() if r['agent'] == 'Mara')
            self.assertTrue(run['error'].startswith(DIAGRAM_STOP))
            self.assertEqual(len([e for e in run['trace'] if e['kind'] == 'diagram_check']), DIAGRAM_CHECK_TURNS)
            self.assertNotIn('task_submission', run)
            self.assertNotIn('architecture_round', t)
            self.assertEqual(t['state'], 'backlog')
            self.assertFalse(any(r['kind'] in ('architecture_review', 'review') for r in o.runs.values()))

    def test_unchanged_diagrams_are_not_checked_again(self):
        o = self.office()
        self.write('docs/architecture.md', document('flowchart TB\n  A --> BROKEN'))
        files = o._architecture_files()
        self.assertEqual(verdicts(o.check_diagrams(files)), [(1, True), (2, False)])
        self.assertEqual(self.checker.asked, [[GOOD, 'flowchart TB\n  A --> BROKEN']])
        o.check_diagrams(files)
        self.assertEqual(len(self.checker.asked), 1, 'the same content is not checked again')
        self.write('docs/architecture.md', document('flowchart TB\n  A --> BROKEN') + '\nMore prose.\n')
        self.assertEqual(verdicts(o.check_diagrams(files)), [(1, True), (2, False)])
        self.assertEqual(len(self.checker.asked), 1, 'prose changed, no fence did: no check')
        self.write('docs/architecture.md', document('flowchart TB\n  A --> B'))
        self.assertEqual(verdicts(o.check_diagrams(files)), [(1, True), (2, True)])
        self.assertEqual(self.checker.asked[1:], [['flowchart TB\n  A --> B']], 'only the changed fence is checked')
        # A part joins the document: its diagrams are numbered after the index's.
        self.write('docs/architecture/flows.md', '# Flows\n```mermaid\nflowchart LR\n  X --> Y\n```\n')
        self.assertEqual([(r['index'], r['file'], r['start']) for r in o.check_diagrams(o._architecture_files())][2:], [(3, 'docs/architecture/flows.md', 3)])
        # The office lock is never held while Chrome runs.
        with o.lock, self.assertRaisesRegex(RuntimeError, 'without holding the office lock'): o.check_diagrams(files)

    def test_what_a_check_judged_is_kept_and_the_rest_is_asked_again(self):
        o = self.office()
        self.write('docs/notes.md', document('flowchart TB\n  A --> Later'))
        judged = self.checker
        def partly(diagrams):   # the check ran out of time after the first diagram
            first = judged(diagrams[:1])
            return first + [dict(d, ok=None, error=None, line=None, unavailable='the check ran out of time before this diagram') for d in diagrams[1:]]
        with patch('theoffice.engine.run_diagram_check', partly):
            self.assertEqual([(r['ok'], r.get('unavailable')) for r in o.check_diagrams(['docs/notes.md'])], [(True, None), (None, 'the check ran out of time before this diagram')])
        o.check_diagrams(['docs/notes.md'])
        self.assertEqual(judged.asked, [[GOOD], ['flowchart TB\n  A --> Later']])

    def test_the_snapshot_carries_the_office_verdict_on_each_diagram(self):
        o = self.office()
        self.write('docs/architecture.md', document('flowchart TB\n  A --> BROKEN'))
        state = o.snapshot()['architecture']
        self.assertEqual([(d['ok'], d['error']) for d in state['diagrams']], [(None, None), (None, None)])   # never checked
        o.check_diagrams(o._architecture_files())
        state = o.snapshot()['architecture']
        self.assertEqual([(d['title'], d['ok']) for d in state['diagrams']], [('Context', True), ('Key flows', False)])
        self.assertEqual((state['diagrams'][0]['error'], state['diagrams'][1]['error']), (None, "Parse error on line 2:\n...BROKEN\n---^\nExpecting 'NEWLINE', got 'NODE'"))
        self.assertEqual(set(state['diagrams'][0]), {'title', 'mermaid', 'ok', 'error'})

    def test_a_check_that_cannot_run_is_reported_and_never_counts_as_rendering(self):
        o = self.office()
        self.write('docs/architecture.md', document(GOOD.replace('Game', 'Score')))
        self.checker.unavailable = 'the check took longer than 20 s'
        results = o.check_diagrams(o._architecture_files())
        self.assertEqual([(r['ok'], r['unavailable']) for r in results], [(None, 'the check took longer than 20 s')] * 2)
        note = o.diagram_note(results, architecture=True)
        self.assertEqual(note, 'Diagrams: 0 of 2 render in the architecture; diagram check unavailable: the check took longer than 20 s (diagrams 1, 2). '
                               'Look at those with render_file: the office could not judge them, so they do not count as rendering.')
        self.assertEqual([d['error'] for d in o.snapshot()['architecture']['diagrams']], ['diagram check unavailable: the check took longer than 20 s'] * 2)
        self.assertIn('The office could not check every diagram (diagram check unavailable: the check took longer than 20 s (diagrams 1, 2)): render each one with render_file',
                      o._diagram_status(o._architecture_files()))
        # Not a verdict: the next check asks again, and its verdict replaces the reason.
        self.checker.unavailable = None
        self.assertEqual(verdicts(o.check_diagrams(o._architecture_files())), [(1, True), (2, True)])
        self.assertEqual(len(self.checker.asked), 2)
        # The pipeline itself failing to start is unavailable too, said in the write result, never a failed write.
        self.write('docs/architecture.md', document(GOOD.replace('Game', 'Level')))
        with patch('theoffice.engine.run_diagram_check', side_effect=RuntimeError('boom')):
            self.assertEqual(o.diagram_write_note('docs/architecture.md'), 'Diagrams: diagram check unavailable: RuntimeError: boom.')
        with patch('theoffice.engine.subprocess.Popen', side_effect=FileNotFoundError):
            with self.assertRaisesRegex(DiagramCheckUnavailable, 'Node.js is not installed'): CHECK([dict(mermaid=GOOD)])

    def test_which_writes_are_checked(self):
        o = self.office()
        self.write('docs/architecture.md', '# Architecture\n\nNo diagram yet.')
        self.assertEqual(o.diagram_write_note('docs/architecture.md'), 'Diagrams: the architecture has none yet; draw each one as a fenced ```mermaid block.')
        self.write('docs/architecture/flows.md', document('flowchart TB\n  A --> BROKEN'))
        note = o.diagram_write_note('docs/architecture/flows.md')
        self.assertTrue(note.startswith('Diagrams: 1 of 2 render in the architecture; diagram 2 “Key flows” (docs/architecture/flows.md line 12): Parse error on line 2'), note)
        self.assertTrue(note.endswith("The agreement round and Riley's review wait until every diagram renders: fix each one now with edit_file."), note)
        self.write('notes/ideas.markdown', document('flowchart TB\n  A --> BROKEN'))
        self.assertIn('Diagrams: 1 of 2 render; diagram 2', o.diagram_write_note('notes/ideas.markdown'))
        self.write('notes/plain.md', '# Plain')
        self.write('src/flow.js', '// ```mermaid\n')
        self.assertEqual((o.diagram_write_note('notes/plain.md'), o.diagram_write_note('src/flow.js'), o.diagram_write_note('../outside.md')), ('', '', ''))

    def test_the_round_does_not_start_on_a_diagram_that_does_not_render(self):
        o = self.office()
        t = o.create_architecture_task('Theo')
        t['state'] = 'ongoing'
        self.write('docs/architecture.md', document('flowchart TB\n  A --> BROKEN'))
        o.check_diagrams(o._architecture_files())
        run = dict(id='delivery', agent='Mara', kind='task', task_id=t['id'], task_version=t['version'])
        with o.lock: took_over = o._architecture_delivered(o.agents['Mara'], t, run)
        self.assertTrue(took_over)
        self.assertNotIn('architecture_round', t)
        hold = f'The agreement round on #{t["id"]} does not start: diagram 2 “Key flows” (docs/architecture.md line 12): Parse error on line 2: ...BROKEN unexpected \'NODE\' (expected \'NEWLINE\'). Mara fixes the diagrams first.'
        self.assertEqual((t['state'], t['error']), ('todo', hold))
        self.assertIn(hold, [e['text'] for e in o.events if e['kind'] == 'architecture'])
        # Fixed and checked: the round starts and the hold is cleared.
        self.write('docs/architecture.md', document('flowchart TB\n  A --> B'))
        o.check_diagrams(o._architecture_files())
        t['state'] = 'ongoing'
        with o.lock: self.assertTrue(o._architecture_delivered(o.agents['Mara'], t, run))
        self.assertEqual((t['architecture_round']['status'], t['error'], 'diagram_hold' in t), ('reviewing', '', False))
        self.assertEqual(o._diagram_status(o._architecture_files()), 'The office checked its 2 diagrams: each renders.')

    def test_the_diagram_gate_applies_to_the_owner_of_the_architecture_only(self):
        o = self.office()
        t = o.create_architecture_task('Theo'); notes = o.create_task('Notes', owner='Mara', deliverable_type='document')
        self.write('docs/architecture.md', document('flowchart TB\n  A --> BROKEN'))
        mara, linus = o.agents['Mara'], o.agents['Linus']
        for agent, run in ((linus, dict(id='l', kind='task', task_id=t['id'], task_version=0)), (mara, dict(id='n', kind='task', task_id=notes['id'], task_version=0)), (mara, dict(id='c', kind='chat'))):
            self.assertIsNone(o._diagram_gate(agent, dict(run, cancel=False, trace=[])))
        run = dict(id='m', kind='task', task_id=t['id'], task_version=t['version'], cancel=False, trace=[])
        first = o._diagram_gate(mara, run)
        self.assertTrue(first.startswith('DIAGRAM CHECK: diagram 2 “Key flows” (docs/architecture.md line 12)'), first)
        self.assertEqual(run['diagram_check_turns'], 1)
        # No turn left: it stops at once.
        with self.assertRaisesRegex(RuntimeError, r'^Stopped: the diagrams still do not render \(the run was told 1 time\): diagram 2'):
            o._diagram_gate(mara, run, turns_left=False)


class Roles(unittest.TestCase):
    def test_mara_knows_every_diagram_must_render_and_saved_rooms_upgrade(self):
        mara = {n: p for n, r, p, c, s in ROLES}['Mara']
        self.assertIn('the diagrams that show them, each verified to render', mara)
        root = tempfile.mkdtemp()
        office = Office(root, llm=Scripted({})); office.new_project('Old room')
        office.agents['Mara']['personality'] = MARA_BEFORE
        office._save(); office.pool.shutdown(); office.preview_sites.shutdown()
        reopened = Office(root, llm=Scripted({}))
        try: self.assertEqual(reopened.agents['Mara']['personality'], mara)
        finally: reopened.pool.shutdown(); reopened.preview_sites.shutdown()

    def test_a_diagram_stop_is_a_technical_failure_the_team_recovers(self):
        error = DIAGRAM_STOP + ' (the run was told 2 times): diagram 2 “DB” (docs/a.md line 3): Parse error: connection timeout unavailable'
        self.assertEqual(failure_kind(error), 'diagrams')   # the diagrams' own words never make it a provider failure
        issue = customer_issue(dict(title='Architecture: Snake', state='backlog', error=error))
        self.assertEqual((issue['kind'], issue['what']), ('diagrams', 'A diagram in “Architecture: Snake” could not be drawn, so the work stopped before anyone reviews it. Everything it saved is kept.'))


if __name__ == '__main__':
    unittest.main()
