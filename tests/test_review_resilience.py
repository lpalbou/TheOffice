"""Review resilience and architecture parts (0160).

A reviewer who reads, looks and tests is making progress; a design is looked at, not played; QA that could not
finish runs once more with its check-in direction, then goes to Mara, and work that builds on the delivered files
starts meanwhile; an escalation is reused per task and version; the architecture is its index plus its parts, and
only a change after the architecture task is done clears the agreement, raised once as one task for Mara."""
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
from PIL import Image
import theoffice.engine as engine
from theoffice.engine import Office, ROLES
from theoffice.collaboration_policy import (RunWatch, customer_issue, has_issue, looks_like_design, consulting_kind, is_architecture_file,
                                  NO_PROGRESS_TURNS, MAX_DIRECTIONS, CHECKIN_STOP, BOARD_AUDIT_EVERY, CHECKIN_EVERY)
from theoffice.context_packets import project_packet
from theoffice.role_history import PREVIOUS_PERSONALITIES


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


def call(name, cid, **arguments):
    return dict(name=name, arguments=arguments, call_id=cid)


DIRECTIONS = ['Stop re-reading game.js: test the start button now.', 'Run one browser_test with expected set, then finish_review.',
              'Look at the result once, then give the verdict.', 'Give the verdict now with what you have seen.']


class Model:
    """The fake model of test_checkins: turns come from `turns` (then `default(n)`), check-in answers from `checkins`.
    `prompts` keeps the first message of every run, so a test can read what a run was asked."""
    def __init__(self, turns=(), checkins=(), default=None):
        self.turns, self.checkins, self.default = list(turns), list(checkins), default
        self.prompts, self.checkin_calls, self.n, self.lock = [], [], 0, threading.Lock()

    def generate(self, *args, **kwargs):
        with self.lock:
            if 'checking in on' in kwargs.get('system_prompt', ''):
                self.checkin_calls.append(kwargs['messages'][0]['content'])
                return response(self.checkins.pop(0) if self.checkins else 'continue')
            messages = kwargs.get('messages') or []
            if len(messages) == 1: self.prompts.append(messages[0]['content'])
            self.n += 1
            if self.turns: return self.turns.pop(0)
            return self.default(self.n) if self.default else response('Board in order.')


def same_read(n):
    return response(calls=[call('read_file', f'same{n}', path='game.js')])


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = None

    def tearDown(self):
        if self.o: self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
        self.tmp.cleanup()

    def office(self, model=None):
        self.model = model or Model()
        self.o = Office(self.tmp.name, llm=self.model); self.o.new_project('Ashen Crossing', 'A side-scroller')
        self.write('game.js', 'export function step() {}\n')
        return self.o

    def reopen(self, drop=()):
        """Save, forget the given version flags (a room saved by an older office), and load the room again."""
        self.o._save(); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
        saved = self.o.workspace / '.office.json'; data = json.loads(saved.read_text())
        for key in drop: data.pop(key, None)
        saved.write_text(json.dumps(data))
        self.o = Office(self.tmp.name, llm=self.model)
        return self.o

    def write(self, rel, content):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content) if isinstance(content, bytes) else p.write_text(content)
        return rel

    def png(self, rel, colour='#336699'):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (16, 16), colour).save(p)
        return rel

    def wait(self, run):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if run['status'] not in ('queued', 'running') and not self.o.agents[run['agent']]['busy']: return run
            time.sleep(.005)
        self.fail('Run did not settle')

    def review(self, t):
        t['review'] = {'status': 'running'}
        return self.wait(self.o._start(self.o.agents['Riley'], 'REVIEW task #%d' % t['id'], 'review', t['id']))

    def delivered(self, title, owner, deliverable_type, files=(), preview='', state='review', **fields):
        t = self.o.create_task(title, owner=owner, deliverable_type=deliverable_type, state='backlog', **fields)
        t.update(state=state, preview=preview, evidence=[dict(kind='file', path=p, time=engine.now()) for p in files])
        return t

    def texts(self, kind):
        return [e['text'] for e in self.o.events if e['kind'] == kind]


