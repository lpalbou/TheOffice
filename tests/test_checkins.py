"""Deliver, never pause when work exists; manager check-ins notice a run that stops converging (0070)."""
import copy
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import (RunWatch, similarity, parse_checkin, customer_issue, has_issue, failure_kind,
                                  CHECKIN_EVERY, NO_PROGRESS_TURNS, REPEATED_ERROR, MAX_DIRECTIONS, CHECKIN_STOP)

ANALYSIS = ('The collision check runs before the movement update, so the player can pass through the wall '
            'when the frame time is long; the fix belongs in the physics module, not in the renderer.')
BUDGET = '50-turn budget reached. Work is saved; inspect and resume explicitly.'


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


class Model:
    """Owner turns come from `owner` (then a read-only turn forever); check-in answers from `checkins`."""
    def __init__(self, owner=(), checkins=(), default=None):
        self.owner, self.checkins, self.default = list(owner), list(checkins), default
        self.owner_messages, self.checkin_calls, self.n = [], [], 0

    def generate(self, *args, **kwargs):
        if 'checking in on' in kwargs.get('system_prompt', ''):
            self.checkin_calls.append(dict(system=kwargs['system_prompt'], prompt=kwargs['messages'][0]['content']))
            answer = self.checkins.pop(0)
            if isinstance(answer, Exception): raise answer
            return response(answer)
        self.owner_messages.append(copy.deepcopy(kwargs['messages'])); self.n += 1
        if self.owner: return self.owner.pop(0)
        return self.default(self.n) if self.default else response(calls=[read(self.n)])


def ready():
    return response(calls=[dict(name='report_progress', arguments={'status': 'ready', 'summary': 'Reviewed game.js and completed the requested work.', 'next_step': 'Review the task.'}, call_id='ready')])


def read(i):
    return dict(name='read_file', arguments={'path': 'game.js'}, call_id=f'read{i}')


def write(i):
    return dict(name='write_file', arguments={'path': f'mod{i}.js', 'content': f'export const part = {i};'}, call_id=f'write{i}')


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def office(self, model, preview=True, turn_limit=None):
        self.o = Office(self.tmp.name, llm=model); self.o.new_project('Game')
        if turn_limit: self.o.configure({'turn_limit': turn_limit})
        self.o.path('game.js').write_text('export function step() {}\n')
        self.t = self.o.create_task('Build the game', owner='Linus', state='backlog')
        if preview:
            self.o.path('index.html').write_text('<script type="module" src="game.js"></script>'); self.t['preview'] = 'index.html'
        return self.o

    def run_owner(self):
        self.t['state'] = 'ongoing'
        run = self.o._start(self.o.agents['Linus'], 'TASK: build it', 'task', self.t['id'])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if run['status'] not in ('queued', 'running') and not self.o.agents['Linus']['busy']: return run
            time.sleep(.005)
        self.fail('Run did not settle')

    def checkins(self, run):
        return [e for e in run['trace'] if e['kind'] == 'checkin']

    def no_customer_asks(self, issue):
        for leak in ('Connections', 'token', 'budget', 'you need', 'please', 'Please', '?'):
            self.assertNotIn(leak, issue['what'] + ' ' + issue['doing'])


