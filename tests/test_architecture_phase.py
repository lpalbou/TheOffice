"""Architecture first (0150): Mara designs the architecture from the spec before implementation, the team agrees it
in one bounded round, implementation waits for it, and the room can show who is looking at the wall."""
import copy
import json
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
import theoffice.engine as engine
from theoffice.engine import Office, ROLES
from theoffice.collaboration_policy import allowed_tools, ARCHITECTURE_CRITERIA, ARCHITECTURE_REVIEW_TOOLS, BOARD_AUDIT_EVERY, WRITE_TOOLS
from theoffice.context_packets import task_packet, project_packet, status_digest

DOCUMENT = '''# Architecture: Shooter

## Context
```mermaid
flowchart LR
  Player --> Game
```

## Modules and interfaces
```python
# not a heading: inside a code block
```

```mermaid
flowchart TB
  Input -- "keys → intents" --> State
```

| Module | Owner | Files |
|---|---|---|
| Input | Linus | src/input.js |
'''
SEQUENCE = '''

## Flow: start a level
```mermaid
sequenceDiagram
  Player->>Input: Enter
  Input->>State: start()
```
'''
# Saved rooms from before 0150 carry these default role texts (engine.ROLES at a7c14c8).
THEO_BEFORE = "Own user needs, scope, priorities and measurable acceptance criteria. Linus owns technical decisions; Riley owns independent testing. Turn goals into coherent, manageable deliverables with a clear owner, objective, acceptance criteria and only the relevant input paths and dependencies. Split large implementations into incremental pieces that can be validated separately; size every task so its owner can finish it in a few focused steps, scoped to the modules it creates or changes, and turn multi-part requests or feedback into an ordered, module-by-module plan; avoid unnecessary planning-only tasks. Delegate implementation to Linus, design to Ada, research to Mara. Never create recursive planning tasks. Plan parallel work when useful: split implementation into independently owned files or components (for example Ada owns visual assets, art, styles and UI, Linus owns game logic, Mara owns evidence and acceptance cases). Agree interfaces and file ownership before concurrent edits; never assign multiple writers to one file. Dependencies represent required inputs, not blanket phase gates. Start independent work immediately and integrate afterward. Do not create a separate QA task: Riley automatically reviews every delivery. During integration, commission only distinct evidence-based audits that can affect the result, not busywork. Keep the board true to the work: every open task well described and in its right column, every teammate with work while work exists; fix the board and nudge owners, never do their work. Before a multi-module build, Mara owns an architecture note (docs/architecture.md: module map, interfaces, a diagram) that the implementation tasks cite; visual assets such as sprites, illustrations, palettes and effects are Ada's tasks, never the engineer's."
MARA_BEFORE = 'Independently challenge technical proposals and failure assumptions. Compare at least three credible options, including the simplest reversible approach; identify tradeoffs and recommend a concrete course. Own technical escalations separately from Linus implementation and Riley verification. Investigate evidence and constraints; never invent results. Keep technical decisions within the team. Ask Theo to involve the customer only for preferences, scope, budget or outcome tradeoffs. Own the architecture: write and keep docs/architecture.md current before and during implementation, with the module map, the interfaces and contracts between modules and the data flow, drawn as diagrams in fenced ```mermaid blocks, so Linus builds against it and Riley tests against it.'
STATE_KEYS = {'path', 'version', 'agreed_by', 'agreed_at', 'changed_at', 'task_id', 'diagrams', 'files', 'agreed_version', 'amendments'}


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


def call(name, cid, **arguments):
    return dict(name=name, arguments=arguments, call_id=cid)


def answer(agent):
    return f'{agent}: I agree with the module split; I need the State interface named with its inputs and outputs.'


