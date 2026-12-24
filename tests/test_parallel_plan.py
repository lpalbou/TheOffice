"""Parallel workstreams use real dependencies; spare capacity never forces planning or busywork. Explicit architecture rounds still work."""
import json
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.engine as engine
from theoffice.engine import Office, ROLES
from theoffice.role_history import PREVIOUS_PERSONALITIES
from theoffice.collaboration_policy import BOARD_AUDIT_EVERY, waits_until

CHECK = 'PARALLEL PLAN CHECK'


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


def call(name, cid, **arguments):
    return dict(name=name, arguments=arguments, call_id=cid)


class Planner:
    """Plays Theo from a script: `before` gives his response for each turn of a run until a PARALLEL PLAN CHECK arrives,
    `after` each turn after it (an exception is raised). `others` scripts a teammate the same way; everyone else says
    'Done.'. Every request is kept."""
    def __init__(self, before=(), after=(), others=None):
        self.before, self.after, self.others, self.calls = list(before), list(after), dict(others or {}), []
        self.lock = threading.Lock()

    def generate(self, *args, **kwargs):
        system, messages = kwargs.get('system_prompt', ''), kwargs.get('messages', [])
        agent = system.split(',', 1)[0].replace('You are ', '')
        with self.lock: self.calls.append(dict(agent=agent, messages=messages))
        checks = [i for i, m in enumerate(messages) if m.get('role') == 'user' and str(m.get('content', '')).startswith(CHECK)]
        script = self.after if checks else self.before if agent == 'Theo' else self.others.get(agent, [])
        asked = max(i for i, m in enumerate(messages) if m.get('role') == 'user')   # this run's request, or the check
        turn = sum(1 for m in messages[asked:] if m.get('role') == 'assistant')
        item = script[turn] if turn < len(script) else ('Board in order.' if agent == 'Theo' else 'Done.')
        if isinstance(item, Exception): raise item
        return response(item) if isinstance(item, str) else response(calls=[item])

    def checks(self, agent='Theo'):
        """The PARALLEL PLAN CHECK messages one run of this agent received (the longest conversation shows them all)."""
        return max(([str(m['content']) for m in c['messages'] if m.get('role') == 'user' and str(m.get('content', '')).startswith(CHECK)]
                    for c in self.calls if c['agent'] == agent), key=len, default=[])


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        if hasattr(self,'o'): self.settle(); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
        self.tmp.cleanup()

    def office(self, model=None, brief='Upgrade the snake into a dragon that evolves'):
        self.model = model or Planner()
        self.o = Office(self.tmp.name, llm=self.model); self.o.config['endpoints'][0]['max_concurrent_requests']=4
        self.o.new_project('Dragon', brief)
        return self.o

    def create(self, title, owner, kind='chat', agent='Theo', **fields):
        run = dict(id=f'{agent}-{kind}', agent=agent, kind=kind, cancel=False)
        return json.loads(self.o.tools_for(self.o.agents[agent], run)['create_task'](title, owner, **fields))

    def settle(self, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and any(r['status'] in ('queued', 'running') for r in self.o.runs.values()): time.sleep(.01)
        with self.o.lock: pass   # a run's status and what its end records change together under the lock

    def until(self, condition, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition(): return
            self.o.tick(1); time.sleep(.01)
        self.fail('The office did not reach the expected state')

    def plans(self):
        return [e for e in self.o.events if e['kind'] == 'plan']

    def theo_runs(self, kind='chat'):
        return [r for r in self.o.runs.values() if r['agent'] == 'Theo' and r['kind'] == kind]


class DependencyDirection(Room):
    def test_dependencies_follow_actual_inputs_in_either_direction(self):
        o=self.office()
        build=self.create('Working application','Linus')
        for kind,owner in [('design','Ada'),('document','Mara')]:
            task=self.create('Inspect delivered '+kind,owner,deliverable_type=kind,dependencies=[build['id']])
            self.assertEqual(task['dependencies'],[build['id']])
        self.assertIsNone(o.architecture_task())
        self.assertEqual(o.task(build['id'])['dependencies'],[])

    def test_saved_tasks_keep_their_dependencies(self):
        o = self.office()
        upgrade = o.create_task('Upgrade the gameplay', owner='Linus')
        direction = o.create_task('Visual direction', owner='Ada', deliverable_type='design', dependencies=[upgrade['id']])   # saved before 0200
        o._save(); o.pool.shutdown(wait=True); o.preview_sites.shutdown()
        self.o = Office(self.tmp.name, llm=self.model)
        self.assertEqual(self.o.task(direction['id'])['dependencies'], [upgrade['id']])


class ArchitectureAgreement(Room):
    def test_the_agreed_architecture_opens_implementation_while_riley_reviews(self):
        o = self.office()
        architecture = o.task(self.create('Architecture', 'Mara', architecture=True)['id'])
        build = o.task(self.create('Game loop', 'Linus', dependencies=[architecture['id']])['id'])
        o.path('docs').mkdir(); o.path('docs/architecture.md').write_text('# Architecture\n')
        ready = lambda: o.dependency_ready(architecture)
        # Closed before the agreement: while Mara writes it, while the team answers, while she revises it once.
        architecture['state'] = 'ongoing'
        self.assertFalse(ready())
        for status in ('reviewing', 'revising'):
            architecture['architecture_round'] = dict(status=status, version=architecture['version'], reviewers=['Linus', 'Ada', 'Riley'], answered=[], missing=[], runs={})
            self.assertFalse(ready(), status)
        architecture['architecture_round']['status'] = 'done'
        architecture.update(state='review', review={'status': 'pending'})
        # A round some reviewer could not answer is no agreement of the team, and nor is an earlier architecture's record.
        o._record_architecture(architecture, ['Linus', 'Riley'])
        self.assertFalse(ready())
        o._record_architecture(architecture, ['Linus', 'Ada', 'Riley']); o.project['architecture']['task_id'] = 99
        self.assertFalse(ready())
        # Agreed by Linus, Ada and Riley: open while Riley's document review waits or runs.
        o.project['architecture']['task_id'] = architecture['id']
        for status in ('pending', 'running'):
            architecture['review'] = {'status': status}
            self.assertTrue(ready(), status)
        # The office starts Linus's implementation while the review waits for Riley.
        architecture['review'] = {'status': 'pending'}; o.agents['Riley']['busy'] = True
        o.tick(1)
        self.assertEqual(build['state'], 'ongoing')
        self.assertTrue(any(r['agent'] == 'Linus' and r['kind'] == 'task' and r['task_id'] == build['id'] for r in o.runs.values()))
        self.assertEqual(architecture['review'], {'status': 'pending'})

    def test_implementation_written_during_the_architecture_review_does_not_restart_it(self):
        model = Reviewed()
        o = self.office(model)
        o.path('README.md').write_text('# Dragon\n')   # a working file that is not part of the architecture
        architecture = o.task(self.create('Architecture', 'Mara', architecture=True)['id'])
        build = o.task(self.create('Game loop', 'Linus', dependencies=[architecture['id']])['id'])
        self.until(lambda: (o.project.get('architecture') or {}).get('agreed_by') == ['Linus', 'Ada', 'Riley'])
        agreed = architecture['version']
        # Riley reviews the document while Linus builds on the agreement and writes his module.
        self.until(lambda: o.path('src/game.js').is_file() and not o.agents['Linus']['busy'])
        self.assertEqual((architecture['state'], (architecture['review'] or {}).get('status')), ('review', 'running'))
        model.gate.set()
        self.until(lambda: architecture['state'] == 'done')
        self.assertEqual((architecture['version'], architecture['review']['verdict']), (agreed, 'pass'))
        self.assertNotIn('review_source_retries', architecture)
        self.assertFalse([e for e in o.events if 'Sources changed during QA' in e['text']])
        self.assertLess(model.index('Linus', 'TASK:'), model.index('Riley', 'finish'))
        # Riley's verdict on the architecture is bound to the architecture's files; an application's still to every file.
        self.assertEqual(set(architecture['review']['source_files']), {'docs/architecture.md'})
        self.assertIn('src/game.js', o.review_sources(build))


class Reviewed:
    """Mara writes the architecture and the round agrees it. Riley's review of it reads the document (`reviewing`), then
    waits on `gate` before passing. Linus, started by the office, writes his module once that review has begun."""
    def __init__(self):
        self.gate, self.reviewing, self.calls, self.lock = threading.Event(), threading.Event(), [], threading.Lock()

    def generate(self, *args, **kwargs):
        system, messages = kwargs.get('system_prompt', ''), kwargs.get('messages', [])
        if 'checking in on' in system: return response('continue')
        agent = system.split(',', 1)[0].replace('You are ', '')
        request = '\n'.join(str(m.get('content')) for m in messages if m.get('role') == 'user')
        turn = sum(1 for m in messages if m.get('role') == 'assistant')
        kind = next((k for k in ('ARCHITECTURE REVISION', 'ARCHITECTURE REVIEW', 'REVIEW task', 'TASK:') if k in request), '?')
        with self.lock: self.calls.append((agent, kind))
        if kind == 'ARCHITECTURE REVIEW': return response(f'{agent}: agreed, the module split works for me.')
        if kind == 'ARCHITECTURE REVISION': return response(calls=[call('report_progress', 'revision-ready', status='ready', summary='Nothing to change: everyone agreed.', next_step='Review the architecture.')])
        if kind == 'REVIEW task' and '"architecture_document": "docs/architecture.md"' in request:
            if turn == 0:
                self.reviewing.set()
                return response(calls=[call('read_file', 'q', path='docs/architecture.md')])
            self.gate.wait(20)
            with self.lock: self.calls.append((agent, 'finish'))
            return response(calls=[call('finish_review', 'v', verdict='pass', summary='Context, modules, flows and ownership are there.')])
        if kind == 'TASK:' and agent == 'Mara':
            return response(calls=[call('write_file', 'w', path='docs/architecture.md', content='# Architecture\n\n| Module | Owner | Files |\n|---|---|---|\n| Loop | Linus | src/game.js |\n')]) if turn == 0 else response(calls=[call('report_progress', 'architecture-ready', status='ready', summary='Architecture module ownership is documented.', next_step='Review the architecture.')])
        if kind == 'TASK:' and agent == 'Linus':
            if turn == 0: self.reviewing.wait(20)
            return response(calls=[call('write_file', 'g', path='src/game.js', content='export const loop = () => {};\n')]) if turn == 0 else response(calls=[call('report_progress', 'game-ready', status='ready', summary='Game loop module written.', next_step='Review the implementation.')])
        return response('Done.')

    def index(self, agent, kind):
        return next(i for i, c in enumerate(self.calls) if c == (agent, kind))


class ParallelPlanCheck(Room):
    def test_spare_capacity_does_not_force_an_extra_planning_turn(self):
        o=self.office(Planner(before=[call('create_task','a',title='Core increment',owner='Linus',acceptance_criteria=['A real result']),
                                    call('create_task','b',title='Persistence increment',owner='Linus',acceptance_criteria=['Saved after reload']),
                                    'Workstreams planned; Ada and Mara can contribute when needed.']))
        rid=o.start_chat('Theo','Plan the next product increment.');self.settle()
        self.assertEqual(o.runs[rid]['steps'],3)
        self.assertEqual(len(o.tasks),2)
        self.assertEqual(self.model.checks(),[])
        self.assertTrue(all(t['audience']=='internal' for t in o.tasks))

    def test_idle_capacity_alone_does_not_trigger_a_manager_run(self):
        o=self.office();o.create_task('Core increment','Linus')
        o.project['board_audit_at']=time.time()-BOARD_AUDIT_EVERY-1
        o.audit_board()
        self.assertEqual(self.theo_runs('audit'),[])
        self.assertFalse(o._needs_assignment('Ada'))


class TheoPlansForParallelWork(Room):
    def test_saved_default_profiles_upgrade_and_kickoff_uses_delivery_dashboard(self):
        o=self.office()
        defaults={n:p for n,role,p,color,station in ROLES}
        self.assertIn('Every project starts with its initialization',defaults['Theo'])
        self.assertIn('fully featured, functioning, high-quality product',defaults['Theo'])
        o.agents['Theo']['personality']=PREVIOUS_PERSONALITIES['Theo'][-1]
        o.pause_project();o._save();o.pool.shutdown(wait=True);o.preview_sites.shutdown()
        self.o=Office(self.tmp.name,llm=self.model)
        self.assertTrue(self.o.paused())
        self.assertEqual(self.o.agents['Theo']['personality'],defaults['Theo'])
        self.assertIn('update_dashboard',self.o.agents['Theo']['tools'])
        self.assertIn('report_progress',self.o.agents['Linus']['tools'])
        with self.assertRaisesRegex(ValueError,'paused'):self.o.kickoff()
        self.o.project['delegate']=False   # Theo's kickoff itself (see test_customer_delegate.py for the intake before it)
        self.o.resume_project();self.o.kickoff();self.settle()
        request=self.theo_runs()[0]['trace'][0]['text']
        self.assertIn('with update_dashboard record the product objective and the acceptance criteria: one line per thing the customer brief asks for',request)   # outcomes for the customer (content_plan.KICKOFF_SPEC)
        self.assertIn('The two first plans, both mandatory',request)
        self.assertIn('architecture=true',request); self.assertIn('deliverable_type="design"',request)
        self.assertNotIn('a chain of tasks across owners is the failure mode',request)


if __name__=='__main__': unittest.main()