class LoopDetection(Room):
    def test_a_reviewer_looping_on_one_tool_error_gets_the_same_check_in(self):
        # QA runs are watched like owner work: a reviewer repeating a bad tool call is as stuck as an engineer.
        bad = lambda i: dict(name='browser_test', arguments={'actions': ['assert document.title']}, call_id=f'bt{i}')
        # The review ends in prose twice: once before and once after the office's single reminder to call finish_review.
        model = Model(owner=[response(calls=[bad(i)]) for i in range(REPEATED_ERROR)] + [response('Fixed the assertion.'), response('That is all I observed.')],
                      checkins=['Send the assert as an object with expected: the exact value the expression must equal.'])
        self.office(model); self.t['state'] = 'review'
        run = self.o._start(self.o.agents['Riley'], 'QA: test it', 'review', self.t['id'])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (run['status'] in ('queued', 'running') or self.o.agents['Riley']['busy']): time.sleep(.005)
        [check] = self.checkins(run)
        self.assertEqual((check['signal'], check['signal_kind'], check['agent'], check['turn']), ('repeated_error', 'technical', 'Mara', REPEATED_ERROR))
        errors = [e for e in run['trace'] if e.get('kind') == 'tool_result' and 'must be an object, not the string' in e['text']]
        self.assertEqual(len(errors), REPEATED_ERROR)
        self.assertIn('"expected":"My game"', errors[0]['text'])
        self.assertTrue(run.get('verdict_reminder'))   # asked once for the verdict it did not give

    def test_similar_responses_call_a_check_in_and_continue_stays_silent(self):
        model = Model(owner=[response(ANALYSIS, [read(1)]), response(ANALYSIS + ' Checking again.', [read(2)]), ready()], checkins=['continue'])
        self.office(model); run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        [check] = self.checkins(run)
        self.assertEqual((check['signal'], check['agent'], check['decision'], check['turn']), ('similar_response', 'Theo', 'continue', 2))
        self.assertFalse([e for e in self.o.events if e['kind'] == 'checkin'])
        self.assertFalse(any('(check-in)' in str(m.get('content')) for m in model.owner_messages[-1]))
        self.assertIn(ANALYSIS, model.checkin_calls[0]['prompt']); self.assertIn('task #%d' % self.t['id'], model.checkin_calls[0]['prompt'])

    def test_the_same_tool_error_three_times_is_technical_and_mara_answers(self):
        bad = lambda i: dict(name='browser_test', arguments={'actions': 'frobnicate the page'}, call_id=f'bt{i}')
        model = Model(owner=[response(calls=[bad(i)]) for i in range(REPEATED_ERROR)] + [ready()],
                      checkins=['Send browser_test actions as objects, e.g. [{"action":"click","selector":"#start"}].'])
        self.office(model); run = self.run_owner()
        [check] = self.checkins(run)
        self.assertEqual((check['signal'], check['signal_kind'], check['agent'], check['decision'], check['turn']), ('repeated_error', 'technical', 'Mara', 'direction', REPEATED_ERROR))
        self.assertIn('must be an object', model.checkin_calls[0]['prompt'])
        self.assertIn('technical signal', model.checkin_calls[0]['prompt'])
        [event] = [e for e in self.o.events if e['kind'] == 'checkin']
        self.assertEqual((event['agent'], event['task_id'], event['run_id']), ('Mara', self.t['id'], run['id']))
        self.assertEqual(model.owner_messages[-1][-1], {'role': 'user', 'content': 'Mara (check-in): ' + event['text']})

    def test_progressing_run_has_no_routine_check_in(self):
        model = Model(owner=[response(calls=[write(i)]) for i in range(1, CHECKIN_EVERY + 2)] + [ready()])
        self.office(model); run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        self.assertEqual(self.checkins(run), [])
        self.assertEqual(model.checkin_calls, [])

    def test_direction_reaches_the_room_and_the_owners_next_turn(self):
        direction = 'Stop re-reading game.js: make the movement edit in physics.js now, then publish the preview.'
        # The first read of game.js is a new look-up (progress, 0320); the next NO_PROGRESS_TURNS repeat it.
        model = Model(owner=[response(calls=[read(i)]) for i in range(NO_PROGRESS_TURNS + 1)] + [ready()], checkins=[direction])
        self.office(model); run = self.run_owner()
        [check] = self.checkins(run)
        self.assertEqual((check['signal'], check['agent'], check['decision'], check['over_limit']), ('no_progress', 'Theo', 'direction', False))
        [event] = [e for e in self.o.events if e['kind'] == 'checkin']
        self.assertEqual((event['agent'], event['text'], event['task_id'], event['run_id']), ('Theo', direction, self.t['id'], run['id']))
        self.assertEqual(model.owner_messages[NO_PROGRESS_TURNS + 1][-1], {'role': 'user', 'content': 'Theo (check-in): ' + direction})
        self.assertTrue(any(h['kind'] == 'checkin' and h['text'] == 'Theo (check-in): ' + direction for h in self.o.agents['Linus']['history']))
        self.assertTrue(any(h['kind'] == 'checkin' and h['text'] == direction for h in self.o.agents['Theo']['history']))
        self.assertEqual(run['directions'], 1)

    def test_a_long_direction_is_delivered_whole_and_flagged(self):
        direction = ' '.join(['step'] * 100)
        model = Model(owner=[response(calls=[read(i)]) for i in range(NO_PROGRESS_TURNS + 1)] + [ready()], checkins=[direction])
        self.office(model); run = self.run_owner()
        [check] = self.checkins(run)
        self.assertEqual((check['words'], check['over_limit'], check['text']), (100, True, direction))

    def test_a_check_in_that_cannot_run_is_reported_and_the_owner_continues(self):
        model = Model(owner=[response(calls=[read(i)]) for i in range(NO_PROGRESS_TURNS + 1)] + [ready()], checkins=[TimeoutError('provider timed out')])
        self.office(model); run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        self.assertEqual(self.checkins(run)[0]['decision'], 'unavailable')
        self.assertTrue(any(e['kind'] == 'info' and 'could not run' in e['text'] for e in self.o.events))


