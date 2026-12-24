"""Orchestration flow (0320): QA and Theo's diagnosis are bound to the task's own files; no task is stranded; a restart
is not a stall; reading and consulting are progress within a read budget, a routine check-in uses no direction, and the
check-in sees the tool calls; each deliverable type is asked for and delivered its own way; an assert without an expected
value is a look, not a failure and not a check."""
import copy
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office, ReviewSourceChanged
from theoffice.collaboration_policy import (RunWatch, check_outcome, read_budget, delivery_rule, unrelated_stop, READ_BUDGET_TURNS, READ_BUDGET_ARTIFACT_TURNS,
                                  NO_PROGRESS_TURNS, MAX_DIRECTIONS, CHECKIN_EVERY, CHECKIN_STOP, RECOVERY_RESTARTS, DIAGNOSIS_RETRY_AFTER, DM_RESUMES,
                                  TECHNICAL_RECOVERY_ATTEMPTS)
from theoffice.browser_actions import normalize_actions, to_runner, judge, UNASSERTED


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


def ago(seconds):
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat(timespec='seconds')


def read(i, path='game.js'):
    return dict(name='read_file', arguments={'path': path}, call_id=f'read{i}')


def write(i):
    return dict(name='write_file', arguments={'path': f'mod{i}.js', 'content': f'export const part = {i};'}, call_id=f'write{i}')


def ready():
    return response(calls=[dict(name='report_progress', arguments={'status': 'ready', 'summary': 'Completed the assigned work using the inspected and updated files.', 'next_step': 'Review the result.'}, call_id='ready')])


class Model:
    """Owner turns come from `owner` (then `default(n)`, else a read of game.js forever); check-in answers from `checkins`."""
    def __init__(self, owner=(), checkins=(), default=None):
        self.owner, self.checkins, self.default = list(owner), list(checkins), default
        self.checkin_calls, self.requests, self.n = [], [], 0

    def generate(self, *args, **kwargs):
        if 'checking in on' in kwargs.get('system_prompt', ''):
            self.checkin_calls.append(dict(prompt=kwargs['messages'][0]['content']))
            return response(self.checkins.pop(0))
        self.requests.append(kwargs['messages'][0]['content']); self.n += 1
        if self.owner: return self.owner.pop(0)
        return self.default(self.n) if self.default else response(calls=[read(self.n)])


class Room(unittest.TestCase):
    model = None

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=self.model or object()); self.o.new_project('Game')
        self.started = []

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def write(self, rel, text):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)

    def capture(self):
        """Runs the office starts are recorded, not executed."""
        def start(a, prompt, kind, task_id=None, extra=None, defer=False):
            self.started.append(dict(agent=a['name'], kind=kind, prompt=prompt, task_id=task_id)); return {}
        self.o._start = start

    def events(self, kind=None, text=''):
        return [e for e in self.o.events if (kind is None or e['kind'] == kind) and text in e['text']]

    def app(self):
        """Linus's game: a page, its modules and the data and pictures they load; around it, Ada's and Mara's unrelated files."""
        self.write('index.html', '<link rel="stylesheet" href="style.css"><script type="module" src="js/main.js"></script>')
        self.write('js/main.js', "import { draw } from './draw.js';\nfetch('data/level.json').then(r => r.json());\n")
        self.write('js/draw.js', 'export function draw() {}\n')
        self.write('style.css', 'body { background: url(design/bg.svg) }')
        self.write('data/level.json', '{"tiles": "design/tiles.png"}')
        self.write('design/bg.svg', '<svg/>'); self.write('design/tiles.png', 'png')
        self.write('design/hero-other.svg', '<svg/>')          # Ada's work on another task
        self.write('docs/research.md', '# Mara\'s research')    # Mara's work on another task
        self.write('docs/brief.md', '# What the game is')
        self.write('README.md', '# Game')
        t = self.o.create_task('Build the game', owner='Linus', state='backlog')
        t.update(preview='index.html', evidence=[dict(kind='file', path='js/main.js'), dict(kind='file', path='js/draw.js')], input_paths=['docs/brief.md'])
        return t