class ReviewerProgress(Room):
    def test_a_reviewer_reading_and_looking_is_making_progress(self):
        # Blue room, task #2: Riley lists, reads six files, renders twice, then gives the verdict. Nothing here is a stall.
        reads = ['docs/art-direction.md', 'docs/biome1.md', 'assets/palettes.json', 'assets/hero_anim.json', 'game.js', 'design/notes.md']
        turns = ([response(calls=[call('list_files', 'l')])] + [response(calls=[call('read_file', f'r{i}', path=p)]) for i, p in enumerate(reads)]
                 + [response(calls=[call('render_file', 'v1', path='design/hero.png')]), response(calls=[call('render_file', 'v2', path='design/hero.png', width=800, height=400)]),
                    response(calls=[call('finish_review', 'f', verdict='pass', summary='Every visual looked at; the sheet reads at game scale.')]),])
        o = self.office(Model(turns=turns))
        for p in reads: self.write(p, '{}' if p.endswith('.json') else '# notes\n')
        self.png('design/hero.png')
        t = self.delivered('Hero sprite sheet', 'Ada', 'design', files=['design/hero.png', 'assets/palettes.json', 'docs/art-direction.md'])
        run = self.review(t)
        self.assertEqual(run['status'], 'completed', run.get('error'))
        signals = [e['signal'] for e in run['trace'] if e['kind'] == 'checkin']
        self.assertEqual(signals, [])   # no unsolicited check-in while review is progressing
        self.assertEqual((t['review']['status'], t['review']['verdict']), ('complete', 'pass'))

    def test_a_reviewer_repeating_the_same_call_is_still_checked_in_on_and_stopped(self):
        o = self.office(Model(checkins=DIRECTIONS[:2], default=same_read))
        t = self.delivered('Build the game', 'Linus', 'application', preview='index.html'); self.write('index.html', '<h1>Game</h1>')
        run = self.review(t)
        self.assertTrue(run['error'].startswith(CHECKIN_STOP), run['error'])
        checks = [e for e in run['trace'] if e['kind'] == 'checkin']
        self.assertEqual([(c['signal'], c['decision']) for c in checks], [('no_progress', 'direction')] * MAX_DIRECTIONS + [('no_progress', 'stop')])
        self.assertEqual(checks[0]['turn'], 1 + NO_PROGRESS_TURNS)   # the first read was new; the three repeats are the stall
        self.assertIn('without a new read, look, test or verdict', checks[0]['reason'])
        self.assertIn('This is a QA review: reading, looking and testing are its work', self.model.checkin_calls[0])

    def test_progress_rules(self):
        w = RunWatch('review')
        w.tool('browser_test', {'actions': [{'action': 'click', 'selector': '#go'}]}, json.dumps({'passed': False,'steps':[{'action':'click','passed':False}]}), False)
        w.end_turn(''); self.assertEqual(w.idle, 0)                                       # a failing check is information
        w.tool('read_file', {'path': 'a.md'}, 'text', False); w.end_turn(''); self.assertEqual(w.idle, 0)
        w.tool('read_file', {'path': 'a.md'}, 'text', False); w.end_turn(''); self.assertEqual(w.idle, 1)   # the same call again
        w.tool('browser_test', {'actions': 'click'}, 'ERROR: actions must be objects', True); w.end_turn(''); self.assertEqual(w.idle, 2)   # rejected: not executed
        self.assertEqual(w.end_turn('')['signal'], 'no_progress')                          # a turn without a call
        w = RunWatch('review'); w.tool('finish_review', {'verdict': 'pass', 'summary': 'ok'}, 'Verdict recorded.', False); w.end_turn(''); self.assertEqual(w.idle, 0)
        owner = RunWatch()                                                                   # reports with no executed step are not progress
        for i in range(NO_PROGRESS_TURNS - 1): owner.tool('browser_test', {'actions': [i]}, json.dumps({'passed': False}), False); owner.end_turn('')
        owner.tool('browser_test', {}, json.dumps({'passed': False}), False)
        signal = owner.end_turn('')   # (a new read within the read budget is, since 0320: test_orchestration_flow)
        self.assertEqual(signal['signal'], 'no_progress'); self.assertIn('without a file change, a publication, a passing test or a new read within the read budget', signal['text'])


