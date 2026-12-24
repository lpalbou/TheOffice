"""Initialization: how a project starts.

The customer's request reaches Theo, who records the spec. Mara's architecture and Ada's first design are both
mandatory and written at the same time. The team reads both in one review: each teammate says what blocks their work,
each author revises once, and Theo signs off by creating the first tasks. Until that review is over the office refuses
application tasks. Every stage ends by itself: a first plan that stops is resumed once and the phase then goes on
without it. In 16 saved rooms that had an architecture task, none finished its board; two local kickoff runs spent
48-50 model calls polling the board after both plans existed, 2 of 9 revisions changed nothing and were recorded as
agreed, and Ada's first design arrived a median 3.3 hours after the architecture. Each rule below answers one of these.
"""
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
from theoffice.engine import Office
import theoffice.content_plan as content_plan
from theoffice.collaboration_policy import INITIALIZATION_GATE, KICKOFF_WRAP_UP, SIGNOFF_REMINDER, initialization_stage, review_points

ARCHITECTURE = '''# Architecture: Notes

## Context
```mermaid
flowchart LR
  Writer --> Notes
```

| Interface | Inputs | Outputs | Module |
|---|---|---|---|
| save(note) | text | id | Store |

| Module | Owner | Files |
|---|---|---|
| Store | Linus | src/store.py |
'''
PAGE = '<!doctype html><html><body><h1>Notes</h1><p>The list screen and the empty state.</p></body></html>'
NOTHING = 'NO BLOCKING OBJECTION\nRISK: the list may be slow with many notes'


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


def call(name, cid, **arguments):
    return dict(name=name, arguments=arguments, call_id=cid)


class Team:
    """Plays every teammate from the request it receives. `reviews` gives a reviewer's answer in the team review
    (default: nothing blocks); `kickoff` the tool calls of Theo's first run, one per turn; `signoff` those of his
    sign-off; `revise` whether Mara's revision edits the document; `stop` names teammates whose own task run ends
    without reporting ready; `slow` those whose task run waits for `release`."""
    def __init__(self, reviews=None, kickoff=None, signoff=None, revise=True, stop=(), slow=()):
        self.reviews, self.revise, self.stop, self.slow, self.release = reviews or {}, revise, set(stop), set(slow), threading.Event()
        self.kickoff = kickoff if kickoff is not None else [
            call('create_task', 'k1', title='Architecture', owner='Mara', architecture=True, acceptance_criteria=['A note is saved and listed']),
            call('create_task', 'k2', title='Design: Notes', owner='Ada', deliverable_type='design', context='A calm writing tool.')]
        self.signoff = signoff if signoff is not None else [
            call('create_task', 's1', title='Runnable skeleton', owner='Linus', acceptance_criteria=['The program starts and prints the empty list'], input_paths=['docs/architecture.md'])]
        self.calls, self.lock = [], threading.Lock()

    def generate(self, *args, **kwargs):
        system, messages = kwargs.get('system_prompt', ''), kwargs.get('messages', [])
        if 'checking in on' in system: return response('continue')
        agent = system.split(',', 1)[0].replace('You are ', '')
        request = '\n'.join(str(m.get('content')) for m in messages if m.get('role') == 'user')
        turn = sum(1 for m in messages if m.get('role') == 'assistant')
        kind = next((k for k in ('INITIALIZATION SIGN-OFF', 'ARCHITECTURE REVISION', 'TEAM REVIEW', 'DELIVERY DASHBOARD REVIEW', 'REVIEW task', 'Start or resume the product', 'TASK:') if k in request), '?')
        tools = [t._tool_definition.name for t in kwargs.get('tools') or []]
        with self.lock: self.calls.append(dict(agent=agent, kind=kind, turn=turn, request=request, tools=tools))
        if kind == 'Start or resume the product':
            if KICKOFF_WRAP_UP in request or turn >= len(self.kickoff): return response('Mara and Ada are drawing the first plans; I will be back when the team has reviewed them.')
            return response(calls=[self.kickoff[turn]])
        if kind == 'INITIALIZATION SIGN-OFF':
            return response(calls=[self.signoff[turn]]) if turn < len(self.signoff) else response('Signed: the skeleton comes first.')
        if kind == 'TEAM REVIEW': return response(self.reviews.get(agent, NOTHING))
        if kind == 'ARCHITECTURE REVISION':
            if self.revise is None: return response('I will think about it.')        # the revision ends without reporting ready
            if turn == 0 and self.revise: return response(calls=[call('edit_file', 'rev', path='docs/architecture.md', pattern='| save(note) | text | id | Store |', replacement='| save(note) | text | id | Store |\n| list() | none | notes | Store |')])
            if turn <= 1: return response(calls=[call('report_progress', 'rev-ready', status='ready', summary='Added the list interface.' if self.revise else 'No change needed.', next_step='Sign off.')])
            return response('Revised.')
        if kind == 'TASK:' and agent in ('Mara', 'Ada'):
            path, content = ('docs/architecture.md', ARCHITECTURE) if agent == 'Mara' else ('design/presentation.html', PAGE)
            if agent in self.slow and turn == 0: self.release.wait(20)
            if turn == 0: return response(calls=[call('write_file', 'w-' + agent, path=path, content=content if 'Address each line' not in request else content.replace('empty state', 'empty state and the error state'))])
            if agent in self.stop: return response('I will continue later.')
            if turn == 1: return response(calls=[call('report_progress', 'ready-' + agent, status='ready', summary='Delivered ' + path, next_step='Team review.')])
            return response('Delivered.')
        if kind == 'REVIEW task':
            if turn == 0: return response(calls=[call('read_file', 'q', path='design/presentation.html' if '"deliverable_type": "design"' in request else 'docs/architecture.md')])
            return response(calls=[call('finish_review', 'v', verdict='pass', summary='It shows what the criteria ask for.')]) if turn == 1 else response('Passed.')
        return response('Noted.')

    def of(self, agent, kind):
        return [c for c in self.calls if c['agent'] == agent and c['kind'] == kind]


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for name, value in (('INITIALIZATION_QUIET', 0), ('INITIAL_DESIGN_WAIT', 3600)):
            patcher = patch.object(engine, name, value); patcher.start(); self.addCleanup(patcher.stop)

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def office(self, **team):
        self.model = Team(**team)
        self.o = Office(self.tmp.name, llm=self.model); self.o.new_project('Notes', 'A small tool to write and list notes')
        self.o.project['delegate'] = False   # the initialization itself: what the customer's delegate adds to it has its own tests (test_customer_delegate.py)
        return self.o

    def until(self, condition, seconds=30):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition(): return
            self.o.tick(1); time.sleep(.01)
        self.fail('The office did not reach the expected state: ' + json.dumps(dict(stage=self.stage(), tasks=[(t['id'], t['owner'], t['state'], (t.get('review') or {}).get('status'), t.get('error', '')[:80]) for t in self.o.tasks],
                                                                                    events=[e['text'][:140] for e in self.o.events if e['kind'] == 'architecture'][-6:]), indent=1))

    def stage(self):
        return initialization_stage(self.o.project, self.o.tasks)

    def record(self):
        return self.o.project['initialization']

    def plan(self, kind):
        return self.o.first_plan(kind)

    def theo(self, **fields):
        run = dict(id='theo-plan', agent='Theo', kind='chat', cancel=False)
        return self.o.tools_for(self.o.agents['Theo'], run)['create_task'](**fields)