class SourceBinding(Room):
    def test_the_binding_is_the_tasks_own_files_and_what_they_load_not_the_workspace(self):
        t = self.app()
        palette = self.o.create_task('Palette', owner='Ada', state='backlog', deliverable_type='design')
        palette['evidence'] = [dict(kind='file', path='design/palette.json')]; self.write('design/palette.json', '{}')
        self.write('tools/__init__.py', ''); self.write('tools/cli.py', 'from tools import helper\n'); self.write('tools/helper.py', 'x = 1\n')
        self.write('notes/a.md', 'a'); self.write('notes/b.md', 'b')
        t.update(dependencies=[palette['id']], program=dict(command='python3 -m tools.cli', build_command=''), input_paths=['docs/brief.md', 'notes'])
        bound = self.o.review_sources(t)
        for rel in ('index.html', 'js/main.js', 'js/draw.js', 'style.css', 'data/level.json', 'design/bg.svg', 'design/tiles.png', 'docs/brief.md',
                    'notes/a.md', 'notes/b.md', 'design/palette.json', 'tools/cli.py', 'tools/helper.py'):
            self.assertIn(rel, bound)
        for rel in ('design/hero-other.svg', 'docs/research.md', 'README.md'):
            self.assertNotIn(rel, bound)
        self.assertEqual(bound['js/draw.js'], self.o.source_manifest()['js/draw.js'])
        self.assertIn('README.md', self.o.review_sources(t, read=['README.md']))   # what the review run read joins it

    def review(self, t):
        t['state'] = 'review'
        run = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='running', cancel=False, trace=[],
                   source_files=self.o.review_sources(t), read_paths=[])
        self.o.runs['qa'] = run
        return run, self.o.tools_for(self.o.agents['Riley'], run)

    def test_a_review_survives_a_teammates_unrelated_write_and_stops_when_a_file_it_read_changes(self):
        t = self.app(); run, tools = self.review(t)
        self.write('design/hero-other.svg', '<svg><circle/></svg>'); self.write('docs/research.md', '# More research')
        self.assertIn('Verdict recorded', tools['finish_review']('blocked', 'The pause key is not testable yet.', coverage_gaps=['pause']))
        run.pop('verdict')
        tools['read_file'](path='README.md')
        self.assertEqual(run['read_paths'], ['README.md']); self.assertIn('README.md', run['source_files'])
        tools['finish_review']('blocked', 'Gap.', coverage_gaps=['pause'])        # unchanged since it was read: the verdict holds
        self.assertIn('README.md', run.pop('verdict')['source_files'])
        self.write('README.md', '# Game, renamed')
        with self.assertRaises(ReviewSourceChanged): tools['finish_review']('blocked', 'Gap.', coverage_gaps=['pause'])

    def test_a_review_follows_a_file_a_teammate_is_working_on_and_names_what_changed(self):
        """Ada revises the design the reviewed work loads: her task has its own review, so this one is not thrown away.
        The task's own files, and a file nobody's task produces, still restart it, and the error says which."""
        t = self.app(); ada = self.o.create_task('Background', owner='Ada', state='backlog', deliverable_type='design'); ada['state'] = 'ongoing'
        run, tools = self.review(t); run['created'] = ago(60)
        self.assertIn('design/bg.svg', run['source_files'])          # bound: the page's stylesheet loads it
        self.write('design/bg.svg', '<svg><rect/></svg>')
        ada['evidence'] = [dict(kind='file', path='design/bg.svg', time=ago(5))]   # written by Ada's run during this review
        self.assertEqual(self.o.review_interrupted(t, run), [])
        self.assertEqual(run['source_files']['design/bg.svg'], self.o.source_manifest()['design/bg.svg'])   # followed, not ignored
        self.assertIn('Verdict recorded', tools['finish_review']('blocked', 'The pause key is not testable yet.', coverage_gaps=['pause']))
        run.pop('verdict')
        ada['evidence'] = [dict(kind='file', path='design/bg.svg', time=ago(600))]  # an earlier write is not this change
        self.write('design/bg.svg', '<svg><circle/></svg>')
        self.assertEqual(self.o.review_interrupted(t, run), ['design/bg.svg'])
        run['source_files'] = self.o.review_sources(t)
        self.write('js/draw.js', 'export function draw() { return 1 }\n')           # the reviewed task's own file
        ada['evidence'].append(dict(kind='file', path='js/draw.js', time=ago(1)))   # even when a teammate wrote it too
        with self.assertRaises(ReviewSourceChanged) as stopped: tools['finish_review']('blocked', 'Gap.', coverage_gaps=['pause'])
        self.assertIn('Changed: js/draw.js.', str(stopped.exception))

    def test_a_passed_review_stays_current_and_acceptable_while_unrelated_files_change(self):
        t = self.app()
        t.update(state='review', review=dict(status='complete', verdict='pass', source_files=self.o.review_sources(t, read=['README.md'])))
        self.write('design/hero-other.svg', '<svg><rect/></svg>'); self.write('src/enemy.js', 'export const enemy = 1;')
        self.o.refresh_review_sources(); self.o._save()
        self.assertEqual(t['review']['status'], 'complete')
        self.assertEqual(self.o.projects()[0]['status'], 'waiting for customer')
        self.o.update_task(t['id'], {'state': 'done'})   # the snapshot holds the reviewed files as QA saw them
        self.assertEqual((t['state'], t['accepted_by']), ('done', 'customer'))

    def test_a_passed_review_is_invalidated_when_a_file_it_read_changes(self):
        t = self.app()
        t.update(state='review', review=dict(status='complete', verdict='pass', source_files=self.o.review_sources(t, read=['README.md'])))
        self.write('README.md', '# Changed after QA')
        self.o.refresh_review_sources()
        self.assertEqual(t['review'], {'status': 'pending'})

    def test_a_diagnosis_survives_unrelated_writes_and_stops_when_its_task_changes(self):
        t = self.app(); theo = self.o.agents['Theo']
        t['orchestration_recovery'] = dict(status='running', reason='owner', task_version=t['version'], source_files=self.o.review_sources(t), attempts=1)
        run = dict(id='diagnosis', agent='Theo', kind='orchestration', task_id=t['id'], task_version=t['version'], cancel=False)
        self.write('design/hero-other.svg', '<svg><path/></svg>'); self.write('docs/research.md', '# Rewritten')
        self.o._guard(theo, run)
        self.assertEqual(self.o.resolve_stall(run, 'retry', 'The owner continues with smaller steps.'), 'Decision recorded: retry')
        t['orchestration_recovery'].update(status='running')
        self.write('data/level.json', '{"tiles": "design/tiles.png", "rows": 3}')   # loaded by its page
        with self.assertRaises(ReviewSourceChanged): self.o._guard(theo, run)

    def test_the_architecture_review_stays_bound_to_the_architecture_alone(self):
        self.write('docs/architecture.md', '# Architecture'); self.write('index.html', '<h1>Game</h1>')
        arch = self.o.create_task('Architecture', owner='Mara', state='backlog', deliverable_type='document'); arch['architecture_document'] = True
        run = dict(kind='review', task_id=arch['id'], source_files=self.o.review_sources(arch))
        self.o._bind_read(run, 'index.html')
        self.assertEqual((set(run['source_files']), run['read_paths']), ({'docs/architecture.md'}, ['index.html']))
        self.assertEqual(set(self.o.review_sources(arch, read=['index.html'])), {'docs/architecture.md'})