class DesignDeliverable(Room):
    def visual_work(self, preview='design/index.html'):
        o = self.office()
        for p in ('design/hero.png', 'design/ship.png'): self.png(p)
        self.write('design/notes.md', '# Palette\n'); self.write('design/index.html', '<h1>Specimen</h1>')
        t = self.delivered('Hero and ship sprites', 'Ada', 'design', files=['design/hero.png', 'design/notes.md', 'design/ship.png', 'design/hero.png'], preview=preview)
        t['evidence'].append(dict(kind='render', path='design/hero.png', image='old.png', run_id='an-earlier-run'))   # looked at before: not in this review
        run = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], cancel=False, trace=[])
        return t, run, o.tools_for(o.agents['Riley'], run)

    def test_create_task_takes_design_and_says_what_each_type_means(self):
        o = self.office()
        t = o.create_task('Hero sprites', owner='Ada', deliverable_type='design')
        self.assertEqual((t['deliverable_type'], t['audience']), ('design', 'customer'))
        with self.assertRaisesRegex(ValueError, 'application .*design .*document'): o.create_task('X', owner='Ada', deliverable_type='artwork')
        other = o.create_task('Notes', owner='Mara', deliverable_type='document', state='backlog')
        o.update_task(other['id'], {'deliverable_type': 'design'}); self.assertEqual(other['deliverable_type'], 'design')
        with self.assertRaisesRegex(ValueError, 'application, design or document'): o.update_task(other['id'], {'deliverable_type': 'artwork'})
        tool = o.tools_for(o.agents['Theo'], dict(id='plan', agent='Theo', kind='chat', cancel=False))['create_task']
        self.assertIn('design: visual assets, art direction, specimen sheets', tool._tool_definition.parameters['deliverable_type']['description'])
        theo = next(p for n, r, p, c, s in ROLES if n == 'Theo')
        self.assertIn("each teammate's expertise", theo)
        # A room saved with the default before 0160 upgrades on load; 0160 only appended the design sentence to it
        # (that text is now itself a previous default: 0200 added the parallel-work principle).
        # ([0] is the text 0330 replaced.)
        self.assertNotIn('deliverable_type=design', PREVIOUS_PERSONALITIES['Theo'][2])
        self.assertTrue(PREVIOUS_PERSONALITIES['Theo'][1].startswith(PREVIOUS_PERSONALITIES['Theo'][2]))
        self.assertIn('is deliverable_type=design', PREVIOUS_PERSONALITIES['Theo'][1])

    def test_a_design_passes_on_looking_not_playing(self):
        t, run, tools = self.visual_work()
        with self.assertRaisesRegex(ValueError, 'render_file design/hero.png, design/ship.png and judge each picture'): tools['finish_review']('pass', 'Looks right')
        tools['render_file']('design/hero.png')
        with self.assertRaisesRegex(ValueError, r'render_file design/ship.png and judge'): tools['finish_review']('pass', 'Looks right')
        tools['render_file']('design/ship.png')
        with self.assertRaisesRegex(ValueError, r'HTML presentation \(design/index.html\).*no click or keyboard step is needed'): tools['finish_review']('pass', 'Looks right')
        run['browser_checks'] = [dict(target='implementation', passed=False, steps=[dict(action='visible', passed=False)])]
        with self.assertRaisesRegex(ValueError, 'HTML presentation'): tools['finish_review']('pass', 'Looks right')
        run['browser_checks'].append(dict(target='implementation', passed=True, steps=[dict(action='evaluate', passed=True)]))   # opened and looked at: no click
        tools['finish_review']('pass', 'Every sprite reads at game scale; the specimen page shows the palette.')
        self.assertEqual(run['verdict']['verdict'], 'pass')

    def test_broken_presentation_cannot_pass_by_rendering_its_asset_separately(self):
        t, run, tools = self.visual_work()
        for path in ('design/hero.png', 'design/ship.png'): tools['render_file'](path)
        run['browser_checks']=[dict(target='implementation',passed=True,steps=[dict(action='visible',passed=True)],errors=[])]
        t['evidence'].append(dict(kind='render',path='design/index.html',run_id=run['id'],width=1100,height=620,errors=['object-src blocked palette.svg']))
        with self.assertRaisesRegex(ValueError,'standalone asset render or a coverage-gap'):
            tools['finish_review']('pass','SVG checked on its own.',coverage_gaps=['Embedded palette could not be confirmed.'])
        self.assertNotIn('verdict',run)
        # Fixing and redrawing the same page and viewport supersedes its failed render.
        t['evidence'].append(dict(kind='render',path='design/index.html',run_id=run['id'],width=1100,height=620,errors=[]))
        tools['finish_review']('pass','The embedded palette now draws.')
        self.assertEqual(run['verdict']['verdict'],'pass')

    def test_page_errors_in_a_claimed_passing_browser_report_block_pass(self):
        t,run,tools=self.visual_work()
        for path in ('design/hero.png','design/ship.png'):tools['render_file'](path)
        run['browser_checks']=[dict(target='implementation',passed=True,steps=[dict(action='visible',passed=True)],errors=['HTTP 404: palette.svg'])]
        with self.assertRaisesRegex(ValueError,'page/resource errors'):tools['finish_review']('pass','The page loaded.')
        tools['finish_review']('blocked','The palette could not be verified.',coverage_gaps=['Missing palette resource.'])
        self.assertEqual(run['verdict']['verdict'],'blocked')

    def test_a_design_without_a_presentation_needs_only_the_renders_even_beside_code(self):
        t, run, tools = self.visual_work(preview='')
        for p in ('design/hero.png', 'design/ship.png'): tools['render_file'](p)
        tools['finish_review']('pass', 'Both sprites looked at.')   # game.js in the project: not "executable code with nothing published"
        self.assertEqual(run['verdict']['verdict'], 'pass')

    def test_what_a_reviewer_saw_in_a_render_is_a_defect_of_a_design(self):
        t, run, tools = self.visual_work(preview='')
        tools['render_file']('design/hero.png')
        tools['finish_review']('changes_requested', 'The title overlaps the sprite.', defects=['design/hero.png: the title overlaps the sprite at 1100×620'])
        self.assertEqual(run['verdict']['verdict'], 'changes_requested')

    def test_a_customer_design_keeps_the_approval_checkpoint_and_hands_off_when_accepted(self):
        o = self.office()
        self.write('design/index.html', '<h1>Direction</h1>'); self.png('design/hero.png')
        design = self.delivered('Visual direction', 'Ada', 'design', files=['design/hero.png'], preview='design/index.html', audience='customer')
        design['review'] = {'status': 'complete', 'verdict': 'pass', 'source_files': o.source_manifest()}
        self.assertFalse(o.dependency_ready(design))   # implementation waits for the customer's approval, not only QA
        # A replan may not swap a cancelled customer design for work that skips that approval.
        cancelled = self.delivered('First direction', 'Ada', 'design', audience='customer', state='cancelled')
        waiting = o.create_task('Implement the look', owner='Linus', state='todo', dependencies=[cancelled['id']])
        shortcut = o.create_task('Sprites by the engineer', owner='Linus', state='backlog')
        started = []
        with patch.object(o, '_start', lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append(dict(kind=kind, task_id=task_id, task_version=o.task(task_id)['version'], cancel=False)) or started[-1]):
            o.recover_orchestration()
        [run] = [r for r in started if r['task_id'] == waiting['id']]
        with self.assertRaisesRegex(ValueError, 'preserve the customer design approval checkpoint'):
            o.resolve_stall(run, 'replan', 'The first direction was cancelled', 'Build from the engineer\'s sprites.', [shortcut['id']])
        o.update_task(design['id'], {'state': 'done'})
        [implementation] = [t for t in o.tasks if t['title'] == 'Implement accepted design: Visual direction']
        self.assertEqual((implementation['owner'], implementation['design_contract']['task_id']), ('Linus', design['id']))

    def test_an_application_is_still_played(self):
        o = self.office()
        self.write('index.html', '<button id="go">Go</button>')
        t = self.delivered('Menu screen', 'Ada', 'application', files=['index.html', 'js/menu.js'], preview='index.html')
        run = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], cancel=False, trace=[],
                   browser_checks=[dict(target='implementation', passed=True, steps=[dict(action='evaluate', passed=True), dict(action='visible', passed=True)])])
        with self.assertRaisesRegex(ValueError, 'Exercise the app'): o.tools_for(o.agents['Riley'], run)['finish_review']('pass', 'Looks right')
        o.tools_for(o.agents['Riley'], run)['finish_review']('changes_requested', 'Wrong colour', defects=['The button is grey'])
        self.assertEqual(run['verdict']['verdict'], 'blocked')   # an application defect still needs a reproduced failing check