class CheckinBound(Room):
    def test_bound_saves_an_incomplete_published_checkpoint(self):
        model = Model(checkins=['Edit physics.js now.', 'Publish what works now.'])
        self.office(model); run = self.run_owner()
        self.assertEqual(run['status'], 'failed'); self.assertTrue(run['error'].startswith(CHECKIN_STOP))
        self.assertEqual(len(model.checkin_calls), MAX_DIRECTIONS)
        self.assertEqual([c['decision'] for c in self.checkins(run)], ['direction', 'direction', 'stop'])
        self.assertEqual(model.n, 3 * NO_PROGRESS_TURNS + 1)   # the run ended at the boundary of the third stall (its first read was a new look-up, 0320)
        t = self.t
        self.assertEqual((t['state'], t['review']), ('backlog', None))
        self.assertTrue(t['resume_required'] and t['submission_hold'])
        self.assertIn('before ready submission', t['error'])
        self.assertTrue(any('checkpoint saved for Theo to schedule' in e['text'] for e in self.o.events))
        self.assertTrue(self.o.path('index.html').is_file())
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append((a['name'], kind, prompt))
        self.o.recover_orchestration()
        self.o.tick()
        self.assertFalse(any(kind == 'review' for _, kind, _ in started))

    def test_bound_without_a_published_result_takes_the_technical_recovery_path(self):
        model = Model(checkins=['Edit physics.js now.', 'Publish what works now.'])
        self.office(model, preview=False); run = self.run_owner()
        self.assertTrue(run['error'].startswith(CHECKIN_STOP)); self.assertEqual(failure_kind(run['error']), 'stalled')
        self.assertEqual(self.t['state'], 'backlog'); self.assertNotIn('orchestration_recovery', self.t)
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append((a['name'], kind, prompt))
        self.o.recover_orchestration()
        [(agent, kind, prompt)] = started
        self.assertEqual((agent, kind), ('Theo', 'orchestration')); self.assertIn('TECHNICAL FAILURE', prompt)
        self.assertIn('kept going without finishing', customer_issue(self.t)['what'])

    def test_progress_after_the_last_direction_keeps_the_run_going(self):
        def turn(n):   # stall, stall, then progress after each direction, then finish (the first read is a new look-up, 0320)
            return ready() if n > 13 else response(calls=[write(n) if n in (5, 10) else read(n)])
        model = Model(checkins=['Edit physics.js now.', 'Publish what works now.'], default=turn)
        self.office(model); run = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        decisions = [c['decision'] for c in self.checkins(run)]
        self.assertEqual(decisions[:2], ['direction', 'direction']); self.assertIn('bound', decisions)
        self.assertEqual(len(model.checkin_calls), MAX_DIRECTIONS)