class NeverStrand(Room):
    def stalled(self, **recovery):
        t = self.o.create_task('Input module', owner='Linus', state='backlog')
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=t['id'], task_version=t['version'], status='failed', error='Provider timed out', cancel=False)
        self.o.runs['theo'] = dict(id='theo', agent='Theo', kind='orchestration', task_id=t['id'], task_version=t['version'], status='failed', cancel=False, finished=ago(600))
        t['orchestration_recovery'] = dict(dict(status='failed', reason='owner', task_version=t['version'], attempts=2), **recovery)
        return t

    def test_a_diagnosis_stopped_by_its_files_changing_is_restarted_without_counting_an_attempt(self):
        t = self.stalled(error='Project files changed during manager diagnosis.', retryable=True, cause='sources')
        self.capture(); self.o.recover_orchestration()
        [run] = self.started
        self.assertEqual((run['agent'], run['kind'], run['task_id']), ('Theo', 'orchestration', t['id']))
        rec = t['orchestration_recovery']
        self.assertEqual((rec['status'], rec['attempts'], rec['restarted_after']), ('running', 2, 'sources'))
        self.assertIn('RESTARTED', run['prompt']); self.assertEqual(t['recovery_restarts']['count'], 1)
        self.assertEqual(unrelated_stop(dict(error='Project files changed during manager diagnosis.')), 'sources')   # as saved before this change

    def test_a_diagnosis_saved_as_interrupted_by_a_restart_is_restarted(self):
        t = self.stalled(error='Manager diagnosis interrupted by restart.', attempts=1)   # saved by earlier builds: failed, not retryable
        self.assertEqual(unrelated_stop(t['orchestration_recovery']), 'restart')
        self.capture(); self.o.recover_orchestration()
        self.assertEqual([r['kind'] for r in self.started], ['orchestration'])

    def test_restarts_are_bounded_per_version_and_the_room_hears_it(self):
        t = self.stalled(error='Project files changed during manager diagnosis.', retryable=True, cause='sources')
        t['recovery_restarts'] = dict(version=t['version'], count=RECOVERY_RESTARTS, causes=[])
        self.capture(); self.o.recover_orchestration()
        self.assertEqual(self.started, [])
        self.o.rescue_stranded()
        [event] = self.events('stuck')
        self.assertIn(f'stopped {RECOVERY_RESTARTS} times by causes unrelated to the work', event['text'])

    def test_a_stranded_task_gets_one_fresh_diagnosis_then_a_resume_then_a_stuck_event(self):
        t = self.stalled(error='Theo did not select a recovery action.')
        self.capture(); self.o.recover_orchestration()
        self.assertEqual(self.started, [])                          # no automatic path is left
        self.o.tick(.1)                                             # the office's tick looks for it
        self.assertEqual(([r for r in self.started if r['kind'] == 'orchestration'], list(t['rescue'])), ([], ['epoch', 'since']))   # found; the rescue waits
        self.started.clear(); self.o.rescue_stranded()
        self.assertEqual(self.started, [])                          # too early: DIAGNOSIS_RETRY_AFTER has not passed
        t['rescue']['since'] = ago(DIAGNOSIS_RETRY_AFTER + 1); self.o.rescue_stranded()
        [run] = self.started
        self.assertEqual(run['kind'], 'orchestration'); self.assertIn('OFFICE RESCUE', run['prompt'])
        self.assertEqual((t['orchestration_recovery']['status'], t['orchestration_recovery']['attempts']), ('running', TECHNICAL_RECOVERY_ATTEMPTS))
        self.assertTrue(self.events('task', 'Theo diagnoses it afresh'))
        # Theo's fresh diagnosis stops without a decision as well: the office resumes the task.
        t['orchestration_recovery'].update(status='failed', error='Theo did not select a recovery action.')
        self.o.rescue_stranded(); t['rescue']['since'] = ago(DIAGNOSIS_RETRY_AFTER + 1); self.o.rescue_stranded()
        self.assertEqual((t['state'], t['version']), ('todo', 1)); self.assertNotIn('orchestration_recovery', t)
        self.assertIn('The office resumed this task', t['restart_note'])
        self.assertTrue(self.events('task', f'#{t["id"]} resumed by the office'))
        # It stops again with no way forward: the room hears that it is stuck, once.
        t['state'] = 'backlog'
        self.o.runs['again'] = dict(id='again', agent='Linus', kind='task', task_id=t['id'], task_version=t['version'], status='failed', error='Provider timed out', cancel=False)
        t['orchestration_recovery'] = dict(status='failed', reason='owner', task_version=t['version'], attempts=3, error='Theo did not select a recovery action.')
        for _ in range(4):
            self.o.rescue_stranded(); t['rescue']['since'] = ago(DIAGNOSIS_RETRY_AFTER + 1)
        [stuck] = self.events('stuck')
        self.assertIn('is stuck', stuck['text']); self.assertEqual(t['state'], 'backlog'); self.assertEqual(len(self.started), 1)

    def test_a_stranded_review_is_tested_again(self):
        t = self.o.create_task('Physics', owner='Linus', state='backlog'); t.update(state='review', review={'status': 'failed', 'text': 'Provider timed out'})
        self.o.runs['qa'] = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='failed', error='Provider timed out', cancel=False)
        t['orchestration_recovery'] = dict(status='failed', reason='qa', task_version=t['version'], attempts=3, error='Theo did not select a recovery action.')
        t['rescue'] = dict(epoch=0, diagnosed=ago(900), since=ago(DIAGNOSIS_RETRY_AFTER + 1))
        self.capture(); self.o.rescue_stranded()
        self.assertEqual((t['state'], t['review'], t['version']), ('review', {'status': 'pending'}, 0))
        self.assertTrue(self.events('task', 'so Riley tests it again'))

    def test_an_audit_nudge_resumes_a_task_whose_recovery_failed_past_the_message_cap(self):
        linus = self.o.agents['Linus']
        stranded = self.stalled(error='Project files changed during manager diagnosis.', retryable=True)
        stranded['dm_resumes'] = [dict(time=ago(3600), dm=f'd{i}', sender='Theo') for i in range(DM_RESUMES)]
        with self.o.lock: self.o._resume_from_dm(dict(id='nudge', sender='Theo', text='Resume it.', task_id=stranded['id'], audit_run='audit'), linus)
        self.assertEqual(stranded['state'], 'todo'); self.assertTrue(stranded['dm_resumes'][-1]['past_cap'])
        capped = self.o.create_task('Sprites loader', owner='Linus', state='backlog'); capped['resume_required'] = True
        capped['dm_resumes'] = [dict(time=ago(3600), dm=f'e{i}', sender='Theo') for i in range(DM_RESUMES)]
        with self.o.lock: self.o._resume_from_dm(dict(id='plain', sender='Theo', text='Resume it.', task_id=capped['id'], audit_run='audit'), linus)
        self.assertEqual(capped['state'], 'backlog')     # its recovery did not fail: the cap holds