class Team:
    """Plays every teammate from the request it receives: the agent comes from the system prompt, the work from the
    request, the turn from the assistant messages so far. `fail` names reviewers whose architecture review fails."""
    def __init__(self, fail=()):
        self.fail, self.calls, self.lock = set(fail), [], threading.Lock()

    def generate(self, *args, **kwargs):
        system, messages = kwargs.get('system_prompt', ''), kwargs.get('messages', [])
        if 'checking in on' in system: return response('continue')
        agent = system.split(',', 1)[0].replace('You are ', '')
        request = '\n'.join(str(m.get('content')) for m in messages if m.get('role') == 'user')
        turn = sum(1 for m in messages if m.get('role') == 'assistant')
        kind = next((k for k in ('ARCHITECTURE REVISION', 'ARCHITECTURE REVIEW', 'ARCHITECTURE AGREED', 'BOARD AUDIT', 'REVIEW task', 'Start or resume this project', 'TASK:') if k in request), '?')
        with self.lock:
            self.calls.append(dict(agent=agent, kind=kind, turn=turn, request=request, tools=[t._tool_definition.name for t in kwargs.get('tools') or []]))
        if kind == 'Start or resume this project':
            script = [call('create_task', 'k0', title='Build the game loop', owner='Linus', acceptance_criteria=['The ship moves']),
                      call('create_task', 'k1', title='Architecture', owner='Mara', architecture=True, acceptance_criteria=['A level loads in under a second'], context='Keep it small.'),
                      call('create_task', 'k2', title='Build the game loop', owner='Linus', acceptance_criteria=['The ship moves'])]
            return response(calls=[script[turn]]) if turn < len(script) else response('Planned: the architecture comes first.')
        if kind == 'ARCHITECTURE REVIEW':
            if agent in self.fail: raise RuntimeError('The model service is unavailable')
            return response(calls=[call('read_file', 'r-' + agent, path='docs/architecture.md')]) if turn == 0 else response(answer(agent))
        if kind == 'ARCHITECTURE REVISION':
            if turn == 0: return response(calls=[call('edit_file', 'rev', path='docs/architecture.md', pattern='| Input | Linus | src/input.js |', replacement='| Input | Linus | src/input.js |' + SEQUENCE)])
            return response(calls=[call('report_progress', 'revision-ready', status='ready', summary='Changed: added the start-a-level sequence and named the State interface.', next_step='Review the revised architecture.')])
        if kind == 'TASK:' and agent == 'Mara':
            if turn == 0: return response(calls=[call('write_file', 'w', path='docs/architecture.md', content=DOCUMENT)])
            return response(calls=[call('report_progress', 'ready', status='ready', summary='Architecture delivered: context, module ownership and interface diagrams are written.', next_step='Review the architecture.')])
        if kind == 'REVIEW task':
            if turn == 0: return response(calls=[call('read_file', 'q', path='docs/architecture.md')])
            return response(calls=[call('finish_review', 'v', verdict='pass', summary='The architecture covers context, modules, flows and ownership.')])
        return response('Board in order.' if agent == 'Theo' else 'Done.')

    def index(self, agent, kind):
        return [i for i, c in enumerate(self.calls) if c['agent'] == agent and c['kind'] == kind]


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def office(self, model=None, brief='Make a space shooter'):
        self.model = model or Team()
        self.o = Office(self.tmp.name, llm=self.model); self.o.new_project('Shooter', brief)
        return self.o

    def create(self, kind, title, owner, **fields):
        run = dict(id='plan-' + kind, agent='Theo', kind=kind, cancel=False)
        return json.loads(self.o.tools_for(self.o.agents['Theo'], run)['create_task'](title, owner, **fields))

    def architecture(self, **fields):
        return self.o.task(self.create('chat', 'Architecture', 'Mara', architecture=True, **fields)['id'])

    def write(self, rel, content):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content) if isinstance(content, bytes) else p.write_text(content)
        return p

    def until(self, condition, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition(): return
            self.o.tick(1); time.sleep(.01)
        self.fail('The office did not reach the expected state')

    def settle(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (any(r['status'] in ('queued', 'running') for r in self.o.runs.values()) or any(a['busy'] for a in self.o.agents.values())): time.sleep(.005)

    def architecture_events(self):
        return [e['text'] for e in self.o.events if e['kind'] == 'architecture']


class OptionalArchitecture(Room):
    def test_implementation_can_start_without_a_formal_architecture_task(self):
        o=self.office()
        build=self.create('chat','First working increment','Linus',acceptance_criteria=['The user can start it'])
        self.assertEqual(build['dependencies'],[])
        self.assertIsNone(o.architecture_task())
        self.assertEqual(build['audience'],'internal')

    def test_explicit_architecture_rounds_preserve_spec_and_real_dependencies(self):
        o=self.office();architecture=self.architecture(acceptance_criteria=['The product starts'])
        with self.assertRaisesRegex(ValueError,'already open'):self.architecture()
        build=self.create('audit','Integrated product','Linus',dependencies=[architecture['id']],input_paths=['docs/architecture.md'])
        self.assertEqual(build['dependencies'],[architecture['id']])
        self.assertEqual(architecture['spec_criteria'],['The product starts'])
        self.assertIn('Make a space shooter',architecture['context'])
        self.assertEqual(architecture['audience'],'internal')

    def test_legacy_independence_annotation_is_preserved_without_an_automatic_gate(self):
        o=self.office();architecture=self.architecture()
        with self.assertRaisesRegex(ValueError,'independence_reason'):self.create('chat','Spike','Linus',independent_of_architecture=True)
        spike=self.create('chat','Executable API spike','Linus',independent_of_architecture=True,independence_reason='Measure the real API')
        self.assertEqual(spike['dependencies'],[])
        self.assertTrue(spike['independent_of_architecture'])
        self.assertEqual(self.create('chat','Unrelated working increment','Linus')['dependencies'],[])


class AgreementRound(Room):
    def setUp(self):
        super().setUp()
        # This suite exercises the agreement workflow; diagram rendering has its own tests.
        checker = patch('theoffice.engine.run_diagram_check', side_effect=lambda diagrams: [dict(d, ok=True, error=None, line=None) for d in diagrams])
        checker.start()
        self.addCleanup(checker.stop)

    def deliver(self, fail=()):
        o = self.office(Team(fail))
        o.audit_board()   # arms the interval: no board audit during the test
        architecture = self.architecture(acceptance_criteria=['A level loads in under a second'])
        implementation = self.create('chat', 'Game loop', 'Linus', dependencies=[architecture['id']])
        self.until(lambda: architecture['state'] == 'done')
        return architecture, implementation

    def test_mara_delivers_the_team_answers_mara_revises_once_then_riley_reviews(self):
        architecture, implementation = self.deliver()
        o, model = self.o, self.model
        reviews = [r for r in o.runs.values() if r['kind'] == 'architecture_review']
        self.assertEqual(sorted(r['agent'] for r in reviews), ['Ada', 'Linus', 'Riley'])
        self.assertTrue(all(r['status'] == 'completed' and r['task_id'] == architecture['id'] for r in reviews))
        revisions = [r for r in o.runs.values() if r.get('architecture_revision')]
        self.assertEqual([(r['agent'], r['kind'], r['status']) for r in revisions], [('Mara', 'task', 'completed')])
        # Order: Mara's delivery, the three answers, Mara's one revision, then Riley's normal document review.
        delivered, answers = model.index('Mara', 'TASK:')[-1], [i for n in ('Linus', 'Ada', 'Riley') for i in model.index(n, 'ARCHITECTURE REVIEW')]
        revised, reviewed = model.index('Mara', 'ARCHITECTURE REVISION'), model.index('Riley', 'REVIEW task')
        self.assertTrue(delivered < min(answers) and max(answers) < min(revised) and max(revised) < min(reviewed), model.calls)
        # Reviewers read and look; they never write, delegate or consult.
        for c in model.calls:
            if c['kind'] == 'ARCHITECTURE REVIEW':
                self.assertTrue({'read_file', 'render_file'} <= set(c['tools']) <= ARCHITECTURE_REVIEW_TOOLS, c['tools'])
                self.assertIn('Answer in under 120 words: what you agree with, what blocks you or is missing for your work', c['request'])
                self.assertIn('Read docs/architecture.md (and its parts under docs/architecture/, if it has any)', c['request'])
        # The answers are stored on the task, posted in the room, and handed to Mara's revision.
        self.assertEqual(sorted(x['agent'] for x in architecture['architecture_review']), ['Ada', 'Linus', 'Riley'])
        for x in architecture['architecture_review']:
            self.assertEqual((set(x), x['text']), ({'agent', 'text', 'time'}, answer(x['agent'])))
            self.assertTrue(any(e['kind'] == 'agent' and e['agent'] == x['agent'] and e['text'] == answer(x['agent']) for e in o.events))
            self.assertIn(answer(x['agent']), model.calls[revised[0]]['request'])
        self.assertIn('Address each point: change the document or explain why not; then list what changed.', model.calls[revised[0]]['request'])
        self.assertEqual(architecture['architecture_round']['status'], 'done')
        # The agreement record, with the diagrams of the revised document.
        record = o.project['architecture']
        self.assertEqual((record['path'], record['version'], record['agreed_by'], record['changed_at'], record['task_id']),
                         ('docs/architecture.md', architecture['version'], ['Linus', 'Ada', 'Riley'], None, architecture['id']))
        self.assertTrue(record['agreed_at'])
        self.assertEqual([d['title'] for d in record['diagrams']], ['Context', 'Modules and interfaces', 'Flow: start a level'])
        self.assertEqual(record['diagrams'][2]['mermaid'], 'sequenceDiagram\n  Player->>Input: Enter\n  Input->>State: start()')
        self.assertEqual((architecture['review']['verdict'], architecture['accepted_by']), ('pass', 'team'))
        # Implementation waited for the team's agreement (0200: it opens once the round is done, while Riley reviews the
        # document); once the architecture is verified, Theo turns its modules into tasks, once.
        self.assertTrue(model.index('Linus', 'TASK:'))
        self.assertFalse([i for i in model.index('Linus', 'TASK:') if i < max(revised)])
        self.assertFalse([r for r in o.runs.values() if r.get('architecture_plan') is not None])
        events = self.architecture_events()
        for text in ('Agreement round: Linus, Ada, Riley each read it and answer once', 'answered. Mara revises the architecture once',
                     'Mara revised the architecture after the agreement round', 'verified; Theo incorporates its findings into the delivery plan'):
            self.assertTrue(any(text in e for e in events), (text, events))

    def test_a_failed_reviewer_run_does_not_block_the_round(self):
        architecture, _ = self.deliver(fail={'Ada'})
        o, model = self.o, self.model
        [failed] = [r for r in o.runs.values() if r['kind'] == 'architecture_review' and r['agent'] == 'Ada']
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(sorted(x['agent'] for x in architecture['architecture_review']), ['Linus', 'Riley'])
        self.assertTrue(any("Ada's architecture review could not complete (The model service is unavailable); the agreement round" in e for e in self.architecture_events()))
        [revised] = model.index('Mara', 'ARCHITECTURE REVISION')[:1]
        self.assertIn('Not heard', model.calls[revised]['request']); self.assertIn('- Ada: no answer (The model service is unavailable)', model.calls[revised]['request'])
        self.assertEqual(o.project['architecture']['agreed_by'], ['Linus', 'Riley'])
        self.assertEqual(len([r for r in o.runs.values() if r['kind'] == 'architecture_review']), 3)   # one round: no retry

    def test_with_no_answer_at_all_the_document_goes_to_review_without_an_agreement(self):
        architecture, _ = self.deliver(fail={'Linus', 'Ada', 'Riley'})
        self.assertEqual(self.model.index('Mara', 'ARCHITECTURE REVISION'), [])
        record = self.o.project['architecture']
        self.assertEqual((record['agreed_by'], record['agreed_at']), ([], None))
        self.assertTrue(any('No teammate could answer in the agreement round' in e for e in self.architecture_events()))
        self.assertEqual(architecture['review']['verdict'], 'pass')


class LaterChanges(Room):
    def agreed(self):
        o = self.office()
        architecture = self.architecture(); self.write('docs/architecture.md', DOCUMENT)
        o._record_architecture(architecture, ['Linus', 'Ada', 'Riley']); architecture['state'] = 'done'
        return architecture

    def finished_run(self):
        run_id = 'finished-%d' % len(self.o.runs)
        self.o.runs[run_id] = dict(id=run_id, agent='Ada', kind='task', status='completed', trace=[], finished=engine.now())

    def edit(self, run_id, **arguments):
        task = self.o.create_task('Refine the input module notes', owner='Mara', deliverable_type='document', state='backlog')
        run = dict(id=run_id, agent='Mara', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
        return self.o.tools_for(self.o.agents['Mara'], run)

    def test_a_later_edit_clears_the_agreement_and_the_next_audit_gives_mara_one_follow_up(self):
        self.agreed(); o = self.o
        before = copy.deepcopy(o.project['architecture'])
        tools = self.edit('later')
        tools['edit_file'](path='docs/architecture.md', pattern='flowchart TB', replacement='flowchart LR')
        record = o.project['architecture']
        self.assertEqual((record['version'], record['agreed_by'], record['agreed_at'], record['changed_by']), (before['version'] + 1, [], None, 'Mara'))
        self.assertTrue(record['changed_at'])
        self.assertEqual(record['previous_agreement']['agreed_by'], ['Linus', 'Ada', 'Riley'])
        self.assertEqual(record['diagrams'][1]['mermaid'], 'flowchart LR\n  Input -- "keys → intents" --> State')
        # More edits in the same run: one version, one event; diagrams follow the document.
        tools['edit_file'](path='docs/architecture.md', pattern='| Input | Linus | src/input.js |', replacement='| Input | Linus | src/input.js |' + SEQUENCE)
        self.assertEqual((record['version'], len(record['diagrams'])), (before['version'] + 1, 3))
        self.assertEqual(len([e for e in self.architecture_events() if 'changed docs/architecture.md after the agreement' in e]), 1)
        # Rewriting the same text changes nothing; another run that changes it is a new version.
        tools['write_file'](path='docs/architecture.md', content=o.path('docs/architecture.md').read_text())
        self.assertEqual(record['version'], before['version'] + 1)
        self.edit('another')['edit_file'](path='docs/architecture.md', pattern='Player --> Game', replacement='Player --> Shooter')
        self.assertEqual(record['version'], before['version'] + 2)
        self.assertEqual(o.snapshot()['architecture']['changed_at'], record['changed_at'])
        # Theo sees the changed agreement on the shared dashboard/context and
        # decides what needs work. The engine does not manufacture a follow-up.
        o.tasks[-1]['resume_required']=True;self.finished_run()
        o.project['board_audit_at']=0;o.audit_board();self.settle()
        audits=[r for r in o.runs.values() if r['kind']=='audit']
        self.assertEqual(len(audits),1)
        self.assertIn('DELIVERY DASHBOARD REVIEW',audits[0]['trace'][0]['text'])
        self.assertFalse([t for t in o.tasks if t.get('architecture_follow_up')])
        o.project['board_audit_at']=0;o.audit_board();self.settle()
        self.assertEqual(len([r for r in o.runs.values() if r['kind']=='audit']),1)
        self.assertFalse(o.dms)

    def test_an_edit_before_any_agreement_is_not_a_change(self):
        o = self.office(); self.architecture()
        self.edit('first')['write_file'](path='docs/architecture.md', content=DOCUMENT)
        self.assertNotIn('architecture', o.project)
        self.assertEqual(o.snapshot()['architecture']['agreed_by'], [])


    def test_an_amendment_the_board_commissioned_keeps_the_agreement(self):
        self.agreed(); o = self.o
        record = o.project['architecture']; agreed = record['version']
        task = o.create_task('Amend pause-to-title contract', owner='Mara', deliverable_type='document', state='backlog', created_by='Theo',
                             input_paths=['docs/architecture.md', 'design/presentation.html'])
        run = dict(id='amend', agent='Mara', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
        tools = o.tools_for(o.agents['Mara'], run)
        tools['edit_file'](path='docs/architecture.md', pattern='flowchart TB', replacement='flowchart LR')
        tools['edit_file'](path='docs/architecture.md', pattern='Player --> Game', replacement='Player --> Shooter')   # same run: one version
        self.assertEqual((record['agreed_by'], record['version'], record['agreed_version'], record.get('changed_at')), (['Linus', 'Ada', 'Riley'], agreed + 1, agreed, None))
        self.assertNotIn('cleared_version', record)
        self.assertEqual([(a['version'], a['task_id'], a['by']) for a in record['amendments']], [(agreed + 1, task['id'], 'Mara')])
        line = next(l for l in status_digest(o.project, o.tasks, o.agents, [], o.workspace).splitlines() if l.startswith('Architecture:'))
        self.assertIn(f'agreed v{agreed} by Linus, Ada, Riley, amended v{agreed + 1} by #{task["id"]}', line)
        self.assertNotIn('not agreed again', line)
        self.assertEqual(o.snapshot()['architecture']['amendments'][0]['task_id'], task['id'])
        self.assertEqual(len([e for e in self.architecture_events() if 'amended docs/architecture.md' in e]), 1)
        # An edit outside such a task still clears the agreement, as before.
        self.edit('other')['edit_file'](path='docs/architecture.md', pattern='Player --> Shooter', replacement='Player --> Ship')
        self.assertEqual((record['agreed_by'], record['version']), ([], agreed + 2))
        self.assertIn('not agreed again yet', status_digest(o.project, o.tasks, o.agents, [], o.workspace))

    def test_a_saved_room_whose_amendment_cleared_the_agreement_gets_it_back(self):
        self.agreed(); o = self.o
        record = o.project['architecture']; agreed = record['version']
        task = o.create_task('Amend the input contract', owner='Mara', deliverable_type='document', state='backlog', created_by='Theo', input_paths=['docs/architecture.md']); task['state'] = 'done'
        o.runs['old-amend'] = dict(id='old-amend', agent='Mara', kind='task', task_id=task['id'], status='completed', trace=[])
        record.update(previous_agreement=dict(agreed_by=record['agreed_by'], agreed_at=record['agreed_at'], version=agreed), agreed_by=[], agreed_at=None,
                      version=agreed + 1, cleared_version=agreed + 1, changed_at='2026-12-11T00:22:39+00:00', changed_by='Mara', changed_run_id='old-amend')
        o.snapshot()
        self.assertEqual((record['agreed_by'], record['agreed_version'], record['changed_at']), (['Linus', 'Ada', 'Riley'], agreed, None))
        self.assertNotIn('cleared_version', record)
        self.assertIn(f'amended v{agreed + 1} by #{task["id"]}', status_digest(o.project, o.tasks, o.agents, [], o.workspace))


class ConsultingTheWall(Room):
    def test_reading_the_architecture_or_a_design_walks_the_agent_to_the_wall_until_tick_clears_it(self):
        o = self.office()
        self.write('docs/architecture.md', DOCUMENT); self.write('src/game.js', 'export const hero = 1;\n'); self.write('design/hero.svg', '<svg xmlns="http://www.w3.org/2000/svg"><title>hero</title></svg>')
        picture = self.o.path('design/ship.png'); Image.new('RGB', (8, 8), '#336699').save(picture)
        task = o.create_task('Look', owner='Linus', state='backlog')
        def tools(name):
            return o.tools_for(o.agents[name], dict(id='look-' + name, agent=name, kind='task', task_id=task['id'], task_version=task['version'], cancel=False))
        tools('Linus')['read_file']('src/game.js')
        self.assertIsNone(o.agents['Linus']['consulting'])
        tools('Linus')['read_file']('docs/architecture.md')
        seen = o.agents['Linus']['consulting']
        self.assertEqual((seen['kind'], seen['path']), ('architecture', 'docs/architecture.md'))
        ahead = (datetime.fromisoformat(seen['until']) - datetime.now(timezone.utc)).total_seconds()
        self.assertTrue(6.5 < ahead <= 8.1, ahead)
        tools('Ada')['render_file']('design/ship.png')
        self.assertEqual({k: o.agents['Ada']['consulting'][k] for k in ('kind', 'path')}, {'kind': 'design', 'path': 'design/ship.png'})
        tools('Riley')['search_files']('svg xmlns')
        self.assertEqual({k: o.agents['Riley']['consulting'][k] for k in ('kind', 'path')}, {'kind': 'design', 'path': 'design/hero.svg'})
        tools('Mara')['search_files']('hero')   # hits game.js and the design: the design is the wall
        self.assertEqual(o.agents['Mara']['consulting']['path'], 'design/hero.svg')
        agents = {a['name']: a for a in o.snapshot()['agents']}
        self.assertEqual(agents['Linus']['consulting'], seen)
        o.tick()
        self.assertEqual(o.agents['Linus']['consulting'], seen)   # still looking
        seen['until'] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(timespec='milliseconds')
        o.tick()
        self.assertIsNone(o.agents['Linus']['consulting'])
        self.assertIsNotNone(o.agents['Ada']['consulting'])
        self.assertIsNone({a['name']: a for a in o.snapshot()['agents']}['Linus']['consulting'])


class Snapshot(Room):
    def test_architecture_state_follows_the_document_and_its_agreement(self):
        o = self.office()
        self.assertIsNone(o.snapshot()['architecture'])
        self.write('docs/architecture.md', DOCUMENT)
        state = o.snapshot()['architecture']
        self.assertEqual(set(state), STATE_KEYS)
        self.assertEqual((state['path'], state['agreed_by'], state['agreed_at'], state['changed_at'], state['task_id']), ('docs/architecture.md', [], None, None, None))
        # ok/error are the office's verdict from its last check (0290): none ran for a file written outside the tools.
        self.assertEqual(state['diagrams'], [dict(title='Context', mermaid='flowchart LR\n  Player --> Game', ok=None, error=None),
                                             dict(title='Modules and interfaces', mermaid='flowchart TB\n  Input -- "keys → intents" --> State', ok=None, error=None)])
        architecture = self.architecture()
        self.assertEqual(o.snapshot()['architecture']['task_id'], architecture['id'])
        o._record_architecture(architecture, ['Linus', 'Ada', 'Riley'])
        state = o.snapshot()['architecture']
        self.assertEqual((set(state), state['agreed_by'], state['version']), (STATE_KEYS, ['Linus', 'Ada', 'Riley'], architecture['version']))
        self.assertTrue(state['agreed_at'])
        # Polled every second: the diagrams are extracted again only when the file changes.
        with patch('theoffice.engine.mermaid_diagrams', wraps=engine.mermaid_diagrams) as extract:
            o.snapshot(); o.snapshot()
            self.assertEqual(extract.call_count, 0)
            self.write('docs/architecture.md', DOCUMENT + SEQUENCE)
            self.assertEqual(len(o.snapshot()['architecture']['diagrams']), 3)
            self.assertEqual(extract.call_count, 1)

    # state.designs (the designs beside the architecture on the wall) is covered by tests/test_designs.py.


class Policy(unittest.TestCase):
    def test_architecture_review_runs_only_read_and_look(self):
        office = Office(tempfile.mkdtemp(), llm=Team())
        try:
            for name, agent in office.agents.items():
                tools = allowed_tools(agent, dict(kind='architecture_review'))
                self.assertTrue(tools <= ARCHITECTURE_REVIEW_TOOLS, (name, tools))
                self.assertFalse(tools & (WRITE_TOOLS | {'create_task', 'consult_specialist', 'send_dm', 'finish_review', 'ask_customer'}))
            self.assertEqual(allowed_tools(office.agents['Linus'], dict(kind='architecture_review')), ARCHITECTURE_REVIEW_TOOLS)
        finally: office.pool.shutdown(); office.preview_sites.shutdown()

    def test_rooms_with_the_previous_role_texts_upgrade_on_load(self):
        root = tempfile.mkdtemp()
        office = Office(root, llm=Team()); office.new_project('Old room')
        office.agents['Theo']['personality'], office.agents['Mara']['personality'] = THEO_BEFORE, MARA_BEFORE
        office._save(); office.pool.shutdown(); office.preview_sites.shutdown()
        reopened = Office(root, llm=Team())
        try:
            defaults = {n: p for n, r, p, c, s in ROLES}
            for name in ('Theo', 'Mara'): self.assertEqual(reopened.agents[name]['personality'], defaults[name])
            self.assertIn('shared delivery dashboard',defaults['Theo']);self.assertIn('Every project starts from your architecture',defaults['Mara'])
        finally: reopened.pool.shutdown(); reopened.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