class EchoSuppression(Room):
    def test_near_identical_room_message_in_the_same_run_is_kept_in_history_only(self):
        model = Model(owner=[response(ANALYSIS, [read(1)]), response(ANALYSIS, [read(2)]), ready()], checkins=['continue'])
        self.office(model); run = self.run_owner()
        said = [e for e in self.o.events if e['agent'] == 'Linus' and e['kind'] == 'agent' and e['text'] == ANALYSIS]
        self.assertEqual(len(said), 1); self.assertEqual(run['suppressed_echoes'], 1)
        self.assertEqual(sum(h['kind'] == 'agent' and h['text'] == ANALYSIS for h in self.o.agents['Linus']['history']), 2)
        self.assertEqual(sum(e['kind'] == 'response' and e['text'] == ANALYSIS for e in run['trace']), 2)

    def test_echoes_are_per_run(self):
        self.office(Model()); linus = self.o.agents['Linus']
        first, second = dict(id='r1'), dict(id='r2')
        self.o.say(linus, ANALYSIS, run=first); self.o.say(linus, ANALYSIS, run=first); self.o.say(linus, ANALYSIS, run=second)
        self.assertEqual(sum(e['text'] == ANALYSIS for e in self.o.events), 2)
        self.assertEqual((first.get('suppressed_echoes'), second.get('suppressed_echoes')), (1, None))


class DeliverNeverPause(Room):
    def test_turn_budget_with_a_published_preview_keeps_an_incomplete_checkpoint(self):
        model = Model()
        self.office(model, turn_limit=2); v = self.t['version']
        self.t['orchestration_recovery'] = dict(status='dispatched', reason='owner', decision='retry', task_version=v, attempts=3)
        self.o.runs['manager'] = dict(id='manager', agent='Theo', kind='orchestration', task_id=self.t['id'], task_version=v, status='completed', cancel=False)
        run = self.run_owner()
        self.assertIn('2-turn budget reached', run['error'])
        rec = self.t['orchestration_recovery']
        self.assertEqual((self.t['state'], rec['status'], rec['attempts'], rec['run_id']), ('backlog', 'failed', 3, run['id']))
        self.assertIsNone(self.t['review'])
        self.assertTrue(self.t['resume_required'] and self.t['submission_hold'])
        self.assertIn('before ready submission', self.t['error'])
        self.assertTrue(self.o.path('index.html').is_file())

    def test_a_task_parked_with_attempts_exhausted_goes_to_qa_when_work_exists(self):
        self.office(Model()); v = self.t['version']   # tonight's task #3, as saved on disk
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=self.t['id'], task_version=v, status='failed', error=BUDGET)
        self.o.runs['manager'] = dict(id='manager', agent='Theo', kind='orchestration', task_id=self.t['id'], task_version=v, status='completed', cancel=False)
        self.t.update(error=BUDGET, orchestration_recovery=dict(status='failed', reason='owner', decision='retry', task_version=v, attempts=3, error=BUDGET, failure_kind='stalled', run_id='owner'))
        self.assertIn('paused', customer_issue(self.t)['doing'])
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append(kind)
        self.o.recover_orchestration()
        self.assertEqual(started, [])
        self.assertEqual((self.t['state'], self.t['orchestration_recovery']['status'], self.t['review']), ('review', 'delivered', {'status': 'pending'}))
        issue = customer_issue(self.t); self.no_customer_asks(issue)
        self.assertEqual(issue['doing'], 'The team is testing the work done so far.')

    def test_without_a_published_result_the_bounded_recovery_is_unchanged(self):
        self.office(Model(), preview=False); v = self.t['version']
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=self.t['id'], task_version=v, status='failed', error=BUDGET)
        self.o.runs['manager'] = dict(id='manager', agent='Theo', kind='orchestration', task_id=self.t['id'], task_version=v, status='completed', cancel=False)
        self.t.update(state='backlog', orchestration_recovery=dict(status='failed', reason='owner', decision='retry', task_version=v, attempts=3, error=BUDGET))
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append(kind)
        self.o.recover_orchestration()
        self.assertEqual((started, self.t['state']), ([], 'backlog'))
        self.assertIn('paused', customer_issue(self.t)['doing'])

    def test_a_stopped_qa_of_delivered_work_gets_a_fresh_recovery(self):
        self.office(Model()); v = self.t['version']
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=self.t['id'], task_version=v, status='failed', error=BUDGET)
        self.o.deliver_for_testing(self.t, self.o.runs['owner'], BUDGET, 'stalled')
        self.o.runs['qa'] = dict(id='qa', agent='Riley', kind='review', task_id=self.t['id'], task_version=v, status='failed', error='Provider timed out')
        self.t['review'] = {'status': 'failed', 'text': 'Provider timed out'}
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append(kind)
        self.o.recover_orchestration()
        self.assertEqual(started, ['orchestration'])
        rec = self.t['orchestration_recovery']
        self.assertEqual((rec['reason'], rec['attempts'], self.t['orchestration_recovery_history'][-1]['status']), ('qa', 1, 'delivered'))

    def test_a_stop_by_the_customer_is_not_delivered(self):
        self.office(Model())
        self.t['state'] = 'ongoing'
        run = dict(id='x', agent='Linus', kind='task', task_id=self.t['id'], task_version=self.t['version'], status='running', cancel=True, trace=[], configuration={})
        self.o.runs['x'] = run; self.o.agents['Linus']['busy'] = True
        self.o._run(self.o.agents['Linus'], run, 'TASK')
        self.assertEqual((run['status'], self.t['state']), ('stopped', 'backlog'))
        self.assertNotIn('orchestration_recovery', self.t)