class RestartIsNotAStall(Room):
    def test_an_interrupted_owner_run_goes_back_to_todo_without_a_diagnosis(self):
        t = self.o.create_task('Level loader', owner='Linus', state='backlog'); t['error'] = 'Revision discussion interrupted; move to To do to resume.'
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=t['id'], task_version=t['version'], status='interrupted',
                                    error='Server stopped. Resume explicitly from the task card.', cancel=False)
        self.capture(); self.o.recover_orchestration()
        self.assertEqual(self.started, [])
        self.assertEqual((t['state'], t['error']), ('todo', '')); self.assertIn('office restart', t['restart_note'])
        self.assertNotIn('orchestration_recovery', t)
        self.assertTrue(self.events('task', 'no diagnosis is needed'))

    def test_an_interrupted_review_runs_again_without_a_diagnosis(self):
        t = self.o.create_task('Physics', owner='Linus', state='backlog')
        t.update(state='review', review={'status': 'failed', 'text': 'Review interrupted; run QA again.'}, resume_required=True)
        self.o.runs['qa'] = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='interrupted',
                                 error='Server stopped. Resume explicitly from the task card.', cancel=False)
        self.capture(); self.o.recover_orchestration()
        self.assertEqual(self.started, [])
        self.assertEqual((t['review']['status'], t['resume_required']), ('pending', False))

    def test_a_restart_resumes_work_only_from_its_own_column(self):
        t = self.o.create_task('Physics', owner='Linus', state='backlog')   # moved out of Review while its QA run was interrupted
        self.o.runs['qa'] = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='interrupted',
                                 error='Server stopped. Resume explicitly from the task card.', cancel=False)
        self.assertNotEqual(self.o._recovery_plan(t)['action'], 'restart')
        t.update(state='review', review={'status': 'failed', 'text': 'Review interrupted; run QA again.'})
        self.assertEqual(self.o._recovery_plan(t)['action'], 'restart')

    def test_a_diagnosis_interrupted_by_a_restart_is_dropped_at_load_and_the_task_is_diagnosed_afresh(self):
        t = self.o.create_task('Input module', owner='Linus', state='backlog')
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=t['id'], task_version=t['version'], status='failed', error='Provider timed out', cancel=False)
        t['orchestration_recovery'] = dict(status='running', reason='owner', task_version=t['version'], attempts=1, source_files={})
        self.o.project['orchestration_recovery'] = dict(status='running', reason='kickoff', attempts=1)
        self.o._save(); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
        self.o = Office(self.tmp.name, llm=object())
        self.assertEqual((self.o.project['orchestration_recovery']['retryable'], self.o.project['orchestration_recovery']['cause']), (True, 'restart'))   # the kickoff's is retried
        saved = self.o.task(t['id'])
        self.assertNotIn('orchestration_recovery', saved)
        self.assertEqual((saved['orchestration_recovery_history'][-1]['status'], saved['recovery_restarts']['count']), ('interrupted', 1))
        self.capture(); self.o.recover_orchestration()
        self.assertEqual([r['kind'] for r in self.started], ['orchestration'])