class Kickoff(Room):
    def test_a_new_project_starts_in_its_initialization_and_an_older_room_does_not(self):
        o = self.office()
        self.assertIsNone(self.stage())                                         # a room nobody kicked off: today's behaviour
        self.assertEqual(json.loads(self.theo(title='Build it', owner='Linus'))['owner'], 'Linus')
        o.tasks.clear(); o.kickoff()
        self.assertIn(self.stage(), ('specification', 'planning'))

    def test_theo_assigns_both_first_plans_and_his_run_ends_there(self):
        o = self.office(kickoff=[call('create_task', 'k1', title='Architecture', owner='Mara', architecture=True, acceptance_criteria=['A note is saved']),
                                 call('create_task', 'k2', title='Design: Notes', owner='Ada', deliverable_type='design', dependencies=[1]),
                                 call('project_info', 'k3'), call('project_info', 'k4')])
        o.kickoff(); self.until(lambda: o.runs[o.project['kickoff_run_id']]['status'] == 'completed')
        architecture, design = self.plan('architecture'), self.plan('design')
        self.assertEqual((architecture['owner'], design['owner'], design['audience'], design['dependencies']), ('Mara', 'Ada', 'internal', []))
        self.assertTrue(design['first_design'] and 'first design of this product' in design['context'])
        kickoff = self.model.of('Theo', 'Start or resume the product')
        self.assertEqual(len(kickoff), 3)                                       # two assignments, then the closing note: no polling
        self.assertEqual(kickoff[-1]['tools'], [])
        self.assertIn(KICKOFF_WRAP_UP, kickoff[-1]['request'])

    def test_an_application_task_is_refused_until_the_team_has_reviewed_the_plans(self):
        o = self.office(); o.kickoff(); self.until(lambda: self.stage() == 'planning')
        with self.assertRaisesRegex(ValueError, 'has not signed the architecture and the design'): self.theo(title='Build the store', owner='Linus')
        with self.assertRaisesRegex(ValueError, 'has not signed'): self.theo(title='Spike', owner='Linus', independent_of_architecture=True, independence_reason='one file')
        probe = json.loads(self.theo(title='Probe: sqlite', owner='Linus', deliverable_type='document', review_mode='handoff', audience='internal'))
        self.assertEqual(probe['owner'], 'Linus')                               # a probe is a document: it may start now
        with self.assertRaisesRegex(ValueError, 'neither waits for the other'): o._update_task(self.plan('design')['id'], {'dependencies': [self.plan('architecture')['id']]}, actor='Theo')

    def test_the_office_assigns_a_first_plan_theo_left_out(self):
        o = self.office(kickoff=[call('create_task', 'k1', title='Architecture', owner='Mara', architecture=True)])
        o.kickoff(); self.until(lambda: self.plan('design') is not None)
        self.assertEqual((self.plan('design')['owner'], self.plan('design')['created_by']), ('Ada', 'office'))
        self.assertTrue(any('both first plans are mandatory' in e['text'] for e in o.events))