class Policy(unittest.TestCase):
    def test_signals(self):
        self.assertGreater(similarity(ANALYSIS, ANALYSIS + ' again'), .8); self.assertEqual(similarity('', ANALYSIS), 0)
        w = RunWatch(); w.end_turn('Now I will edit it.'); self.assertIsNone(w.end_turn('Now I will edit it.'))   # short narration is not a loop
        w = RunWatch(); w.tool('browser_test', {}, json.dumps({'passed': False}), False); w.end_turn(''); w.end_turn('')
        self.assertEqual(w.end_turn('')['signal'], 'no_progress')                                                     # a failing test is not progress
        w = RunWatch(); w.tool('browser_test', {}, json.dumps({'passed': True}), False); w.end_turn(''); self.assertEqual(w.idle, 0)
        w = RunWatch(); [w.end_turn('') for _ in range(2)]
        self.assertEqual(w.end_turn('', context_share=.9)['kind'], 'technical')                                       # near the context budget, Mara answers
        self.assertEqual(parse_checkin(' Continue. '), ('continue', ''))
        self.assertEqual(parse_checkin('Continue with the edit, then publish.')[0], 'direction')
        self.assertEqual(failure_kind(BUDGET), 'stalled'); self.assertEqual(failure_kind(CHECKIN_STOP + ': 2 directions'), 'stalled')


if __name__ == '__main__':
    unittest.main()


def test_distinct_failed_executed_checks_are_observations_not_work():
    import json
    from theoffice.collaboration_policy import RunWatch, NO_PROGRESS_TURNS
    watch=RunWatch('task')
    failed=json.dumps(dict(passed=False,exit_code=-9,failure_class='product',terminal=dict(steps=[dict(action='assert_screen',passed=False)])))
    for i in range(8):
        watch.tool('run_program',{'terminal_actions':[{'action':'assert_screen','text':str(i)}]},failed,False)
        assert watch.end_turn('') is None
    assert watch.reading==8 and not watch.turn_work
    args={'terminal_actions':[{'action':'assert_screen','text':'7'}]}
    for _ in range(NO_PROGRESS_TURNS-1):
        watch.tool('run_program',args,failed,False);assert watch.end_turn('') is None
    watch.tool('run_program',args,failed,False)
    assert watch.end_turn('')['signal']=='no_progress'


def test_only_executed_checks_are_observations():
    import json
    from theoffice.collaboration_policy import RunWatch
    for name,report in [
        ('run_program',dict(passed=False,exit_code=None,failure_class='infrastructure')),
        ('run_check',dict(passed=False,exit_code=1,infrastructure_cached=True)),
        ('browser_test',dict(passed=False,steps=[],error_kind='invalid_arguments')),
        ('browser_test',dict(passed=False,steps=[dict(action='viewport',passed=True,preparation=True)])),
    ]:
        watch=RunWatch('task');watch.tool(name,{'case':name},json.dumps(report),False);watch.end_turn('')
        assert watch.idle==1, (name,report)
    for name,report in [
        ('run_check',dict(passed=False,exit_code=1,failure_class='product')),
        ('browser_test',dict(passed=False,steps=[dict(action='assert',passed=False)])),
    ]:
        watch=RunWatch('task');watch.tool(name,{'case':name},json.dumps(report),False);watch.end_turn('')
        assert watch.idle==0 and watch.reading==1 and not watch.turn_work