class Progress(unittest.TestCase):
    def turn(self, w, *calls):
        for name, args, result, failed in calls: w.tool(name, args, result, failed)
        return w.end_turn('')

    def test_new_look_ups_are_progress_within_the_read_budget(self):
        w = RunWatch('task', 'application')
        for i in range(READ_BUDGET_TURNS):
            self.assertIsNone(self.turn(w, ('read_file', {'path': f'm{i}.js'}, 'text', False))); self.assertEqual(w.idle, 0)
        w.checked(False)   # a prior signal was resolved; the read budget is unchanged
        for i in range(NO_PROGRESS_TURNS - 1): self.assertIsNone(self.turn(w, ('search_files', {'pattern': f'p{i}'}, 'hits', False)))
        signal = self.turn(w, ('read_file', {'path': 'late.js'}, 'text', False))
        self.assertEqual(signal['signal'], 'no_progress'); self.assertIn('a new read within the read budget', signal['text'])

    def test_what_counts_as_a_look_up(self):
        w = RunWatch('task'); self.turn(w, ('read_file', {'path': 'a.js'}, 'text', False))
        self.turn(w, ('read_file', {'path': 'a.js'}, 'text', False)); self.assertEqual(w.idle, 1)          # the same call again is not new
        self.turn(w, ('read_file', {'path': 'b.js'}, 'ERROR: File not found.', True)); self.assertEqual(w.idle, 2)   # a rejected call is not
        w = RunWatch('task')   # a fresh budget for each kind of look-up
        for name, args in (('consult_specialist', {'recipient': 'Mara', 'question': 'Which module?'}), ('send_dm', {'recipient': 'Ada', 'message': 'Palette?', 'task_id': 1}),
                           ('project_info', {'task_id': 1}), ('list_files', {}), ('render_file', {'path': 'hero.svg'})):
            self.turn(w, (name, args, 'ok', False)); self.assertEqual(w.idle, 0, name)

    def test_a_change_renews_the_budget_and_documents_and_designs_read_longer(self):
        w = RunWatch('task')
        for i in range(READ_BUDGET_TURNS): self.turn(w, ('read_file', {'path': f'm{i}.js'}, 'text', False))
        self.turn(w, ('read_file', {'path': 'x.js'}, 'text', False)); self.assertEqual(w.idle, 1)
        self.turn(w, ('edit_file', {'path': 'x.js'}, 'ok', False)); self.assertEqual(w.idle, 0)
        self.turn(w, ('read_file', {'path': 'y.js'}, 'text', False)); self.assertEqual(w.idle, 0)
        self.assertEqual((read_budget('document'), read_budget('design'), read_budget('application')), (READ_BUDGET_ARTIFACT_TURNS, READ_BUDGET_ARTIFACT_TURNS, READ_BUDGET_TURNS))
        doc = RunWatch('task', 'document')
        for i in range(READ_BUDGET_ARTIFACT_TURNS): self.turn(doc, ('read_file', {'path': f'n{i}.md'}, 'text', False)); doc.checked(False)
        self.assertEqual(doc.idle, 0)
        self.turn(doc, ('read_file', {'path': 'late.md'}, 'text', False)); self.assertEqual(doc.idle, 1)

    def test_an_unasserted_browser_check_is_a_look_and_not_a_passing_test(self):
        look = json.dumps(dict(passed=True, steps=[dict(action='evaluate', asserted=False, actual=1, passed=True)]))
        checked = json.dumps(dict(passed=True, steps=[dict(action='click', passed=True), dict(action='assert', expected=1, actual=1, passed=True)]))
        self.assertEqual((check_outcome(look), check_outcome(checked), check_outcome(json.dumps(dict(passed=False)))), ('look', 'pass', 'fail'))
        w = RunWatch('task')
        for i in range(READ_BUDGET_TURNS): self.turn(w, ('browser_test', {'actions': [i]}, look, False)); self.assertEqual(w.idle, 0)
        self.turn(w, ('browser_test', {'actions': ['late']}, look, False)); self.assertEqual(w.idle, 1)    # a look past the budget is not progress
        self.turn(w, ('browser_test', {'actions': ['real']}, checked, False)); self.assertEqual(w.idle, 0)  # a passing check is

    def test_the_call_log_says_when_a_later_success_resolved_an_error(self):
        w = RunWatch('task')
        self.turn(w, ('edit_file', {'path': 'game.js', 'pattern': 'nope'}, 'ERROR: No changes: pattern not found.', True),
                  ('read_file', {'path': 'other.js'}, 'ERROR: File not found.', True))
        self.turn(w, ('edit_file', {'path': 'game.js', 'pattern': 'step'}, 'ok', False))
        text = w.calls_text()
        self.assertIn('edit_file(path=game.js, pattern=nope) → failed, then succeeded on a later call', text)
        self.assertIn('read_file(path=other.js) → ERROR: File not found.', text)
        self.assertEqual(w.open_errors(), {'ERROR: File not found.': 1})