class DesignMigration(Room):
    def test_ada_visual_work_saved_as_an_application_loads_as_a_design(self):
        o = self.office()
        specimen = self.delivered('Design bible', 'Ada', 'application', files=['design/specimen.html', 'design/specimen.css'], preview='design/specimen.html')
        blue = self.delivered('Art direction & hero', 'Ada', 'application', preview='index.html',   # Blue room #2
                              files=['assets/hero/hero_sheet.svg', 'assets/hero/hero_anim.json', 'docs/art-direction.md', 'assets/palettes.json', 'index.html'])
        code = self.delivered('Sprite layer', 'Ada', 'application', files=['js/sprites.js', 'assets/ship.png'])
        audio = self.delivered('Audio notes', 'Ada', 'application', files=['data/music.json', 'docs/audio.md'])
        done = self.delivered('Old design', 'Ada', 'application', files=['design/a.svg'], preview='design/a.html', state='done')
        linus = self.delivered('Icons', 'Linus', 'application', files=['assets/icon.png'])
        todo = self.delivered('Biome art', 'Ada', 'application', state='todo')
        o = self.reopen(drop=('design_type_version',))
        types = {t['title']: t['deliverable_type'] for t in o.tasks}
        self.assertEqual(types, {'Design bible': 'design', 'Art direction & hero': 'design', 'Sprite layer': 'application', 'Audio notes': 'application',
                                 'Old design': 'application', 'Icons': 'application', 'Biome art': 'application'})
        moved = o.task(blue['id'])['deliverable_type_migrated']
        self.assertEqual((moved['previous'], moved['when']), ('application', 'load'))
        said = [e for e in o.events if 'is Ada\'s visual work' in e['text']]
        self.assertEqual(sorted(e['task_id'] for e in said), sorted([specimen['id'], blue['id']]))
        self.assertIn('its presentation is under design/', next(e['text'] for e in said if e['task_id'] == specimen['id']))
        # Once: the next load keeps the saved types.
        o.task(blue['id'])['deliverable_type'] = 'application'
        o = self.reopen()
        self.assertEqual(o.task(blue['id'])['deliverable_type'], 'application')

    def test_legacy_visual_work_delivered_later_is_reviewed_as_a_design(self):
        o = self.office(Model(default=lambda n: response('Reviewed.')))
        t = self.delivered('Boss art', 'Ada', 'application', files=['design/boss.svg', 'design/boss.md'])
        t['review'] = {'status': 'pending'}
        o.tick(); self.wait(next(r for r in o.runs.values() if r['kind'] == 'review'))
        self.assertEqual((t['deliverable_type'], t['deliverable_type_migrated']['when']), ('design', 'review'))
        self.assertIn('"deliverable_type": "design"', self.model.prompts[0])
        self.assertIn('For deliverable_type=design (visual assets, art direction, specimen sheets), look at every delivered visual with render_file', self.model.prompts[0])

    def test_the_classifier(self):
        ada = lambda files, preview='': dict(owner='Ada', deliverable_type='application', preview=preview, evidence=[dict(kind='file', path=p) for p in files])
        self.assertTrue(looks_like_design(ada([], 'design/index.html')))
        self.assertTrue(looks_like_design(ada(['art/hero.PNG', 'notes.md', 'data/palette.json', 'index.html'], 'index.html')))
        self.assertTrue(looks_like_design(ada(['design/style.css', 'design/hero.svg'])))
        self.assertFalse(looks_like_design(ada(['art/hero.png', 'css/site.css'])))
        self.assertFalse(looks_like_design(ada(['notes.md', 'palette.json'])))          # no visual at all
        self.assertFalse(looks_like_design(ada([])))
        self.assertFalse(looks_like_design(dict(ada(['hero.svg']), owner='Linus')))
        self.assertFalse(looks_like_design(dict(ada(['hero.svg']), deliverable_type='document')))