class TeamReview(Room):
    def test_both_plans_are_read_once_and_theo_signs_off_with_the_first_tasks(self):
        o = self.office(); o.kickoff(); self.until(lambda: self.stage() == 'signed')
        architecture, design = self.plan('architecture'), self.plan('design')
        self.assertEqual((architecture['state'], design['state']), ('done', 'done'))
        self.assertEqual(architecture['architecture_round']['reviewers'], ['Linus', 'Ada', 'Riley', 'Mara'])
        self.assertEqual({a: len(self.model.of(a, 'TEAM REVIEW')) for a in ('Linus', 'Ada', 'Riley', 'Mara')}, dict(Linus=1, Ada=1, Riley=1, Mara=1))
        self.assertIn('design/presentation.html', self.model.of('Mara', 'TEAM REVIEW')[0]['request'])
        self.assertNotIn('docs/architecture.md', self.model.of('Mara', 'TEAM REVIEW')[0]['request'].split('Does the design fit')[0])
        self.assertEqual(self.model.of('Mara', 'ARCHITECTURE REVISION'), [])      # nothing blocked: no revision, no second review
        self.assertEqual(self.model.of('Riley', 'REVIEW task'), [])
        signed = self.record()['signed']
        self.assertEqual((signed['read_by'], signed['open_lines'], signed['risks']), (['Linus', 'Ada', 'Riley'], 0, 4))
        first = [o.task(i) for i in signed['tasks']]
        self.assertEqual([(t['owner'], t['deliverable_type']) for t in first], [('Linus', 'application')])
        self.assertIn('Risks named', self.model.of('Theo', 'INITIALIZATION SIGN-OFF')[0]['request'])

    def test_a_blocking_line_sends_each_plan_back_to_its_author_once(self):
        o = self.office(reviews=dict(Linus='BLOCKING (architecture): name the list interface\nBLOCKING (design): no error state is drawn', Mara='BLOCKING: the settings screen has no module'))
        o.kickoff(); self.until(lambda: self.stage() == 'signed' and self.plan('design')['state'] == 'done')
        self.assertEqual(len([c for c in self.model.of('Mara', 'ARCHITECTURE REVISION') if c['turn'] == 0]), 1)   # one revision
        revision = self.model.of('Mara', 'ARCHITECTURE REVISION')[0]['request']
        self.assertIn('name the list interface', revision); self.assertNotIn('no error state is drawn', revision)
        design = self.plan('design')
        self.assertEqual([r['author'] for r in design['revisions']], ['Office'])
        self.assertIn('no error state is drawn', design['revisions'][0]['feedback']); self.assertIn('settings screen has no module', design['revisions'][0]['feedback'])
        self.assertEqual(len({c['request'][:60] for c in self.model.of('Riley', 'REVIEW task')}), 1)   # Riley reviews Ada's revision, not the architecture again
        self.assertFalse(self.plan('architecture')['architecture_round']['open'])

    def test_a_revision_that_changes_nothing_leaves_its_lines_open_for_the_sign_off(self):
        o = self.office(reviews=dict(Riley='BLOCKING: no acceptance hook for listing notes'), revise=False)
        o.kickoff(); self.until(lambda: self.stage() == 'signed')
        self.assertTrue(self.plan('architecture')['architecture_round']['open'])
        self.assertEqual(self.record()['signed']['open_lines'], 1)
        self.assertIn('these lines are OPEN', self.model.of('Theo', 'INITIALIZATION SIGN-OFF')[0]['request'])

    def test_a_sign_off_without_an_application_task_is_told_once(self):
        o = self.office(signoff=[]); o.kickoff(); self.until(lambda: self.stage() == 'signed')
        runs = self.model.of('Theo', 'INITIALIZATION SIGN-OFF')
        self.assertEqual(len(runs), 2); self.assertIn(content_plan.SIGNOFF_REMINDER, runs[1]['request'])   # the base: a new project is built as a base plus content items
        self.assertEqual(self.record()['signed']['tasks'], [])