class CheckIns(Room):
    def setUp(self):
        self.model = Model(); super().setUp()

    def task(self, model, deliverable_type='application', owner='Linus', turn_limit=None):
        self.o.injected_llm = model
        if turn_limit: self.o.configure({'turn_limit': turn_limit})
        self.write('game.js', 'export function step() {}\n'); self.write('index.html', '<script type="module" src="game.js"></script>')
        self.t = self.o.create_task('Build the game', owner=owner, state='backlog', deliverable_type=deliverable_type)
        if deliverable_type == 'application': self.t['preview'] = 'index.html'
        return self.t

    def run_owner(self):
        self.t['state'] = 'ongoing'
        run = self.o._start(self.o.agents[self.t['owner']], 'TASK: build it', 'task', self.t['id'])
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if run['status'] not in ('queued', 'running') and not self.o.agents[self.t['owner']]['busy']: return run
            time.sleep(.005)
        self.fail('Run did not settle')

    def checkins(self, run):
        return [e for e in run['trace'] if e['kind'] == 'checkin']

    def test_progressing_work_does_not_request_manager_direction(self):
        model = Model(owner=[response(calls=[write(i)]) for i in range(1, CHECKIN_EVERY + 2)] + [ready()])
        self.task(model); run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        self.assertEqual(self.checkins(run), [])
        self.assertFalse(any(e['kind'] == 'checkin' for e in self.o.events))

    def test_repeated_reads_after_one_grace_stop_at_direction_limit(self):
        # One write earns one grace; repeated identical reads cannot earn another.
        def turn(n):
            if n == 8: return response(calls=[write(n)])
            return ready() if n > 14 else response(calls=[read(n)])
        model = Model(checkins=['Edit physics.js now.', 'Publish what works now.'], default=turn)
        self.task(model); run = self.run_owner()
        self.assertEqual(run['status'], 'failed')
        self.assertEqual([c['decision'] for c in self.checkins(run)], ['direction', 'direction', 'bound', 'stop'])

    def test_short_wrap_up_after_progress_can_submit_at_direction_limit(self):
        def turn(n):
            if n == 8: return response(calls=[write(n)])
            return ready() if n > 11 else response(calls=[read(n)])
        model = Model(checkins=['Edit physics.js now.', 'Publish what works now.'], default=turn)
        self.task(model); run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        self.assertEqual([c['decision'] for c in self.checkins(run)], ['direction', 'direction', 'bound'])

    def test_a_routine_check_in_never_stops_a_run_at_the_direction_limit(self):
        self.task(Model()); self.t['state'] = 'ongoing'
        run = dict(id='r', agent='Linus', kind='task', task_id=self.t['id'], task_version=self.t['version'], cancel=False, trace=[])
        watch = RunWatch('task'); watch.directions = MAX_DIRECTIONS; watch.progress_since_direction = False
        self.o._checkin(self.o.agents['Linus'], run, [], watch, dict(signal='periodic', kind='periodic', text='Routine check-in after 6 turns.', turn=12), 50)
        self.assertEqual([c['decision'] for c in self.checkins(run)], ['bound'])
        with self.assertRaisesRegex(RuntimeError, CHECKIN_STOP):
            self.o._checkin(self.o.agents['Linus'], run, [], watch, dict(signal='no_progress', kind='loop', text='3 turns in a row …', turn=15), 50)

    def test_a_document_owner_reads_longer_than_an_engineer(self):
        model = Model(owner=[response(calls=[read(i, f'ref{i}.md')]) for i in range(READ_BUDGET_ARTIFACT_TURNS)] + [ready()], checkins=['continue', 'continue'])
        self.task(model, deliverable_type='document', owner='Mara')
        for i in range(READ_BUDGET_ARTIFACT_TURNS): self.write(f'ref{i}.md', f'# Source {i}\n')
        run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        self.assertEqual([c['signal'] for c in self.checkins(run)], [])   # ten new reads are research, not a stall

    def test_the_stop_says_what_counted(self):
        model = Model(checkins=['Edit physics.js now.', 'Publish what works now.'])
        self.task(model, deliverable_type='application'); self.t['preview'] = ''; run = self.run_owner()
        self.assertTrue(run['error'].startswith(CHECKIN_STOP))
        self.assertIn('no progress since the last one', run['error'])
        self.assertIn('(no file change, publication, passing test or new read within the read budget', run['error'])

    def test_the_check_in_shows_the_latest_calls_the_delivery_rule_and_only_unresolved_errors(self):
        bad = dict(name='edit_file', arguments={'path': 'notes.md', 'pattern': 'nothing here', 'replacement': 'x'}, call_id='bad')
        good = dict(name='edit_file', arguments={'path': 'notes.md', 'pattern': 'Notes', 'replacement': 'Research notes'}, call_id='good')
        model = Model(owner=[response(calls=[bad]), response(calls=[good])] + [response(calls=[read(i, 'notes.md')]) for i in range(4)] + [ready()], checkins=['continue'])
        self.task(model, deliverable_type='document', owner='Mara'); self.write('notes.md', '# Notes\n')
        run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        [check] = self.checkins(run); prompt = model.checkin_calls[0]['prompt']
        self.assertEqual(check['signal'], 'no_progress')
        self.assertIn('Latest tool calls (oldest first):', prompt)
        self.assertIn('edit_file(path=notes.md, pattern=nothing here) → failed, then succeeded on a later call', prompt)
        self.assertIn('read_file(path=notes.md) → ok', prompt)
        self.assertIn('that no later success of the same tool resolved:\nnone', prompt)
        self.assertIn('This is a document task. How it is delivered: ' + delivery_rule('document'), prompt)
        self.assertIn('there is no publish step for a document', prompt)
        self.assertIn('report_progress(status=ready)', prompt)

    def test_a_stalled_document_run_keeps_an_incomplete_checkpoint(self):
        model = Model(owner=[response(calls=[dict(name='write_file', arguments={'path': 'docs/biome.md', 'content': '# Biomes\n'}, call_id='w')])])
        self.task(model, deliverable_type='document', owner='Mara', turn_limit=2); run = self.run_owner()
        self.assertIn('2-turn budget reached', run['error'])
        self.assertEqual((self.t['state'], self.t['review']), ('backlog', None))
        self.assertTrue(self.t['resume_required'] and self.t['submission_hold'])
        self.assertIn('before ready submission', self.t['error'])
        self.assertTrue(self.o.path('docs/biome.md').is_file())
        self.assertTrue(self.events('task', 'checkpoint saved for Theo to schedule'))