class ReviewRecovery(Room):
    def stopped(self):
        o = self.office(Model(checkins=list(DIRECTIONS), default=same_read))
        self.write('index.html', '<h1>Game</h1>')
        t = self.delivered('Build the game', 'Linus', 'application', preview='index.html')
        child = o.create_task('Level two', owner='Linus', dependencies=[t['id']], state='todo')
        return t, child, self.review(t)

    def test_a_stopped_review_runs_once_more_with_its_direction_then_mara_takes_it(self):
        t, child, first = self.stopped(); o = self.o
        self.assertTrue(first['error'].startswith(CHECKIN_STOP)); self.assertEqual(t['review']['status'], 'failed')
        self.assertFalse(o.dependency_ready(t))
        o.tick()   # review recovery queues QA once; Riley starts it at once; Theo's diagnosis is not needed
        retry = t['review_recovery']
        self.assertEqual((retry['status'], retry['attempts'], retry['runs'], retry['failure_kind'], retry['directions']),
                         ('requeued', 1, [first['id']], 'stalled', DIRECTIONS[:2]))
        self.assertTrue(any(f'QA of #{t["id"]} stopped before a verdict' in x and 'with the last check-in direction' in x for x in self.texts('review')))
        second = next(r for r in o.runs.values() if r['kind'] == 'review' and r is not first)
        self.assertFalse([r for r in o.runs.values() if r['kind'] == 'orchestration'])
        self.assertFalse(o.dependency_ready(t))   # QA queued or running: dependents wait
        self.assertEqual(customer_issue(t)['doing'], 'Riley is testing it again, with the team’s direction from the stopped attempt.')
        self.wait(second)
        prompt = next(p for p in self.model.prompts if 'QA RETRY' in p)
        self.assertIn('stopped before a verdict (' + CHECKIN_STOP, prompt); self.assertIn('The last check-in direction was: “' + DIRECTIONS[1] + '”', prompt)
        self.assertTrue(second['error'].startswith(CHECKIN_STOP))
        started = []
        o.recover_reviews()
        with patch.object(o, '_start', lambda *args, **kwargs: started.append(args)): o.recover_orchestration()
        self.assertEqual(started, [])
        retry = t['review_recovery']
        self.assertEqual((retry['status'], retry['attempts'], retry['runs']), ('escalated', 2, [first['id'], second['id']]))
        [escalation] = [e for e in o.tasks if e.get('escalation_for') == t['id']]
        self.assertEqual((escalation['owner'], escalation['state'], escalation['escalation_version'], escalation['title']),
                         ('Mara', 'todo', t['version'], f'Resolve verification approach for #{t["id"]} (v{t["version"]})'))
        for text in ['QA could not finish twice'] + DIRECTIONS: self.assertIn(text, escalation['context'])
        self.assertTrue(any(f'Mara takes the verification in #{escalation["id"]}' in x for x in self.texts('review')))
        # Delivered, verification pending: work that builds on the files starts; the room is not on hold.
        self.assertTrue(o.dependency_ready(t))
        summary = lambda: o.project_summary(json.loads((o.workspace / '.office.json').read_text()), o.workspace)['status']
        self.assertEqual(summary(), 'in progress')
        escalation['state'] = 'backlog'; o._save(); self.assertEqual(summary(), 'on hold')   # parked: nobody is on it
        escalation['state'] = 'todo'; o._save()
        issue = customer_issue(t); self.assertTrue(has_issue(t))
        self.assertEqual(issue['doing'], 'Mara is settling how to test it with the team; the work done so far is kept.')
        for leak in ('token', 'budget', 'you need', 'please', 'Please', '?'): self.assertNotIn(leak, issue['what'] + issue['doing'])
        o.recover_reviews()   # each stopped run is handled once
        self.assertEqual((len([e for e in o.tasks if e.get('escalation_for') == t['id']]), t['review_recovery']['attempts']), (1, 2))
        self.assertEqual(len([x for x in self.texts('review') if f'QA of #{t["id"]} stopped again' in x]), 1)

    def test_a_provider_failure_of_qa_keeps_theos_technical_recovery(self):
        o = self.office()
        t = self.delivered('Build the game', 'Linus', 'application', preview='index.html'); t['review'] = {'status': 'failed', 'text': 'Provider timed out'}
        o.runs['qa'] = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='failed', error='Provider timed out', cancel=False, trace=[])
        o.recover_reviews(); self.assertNotIn('review_recovery', t)
        started = []
        with patch.object(o, '_start', lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append(kind)): o.recover_orchestration()
        self.assertEqual(started, ['orchestration'])

    def test_a_saved_room_with_a_stopped_review_recovers_on_load(self):
        o = self.office()
        t = self.delivered('Art direction & hero', 'Ada', 'design', files=['design/hero.png'])
        stop = CHECKIN_STOP + ': 2 check-in directions were given and the run made no progress since the last one. Work is saved.'
        t.update(review={'status': 'failed', 'text': stop}, orchestration_recovery=dict(status='failed', reason='qa', decision='retest', task_version=t['version'], attempts=3, error=stop, failure_kind='stalled'))
        o.runs['qa'] = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='failed', error=stop, cancel=False,
                            trace=[dict(kind='checkin', decision='direction', text=DIRECTIONS[0]), dict(kind='checkin', decision='stop', text='bound')])
        o = self.reopen()
        t = o.task(t['id'])
        o.recover_reviews()
        self.assertEqual((t['review'], t['review_recovery']['status'], t['review_recovery']['directions']), ({'status': 'pending'}, 'requeued', [DIRECTIONS[0]]))
        started = []
        with patch.object(o, '_start', lambda *args, **kwargs: started.append(args)): o.recover_orchestration()
        self.assertEqual(started, [])

    def test_an_escalation_whose_run_failed_is_taken_up_once_more(self):
        o = self.office()
        t = self.delivered('Build the game', 'Linus', 'application', preview='index.html'); t['review'] = {'status': 'blocked'}
        e = o.escalate_review(t, 'Coverage needs a feasible test plan')
        stop = 'Stopped after repeated check-ins without progress: 2 directions were given.'   # a stop of Mara's own making (a provider failure is retried more, see test_escalation_retry.py)
        for attempt in range(2):
            e.update(state='backlog', error=stop)
            o.runs[f'm{attempt}'] = dict(id=f'm{attempt}', agent='Mara', kind='peer_review', task_id=e['id'], task_version=e['version'], status='failed', error=stop, cancel=False)
            o.recover_reviews()
        self.assertEqual((e['state'], e['escalation_retried']), ('backlog', True))   # once: the second failure stays parked
        self.assertEqual(len([x for x in self.texts('review') if f'The escalation #{e["id"]} for #{t["id"]} stopped' in x]), 1)

    def test_which_dependencies_open_while_verification_is_pending(self):
        o = self.office()
        work = self.delivered('Engine core', 'Linus', 'application', preview='index.html')
        escalated = lambda t: t.update(review={'status': 'failed'}, review_recovery=dict(status='escalated', task_version=t['version']))
        escalated(work); self.assertTrue(o.dependency_ready(work))
        work['review_recovery']['task_version'] = work['version'] - 1; self.assertFalse(o.dependency_ready(work))   # an older version's record
        work['review_recovery'].update(status='requeued', task_version=work['version']); work['review'] = {'status': 'pending'}
        self.assertFalse(o.dependency_ready(work))
        architecture = self.delivered('Architecture', 'Mara', 'document'); architecture['architecture_document'] = 'docs/architecture.md'; escalated(architecture)
        self.assertFalse(o.dependency_ready(architecture))   # its verdict is the input
        design = self.delivered('Visual direction', 'Ada', 'design', audience='customer'); escalated(design)
        self.assertFalse(o.dependency_ready(design))          # the customer's approval is the input
        review = self.delivered('Peer review', 'Mara', 'document'); review['peer_review'] = True; escalated(review)
        self.assertFalse(o.dependency_ready(review))