class NothingFreezes(Room):
    def test_a_late_design_does_not_hold_the_review(self):
        o = self.office(slow=['Ada'])
        with patch.object(engine, 'INITIAL_DESIGN_WAIT', 0):
            o.kickoff(); self.until(lambda: (self.plan('architecture') or {}).get('state') == 'done')
        self.assertEqual(self.plan('architecture')['architecture_round']['reviewers'], ['Linus', 'Riley'])   # Ada still draws: not asked
        self.assertTrue(self.record()['gate_opened'])
        self.model.release.set(); self.until(lambda: self.plan('design')['state'] == 'done')
        self.assertNotIn('team_reviewed', self.plan('design'))                 # it came after the review: Riley reviewed it as any design
        self.assertEqual(len([c for c in self.model.of('Riley', 'REVIEW task') if c['turn'] == 0]), 1)

    def test_a_first_plan_that_stops_is_resumed_once_and_the_phase_then_goes_on_without_it(self):
        o = self.office(stop=['Mara']); o.kickoff(); self.until(lambda: self.stage() == 'signed')
        architecture = o.task(self.record()['architecture_task_id'])
        self.assertEqual(self.record()['resumed'], [architecture['id']])
        self.assertEqual(len([c for c in self.model.of('Mara', 'TASK:') if c['turn'] == 0]), 2)
        self.assertIn('was not delivered', self.record()['gate_reason'])
        self.assertIn('was not delivered', self.model.of('Theo', 'INITIALIZATION SIGN-OFF')[0]['request'])
        self.until(lambda: self.plan('design')['state'] == 'done')            # never read with the architecture: Riley reviewed it
        self.assertNotIn('team_reviewed', self.plan('design'))

    def test_a_revision_that_stops_twice_closes_the_review_on_what_was_said(self):
        o = self.office(reviews=dict(Linus='BLOCKING: name the list interface'), revise=None)
        o.kickoff(); self.until(lambda: self.stage() == 'signed')
        architecture = self.plan('architecture'); rnd = architecture['architecture_round']
        self.assertEqual((architecture['state'], rnd['status'], rnd['open'], rnd['stopped']), ('done', 'done', True, 'its revision stopped twice'))
        self.assertEqual(len([c for c in self.model.of('Mara', 'ARCHITECTURE REVISION') if c['turn'] == 0]), 2)   # the revision, and its one resume
        self.assertEqual(self.record()['signed']['open_lines'], 1)

    def test_a_restart_during_the_review_keeps_the_answers_and_asks_the_interrupted_reviewer_again(self):
        o = self.office(); o.kickoff(); self.until(lambda: self.stage() == 'review')
        architecture = self.plan('architecture'); rnd = architecture['architecture_round']
        self.until(lambda: len(rnd['answered']) >= 1 or self.stage() != 'review')
        self.o.pool.shutdown(wait=True)
        heard = list(rnd['answered'])
        with o.lock: o._save()
        o.preview_sites.shutdown()
        self.o = o = Office(self.tmp.name, llm=self.model)
        self.assertEqual(self.plan('architecture')['state'] in ('ongoing', 'done'), True)
        self.until(lambda: self.stage() == 'signed')
        for name in heard: self.assertEqual(len(self.model.of(name, 'TEAM REVIEW')), 1)

    def test_theo_s_board_review_stays_out_until_the_sign_off_and_takes_over_when_it_fails_twice(self):
        o = self.office(); o.kickoff(); self.until(lambda: self.stage() == 'planning')
        with o.lock: o.audit_board()
        self.assertEqual(self.model.of('Theo', 'DELIVERY DASHBOARD REVIEW'), [])
        self.until(lambda: self.stage() == 'signed')
        record = self.record(); record.pop('signed'); record['signoff'] = dict(status='pending', attempts=engine.SIGNOFF_ATTEMPTS)
        with o.lock: o._initialization_tick()
        self.assertEqual((record['signoff']['status'], self.stage()), ('abandoned', 'signed'))


class Lines(unittest.TestCase):
    def test_review_lines_are_read_leniently(self):
        self.assertEqual(review_points('BLOCKING (architecture): a\nBLOCKING (design): b\nBLOCKING: third is ignored\nRISK: c'), dict(architecture=['a'], design=['b'], risks=['c'], none=False))
        self.assertEqual(review_points('- **BLOCKING**: the save format is undefined')['design'], ['the save format is undefined'])
        self.assertTrue(review_points('No blocking objection.\nRISK: slow')['none'])
        self.assertEqual(review_points('I need the State interface named.', only='architecture'), dict(architecture=['I need the State interface named.'], design=[], risks=[], none=False))
        self.assertIn('application task', INITIALIZATION_GATE)


if __name__ == '__main__':
    unittest.main()