class Delivery(Room):
    def test_the_task_request_ends_with_how_its_deliverable_type_is_delivered(self):
        self.capture()
        for owner, kind in (('Mara', 'document'), ('Ada', 'design'), ('Linus', 'application')): self.o.create_task(f'{kind} work', owner=owner, state='todo', deliverable_type=kind)
        self.o.tick(.1)
        asked = {r['agent']: r['prompt'] for r in self.started if r['kind'] == 'task'}
        self.assertIn('there is no publish step for a document', asked['Mara']); self.assertNotIn('publish_preview', asked['Mara'])
        self.assertIn('reusable CSS need not have a separate specimen site', asked['Ada'])
        self.assertIn('publish_program for a program', asked['Linus']); self.assertIn('publish_preview for a web page', asked['Linus'])

    def test_a_parked_document_with_its_file_on_disk_goes_to_qa_instead_of_a_diagnosis(self):
        # Blue #6: the finished research note sat on disk while two diagnoses were stopped by teammates' writes.
        t = self.o.create_task('Biome research', owner='Mara', state='backlog', deliverable_type='document')
        self.write('docs/biome-research.md', '# Biomes'); t['evidence'] = [dict(kind='file', path='docs/biome-research.md')]
        stop = f'{CHECKIN_STOP}: 2 check-in directions were given and the run made no progress since the last one. Work is saved.'
        self.o.runs['owner'] = dict(id='owner', agent='Mara', kind='task', task_id=t['id'], task_version=t['version'], status='failed', error=stop, cancel=False)
        t['orchestration_recovery'] = dict(status='failed', reason='owner', task_version=t['version'], attempts=2, error='Project files changed during manager diagnosis.', retryable=True)
        self.capture(); self.o.recover_orchestration()
        self.assertEqual(self.started, [])
        self.assertEqual((t['state'], t['review'], t['orchestration_recovery']['status']), ('review', {'status': 'pending'}, 'delivered'))

    def test_what_counts_as_a_delivered_document_or_design(self):
        doc = self.o.create_task('Notes', owner='Mara', state='backlog', deliverable_type='document')
        self.assertIsNone(self.o.published_result(doc))
        doc['evidence'] = [dict(kind='file', path='docs/notes.md')]; self.assertIsNone(self.o.published_result(doc))   # written, then removed
        self.write('docs/notes.md', '# Notes'); self.assertEqual(self.o.published_result(doc), 'document')
        design = self.o.create_task('Hero', owner='Ada', state='backlog', deliverable_type='design')
        self.write('design/hero.svg', '<svg/>'); design['evidence'] = [dict(kind='file', path='design/hero.svg')]
        self.assertEqual(self.o.published_result(design), 'design')
        doc['architecture_document'] = True; self.assertIsNone(self.o.published_result(doc))   # the architecture has its own round
        code = self.o.create_task('Loader', owner='Linus', state='backlog'); self.write('loader.js', '1'); code['evidence'] = [dict(kind='file', path='loader.js')]
        self.assertIsNone(self.o.published_result(code))   # an application is delivered by publishing it