class EscalationReuse(Room):
    def test_one_escalation_per_task_and_version(self):
        o = self.office()
        t = self.delivered('Research note', 'Mara', 'application'); t['review'] = {'status': 'blocked'}
        first = o.escalate_review(t, 'Executable code has nothing runnable published')
        self.assertEqual(first['title'], f'Resolve verification approach for #{t["id"]} (v{t["version"]})')
        again = o.escalate_review(t, 'The task is typed application but is a Markdown note')
        self.assertIs(again, first); self.assertEqual(len([e for e in o.tasks if e.get('escalation_for') == t['id']]), 1)
        self.assertIn('Further reason', first['context']); self.assertIn('typed application but is a Markdown note', first['context'])
        self.assertTrue(any(f'already with Mara in #{first["id"]}: the new finding is added to it' in x for x in self.texts('review')))
        first.update(state='backlog', error='The model service failed')
        self.assertIs(o.escalate_review(t, 'Blocked again'), first); self.assertEqual((first['state'], first['error']), ('todo', ''))
        # A version the open escalation was not made for: it cannot decide for the current work.
        t['version'] += 1
        current = o.escalate_review(t, 'Blocked on the new version')
        self.assertIsNot(current, first); self.assertEqual((first['state'], current['escalation_version']), ('cancelled', t['version']))
        self.assertIn('replaced', first['cancellation']['reason'])


INDEX = '# Architecture (index)\n\n## Context\n```mermaid\nflowchart LR\n  Player --> Game\n```\n'
PARTS = {'docs/architecture/01-flows.md': '```mermaid\nsequenceDiagram\n  Player->>Game: start\n```\n',
         'docs/architecture/02-modules.md': '# Modules\n```mermaid\nflowchart TB\n  Input --> State\n```\n',
         'docs/architecture/sub/03-data.md': '## Data\n```mermaid\nerDiagram\n  LEVEL ||--o{ ENEMY : has\n```\n'}
FILES = ['docs/architecture.md'] + sorted(PARTS)


class ArchitectureParts(Room):
    def document(self):
        self.write('docs/architecture.md', INDEX)
        for rel, text in PARTS.items(): self.write(rel, text)
        self.write('docs/architecture/notes.txt', '```mermaid\nflowchart LR\n  Not --> Part\n```\n'); (self.o.workspace / 'docs/architecture/.draft.md').write_text('```mermaid\nflowchart LR\n  Hidden --> Draft\n```\n')

    def agreed(self, state='review'):
        o = self.office(); self.document()
        arch = o.create_architecture_task('Theo'); o._record_architecture(arch, ['Linus', 'Ada', 'Riley']); arch['state'] = state
        return arch

    def edit(self, run_id, rel, text, task=None):
        task = task or self.o.create_task('Notes', owner='Mara', deliverable_type='document', state='backlog')
        run = dict(id=run_id, agent='Mara', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
        return self.o.tools_for(self.o.agents['Mara'], run)['write_file'](path=rel, content=text)

    def test_the_diagrams_are_the_index_then_every_part_in_order(self):
        o = self.office(); self.document()
        state = o.snapshot()['architecture']
        self.assertEqual(state['files'], FILES)
        self.assertEqual([(d['title'], d['mermaid'].split('\n')[0]) for d in state['diagrams']],
                         [('Context', 'flowchart LR'), ('Diagram 2', 'sequenceDiagram'), ('Modules', 'flowchart TB'), ('Data', 'erDiagram')])
        with patch('theoffice.engine.mermaid_diagrams', wraps=engine.mermaid_diagrams) as extract:
            o.snapshot(); o.snapshot(); self.assertEqual(extract.call_count, 0)          # cached by the files' times and sizes
            self.write('docs/architecture/02-modules.md', PARTS['docs/architecture/02-modules.md'] + '```mermaid\nflowchart LR\n  State --> Render\n```\n')
            self.assertEqual(len(o.snapshot()['architecture']['diagrams']), 5); self.assertEqual(extract.call_count, len(FILES))
            o.path('docs/architecture/01-flows.md').unlink()
            self.assertEqual(len(o.snapshot()['architecture']['diagrams']), 4); self.assertEqual(extract.call_count, 2 * len(FILES) - 1)
        arch = o.create_architecture_task('Theo'); record = o._record_architecture(arch, ['Linus'])
        self.assertEqual((record['files'], len(record['diagrams'])), ([f for f in FILES if '01-flows' not in f], 4))
        self.assertEqual(project_packet(o.project, o.tasks, o.agents)['project']['architecture']['files'], record['files'])
        self.assertEqual(consulting_kind('docs/architecture/02-modules.md'), 'architecture')
        self.assertEqual((consulting_kind('approved-designs/hero.png'), consulting_kind('design/specimen.html'), consulting_kind('assets/palette.json')), ('design', 'design', None))   # the wall, not the asset folder
        self.assertFalse(is_architecture_file('docs/architecture/notes.txt')); self.assertTrue(is_architecture_file('docs/architecture/sub/03-data.md'))

    def test_edits_while_the_architecture_task_is_open_keep_the_agreement(self):
        arch = self.agreed(); o = self.o; record = o.project['architecture']
        self.edit('round', 'docs/architecture/02-modules.md', PARTS['docs/architecture/02-modules.md'] + '| Input | Linus | src/input.js |\n', task=arch)
        self.edit('round', 'docs/architecture/04-new.md', '# New\n```mermaid\nflowchart LR\n  A --> B\n```\n', task=arch)
        self.assertEqual((record['agreed_by'], record['changed_at']), (['Linus', 'Ada', 'Riley'], None))
        self.assertNotIn('cleared_version', record)
        self.assertIn('docs/architecture/04-new.md', record['files']); self.assertEqual(len(record['diagrams']), 5)
        self.assertEqual(len([x for x in self.texts('architecture') if 'part of the architecture phase, so the agreement by Linus, Ada, Riley stands' in x]), 1)
        arch['version'] += 1   # Riley's change request: the task's next revision
        self.edit('fix', 'docs/architecture.md', INDEX + '\nRevision 2.\n', task=arch)
        self.assertEqual((record['version'], record['agreed_by']), (arch['version'], ['Linus', 'Ada', 'Riley']))

    def test_a_change_after_the_task_is_done_clears_once_and_mara_gets_one_follow_up(self):
        arch = self.agreed(state='done'); o = self.o; record = o.project['architecture']; agreed = record['version']
        self.edit('later', 'docs/architecture/02-modules.md', '# Modules\n```mermaid\nflowchart TB\n  Input --> Physics\n```\n')
        self.assertEqual((record['agreed_by'], record['version'], record['cleared_version']), ([], agreed + 1, agreed + 1))
        self.assertEqual(record['previous_agreement']['agreed_by'], ['Linus', 'Ada', 'Riley'])
        self.edit('again', 'docs/architecture/02-modules.md', '# Modules\n```mermaid\nflowchart TB\n  Input --> Engine\n```\n')
        self.assertEqual((record['version'], record['cleared_version']), (agreed + 2, agreed + 1))   # cleared once
        self.finished_run(); o.audit_board(); o.project['board_audit_at'] = time.time() - BOARD_AUDIT_EVERY - 1; o.audit_board()
        self.assertFalse([t for t in o.tasks if t.get('architecture_follow_up')])
        self.settle_audits()
        first=len([r for r in o.runs.values() if r['kind']=='audit'])
        for i in range(2):
            self.edit('third-'+str(i),'docs/architecture.md',INDEX+'\nRevision '+str(i+3)+'.\n')
            self.finished_run();o.project['board_audit_at']=0;o.audit_board();self.settle_audits()
        self.assertEqual(len([r for r in o.runs.values() if r['kind']=='audit']),first+2)
        self.assertFalse([t for t in o.tasks if t.get('architecture_follow_up')])
        self.assertFalse(o.dms)

    def settle_audits(self):
        for run in list(self.o.runs.values()): self.wait(run)

    def finished_run(self):
        # An audit needs a run that finished since the previous one (0170): something changed on the board.
        import uuid
        self.o.runs[uuid.uuid4().hex] = dict(id='x', agent='Ada', kind='task', status='completed', finished=engine.now(), trace=[])

    def test_saved_records_take_their_parts_and_an_agreement_cleared_in_the_phase_is_restored(self):
        for state, audited, expect in (('review', 12, 'restored'), ('done', None, 'raised'), ('done', 12, 'already raised')):
            with self.subTest(state=state, audited=audited):
                self.tmp.cleanup(); self.tmp = tempfile.TemporaryDirectory()
                if self.o: self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
                o = self.office(); self.write('docs/architecture.md', '# Index\n\nNo diagram in the index.\n')
                for rel, text in PARTS.items(): self.write(rel, text)
                arch = o.create_architecture_task('Theo'); arch['state'] = state
                o.project['architecture'] = dict(path='docs/architecture.md', version=12, agreed_by=[], agreed_at=None, changed_at='2026-11-10T08:08:18+00:00', task_id=arch['id'],
                                                 diagrams=[], sha256='before', changed_by='Mara', previous_agreement=dict(agreed_by=['Linus', 'Ada', 'Riley'], agreed_at='2026-11-10T01:51:00+00:00', version=0),
                                                 **({'change_audited': audited} if audited else {}))
                o = self.reopen(drop=('architecture_record_version',))
                record = o.project['architecture']
                self.assertEqual((record['files'], len(record['diagrams'])), (['docs/architecture.md'] + sorted(PARTS), 3))
                self.assertNotIn('change_audited', record)
                if expect == 'restored':
                    self.assertEqual((record['agreed_by'], record['agreed_at'], record['changed_at']), (['Linus', 'Ada', 'Riley'], '2026-11-10T01:51:00+00:00', None))
                    self.assertTrue(any('is restored' in e['text'] and e['kind'] == 'architecture' for e in o.events))
                else:
                    self.assertEqual(record['agreed_by'], [])
                    self.assertEqual(record.get('cleared_version'), 12 if expect == 'raised' else None)
                record['version'] = 13; o = self.reopen()   # once: a room saved by this office is not migrated again
                self.assertEqual(o.project['architecture'].get('cleared_version'), 12 if expect == 'raised' else None)


if __name__ == '__main__':
    unittest.main()