class AssertTrap(Room):
    def test_an_assert_without_expected_is_evaluated_and_never_fails_the_call(self):
        expression = 'matchMedia("(prefers-reduced-motion: reduce)").matches'
        actions, healed = normalize_actions([dict(action='assert', expression=expression, reducedMotion='reduce')])
        self.assertEqual(to_runner(actions), [dict(action='evaluate', expression=expression)])
        report = judge(dict(steps=[dict(action='evaluate', expression=expression, actual=False, passed=True)], errors=[], passed=True, coverage=dict(assertion=False)), actions)
        step = report['steps'][0]
        self.assertEqual((step['action'], step['asserted'], step['actual'], step['note']), ('evaluate', False, False, UNASSERTED))
        self.assertTrue(report['passed']); self.assertFalse(report['coverage']['assertion']); self.assertIn(UNASSERTED, report['warnings'][0])
        with self.assertRaisesRegex(ValueError, 'assert needs expression'): normalize_actions([dict(action='assert', reducedMotion='reduce')])

    def test_an_unasserted_step_never_passes_the_application_gate(self):
        self.write('index.html', '<button>Start</button>')
        t = self.o.create_task('Game', owner='Linus', state='backlog'); t.update(state='review', preview='index.html')
        actions, _ = normalize_actions([dict(action='click', selector='button'), dict(action='assert', expression='window.started')])
        report = judge(dict(steps=[dict(action='click', selector='button', passed=True), dict(action='evaluate', expression='window.started', actual=True, passed=True)],
                            errors=[], passed=True), actions)
        run = dict(id='qa', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='running', cancel=False, trace=[],
                   source_files=self.o.review_sources(t), browser_checks=[dict(report, target='implementation')])
        with self.assertRaisesRegex(ValueError, 'Exercise the app'): self.o.tools_for(self.o.agents['Riley'], run)['finish_review']('pass', 'Verified.')


if __name__ == '__main__':
    unittest.main()
