"""Every teammate knows the team, their role and where the project stands (0330): role texts always current (a profile
nobody changed follows the office default; a customised one is kept and the room is told once), a roster that says who
owns what (Theo included), rules sent by role, a PROJECT STATUS block first in every work and conversation run, the
owner's end-of-run report on the task (last_report) read by the board audit, and consultations that work: queued for a
busy teammate, answered into the asker's next turn, grounded in the files."""
import copy
import json
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office, ROLES, now
from theoffice.role_history import PREVIOUS_PERSONALITIES, ROLE_SCOPES, text_hash
from theoffice.context_packets import project_packet, status_digest, task_packet, STATUS_LIMIT
from theoffice.collaboration_policy import BOARD_AUDIT_EVERY

DEFAULTS = {n: p for n, r, p, c, s in ROLES}
# Pre-repository defaults still saved in live rooms (snake-live-end-to-end, space-invader) before 0330.
SNAKE_THEO = ('Own user needs, scope, priorities and measurable acceptance criteria. Linus owns technical decisions; Riley owns independent '
              'testing. Turn goals into a small number of concrete deliverables. Delegate implementation to Linus, design to Ada, research to '
              'Mara. Never create recursive planning tasks.')
SNAKE_ADA = 'Create useful, beautiful interfaces. Implement design in real HTML and CSS files when asked.'
SPACE_ADA = ('Create useful, beautiful interfaces. Implement design in real HTML and CSS files when asked. For design deliverables produce '
             'actual SVG diagrams, annotated desktop/mobile screen mockups and a responsive HTML presentation. Publish the presentation for '
             'the workstation. Keep design artifacts under design/ and do not overwrite the application entry point. Label proposed changes '
             'versus implemented behavior.')


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


def call(name, cid, **arguments):
    return dict(name=name, arguments=arguments, call_id=cid)


class Model:
    """Answers as the agent its system prompt names: `script(agent, call, n)` (n: that agent's nth call) or a short default."""
    def __init__(self, script=None):
        self.script, self.calls, self.lock = script, [], threading.Lock()

    def generate(self, *args, **kwargs):
        agent = re.match(r'You are (\w+)', kwargs['system_prompt']).group(1)
        record = dict(agent=agent, system=kwargs['system_prompt'], messages=copy.deepcopy(kwargs['messages']), tools={t.__name__ for t in kwargs.get('tools') or []})
        with self.lock:
            self.calls.append(record); n = sum(c['agent'] == agent for c in self.calls)
        answer = self.script(agent, record, n) if self.script else None
        if isinstance(answer, Exception): raise answer
        return answer or response(f'{agent}: done.')

    def of(self, agent):
        return [c for c in self.calls if c['agent'] == agent]


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.model = Model()
        self.o = Office(self.tmp.name, llm=self.model);self.o.config['endpoints'][0]['max_concurrent_requests']=4
        self.o.new_project('Snake')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def wait(self, run, seconds=10):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if run['status'] not in ('queued', 'running') and not self.o.agents[run['agent']]['busy']: return run
            time.sleep(.005)
        self.fail(f'{run["agent"]}’s {run["kind"]} run did not settle: {run["status"]}')

    def start(self, name, prompt, kind, task=None, **extra):
        with self.o.lock: return self.o._start(self.o.agents[name], prompt, kind, task['id'] if task else None, extra=extra or None)

    def reopen(self, data=None):
        path = self.o.workspace / '.office.json'
        if data is not None: path.write_text(json.dumps(data))
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
        pid = self.o.project['id']
        self.o = Office(self.tmp.name, llm=self.model); self.o.open_project(pid)
        return self.o

    def saved(self):
        self.o._save(); return json.loads((self.o.workspace / '.office.json').read_text())

    def kept_events(self):
        return [e for e in self.o.events if 'keeps a customised profile' in e['text']]


class RoleTexts(Room):
    def test_rooms_saved_with_the_stale_defaults_upgrade_on_load(self):
        for theo, ada in ((SNAKE_THEO, SNAKE_ADA), (DEFAULTS['Theo'], SPACE_ADA)):
            with self.subTest(ada=ada[:40]):
                data = self.saved()
                for name, text in (('Theo', theo), ('Ada', ada)):
                    data['agents'][name]['personality'] = text
                    data['agents'][name].pop('personality_default_hash')   # saved before 0330
                o = self.reopen(data)
                self.assertEqual(o.agents['Theo']['personality'], DEFAULTS['Theo'])
                self.assertEqual(o.agents['Ada']['personality'], DEFAULTS['Ada'])
                self.assertEqual(o.agents['Ada']['personality_default_hash'], text_hash(DEFAULTS['Ada']))
                self.assertEqual(self.kept_events(), [])

    def test_a_profile_equal_to_its_own_default_upgrades_and_a_customised_one_is_kept_with_one_notice(self):
        data = self.saved()
        self.assertEqual({n: a['personality_default_hash'] for n, a in data['agents'].items()}, {n: text_hash(p) for n, p in DEFAULTS.items()})
        unlisted = 'An office default that no list remembers.'   # what the room was created with, missing from role_history
        data['agents']['Riley'].update(personality=unlisted, personality_default_hash=text_hash(unlisted))
        data['agents']['Linus'].update(personality='Linus, the way this customer wants him.', personality_default_hash=text_hash('An older default.'))
        o = self.reopen(data)
        self.assertEqual(o.agents['Riley']['personality'], DEFAULTS['Riley'])
        self.assertEqual(o.agents['Linus']['personality'], 'Linus, the way this customer wants him.')
        [event] = self.kept_events()
        self.assertEqual(event['text'], 'Linus keeps a customised profile; the office default for Technical lead & engineer changed. '
                                        'To take the new default, empty the text in Linus’s profile.')
        o = self.reopen()                                       # told once per change of the default
        self.assertEqual(len(self.kept_events()), 1); self.assertEqual(o.agents['Linus']['personality'], 'Linus, the way this customer wants him.')
        o.set_agent('Linus', personality='  ')                  # an emptied profile takes the office default
        self.assertEqual(o.agents['Linus']['personality'], DEFAULTS['Linus'])

    def test_mara_owns_research_and_theo_the_information_flow(self):
        self.assertIn("Own architecture, research", DEFAULTS['Mara'])
        self.assertIn('keep the dashboard current', DEFAULTS['Theo'])
        self.assertIn("Read owner reports and QA outcomes", DEFAULTS['Theo'])
        for name in ('Theo', 'Mara'):   # the outgoing defaults upgrade too
            self.assertNotIn(DEFAULTS[name], PREVIOUS_PERSONALITIES[name]); self.assertTrue(PREVIOUS_PERSONALITIES[name][0])


class Roster(Room):
    def test_the_roster_says_who_owns_what_and_every_prompt_carries_its_roles_rules(self):
        team = project_packet(self.o.project, self.o.tasks, self.o.team())['team']   # the team, as the office gives it: the customer's delegate is not on it
        self.assertEqual([m['name'] for m in team], ['Theo', 'Ada', 'Linus', 'Mara', 'Riley'])
        theo = team[0]
        self.assertEqual((theo['role'], theo['ask_for']), ('Product manager', 'scope, priorities, the customer and the board'))
        self.assertTrue(all(m['owns'] == ROLE_SCOPES[m['name']]['owns'] and 'ask ' in m['owns'] for m in team))
        self.assertIn('research', next(m for m in team if m['name'] == 'Mara')['owns'])
        runs = [self.o.runs[self.o.start_chat(name, 'How are you?')] for name in self.o.team()]
        for run in runs: self.wait(run)
        prompts = {c['agent']: c['system'] for c in self.model.calls}
        shared = ('Your work and the board: the task you own is yours to take', 'Ending a run or publishing a checkpoint alone does not request QA.',
                  'Shared dossier attachments are indexed', 'Technical decisions stay inside the team.', 'Consult only when useful and respect file ownership.',
                  '"owns": "delivery of the complete functioning product')   # the roster in the context
        theo_only = ('Theo: maintain a working integrated application', 'Technical repair stays with the team; ask the customer only genuine product')
        # A chat builds nothing: the builders' practice and how a task run ends go to task runs only (prompt audit 2026-12).
        task_only = ('browser_test accepts action objects', 'For an implementation TASK, do the work directly', 'End every task run by calling report_progress')
        builders = ('Only Theo asks the customer: a question for the customer goes to him.',
                    'Do not route routine specialist questions through Theo.', 'Tell Theo when your task is unclear, blocked or needs re-planning',
                    'scope, priorities, the customer and the board with Theo.')
        riley_only = ('QA must independently verify the result',)
        self.assertNotIn('finish_review', prompts['Riley'])   # QA's verdict tool is sent in review runs, so a chat never describes it
        for name, prompt in prompts.items():
            with self.subTest(name):
                self.assertTrue(prompt.startswith(f'You are {name}, {self.o.agents[name]["role"]}. '))
                # The profile reaches the model whole, except sentences naming a tool this chat does not send (tool_offer).
                for sentence in re.split(r'(?<=[.!?])\s+', DEFAULTS[name]):
                    if not re.search(r'\b(finish_review|browser_test|run_program|run_check|manage_task|publish_program|write_file|edit_file|report_progress)\b', sentence): self.assertIn(sentence, prompt)
                for part in shared: self.assertIn(part, prompt)
                for part in theo_only: self.assertEqual(part in prompt, name == 'Theo', part)
                for part in builders: self.assertEqual(part in prompt, name != 'Theo', part)
                for part in riley_only: self.assertEqual(part in prompt, name == 'Riley', part)
                for part in task_only: self.assertNotIn(part, prompt)
        self.assertIn('Consult the teammate whose specialty matches a concrete question: visual design, art and assets with Ada, implementation and code modules '
                      'with Linus, architecture, interfaces and research with Mara, verification and defects with Riley.', prompts['Theo'])


class ProjectStatus(Room):
    def board(self):
        o = self.o
        arch = o.create_task('Architecture', owner='Mara', deliverable_type='document', state='backlog'); arch['state'] = 'done'
        palette = o.create_task('Palette', owner='Ada', deliverable_type='design', state='backlog'); palette['state'] = 'done'
        for rel, text in (('docs/architecture.md', '# Architecture\n'), ('index.html', '<script type=module src=src/game.js></script>\n'),
                          ('src/game.js', 'export const game = 1;\n'), ('src/input.js', 'export const keys = {};\n'), ('design/palette.svg', '<svg/>')):
            o.path(rel).parent.mkdir(parents=True, exist_ok=True); o.path(rel).write_text(text)
        palette['evidence'] = [dict(kind='file', path='design/palette.svg', time=now())]
        o.project.update(architecture_task_id=arch['id'], architecture=dict(path='docs/architecture.md', version=2, agreed_by=['Linus', 'Ada', 'Riley'], agreed_at=now(),
                                                                         changed_at=None, diagrams=[{}, {}, {}], files=['docs/architecture.md'], task_id=arch['id']))
        loop = o.create_task('Game loop', owner='Linus', dependencies=[arch['id'], palette['id']], acceptance_criteria=['The snake moves'], state='todo')
        loop['preview'] = 'index.html'
        return arch, palette, loop

    def test_a_task_run_reads_the_project_status_first(self):
        arch, palette, loop = self.board()
        self.o.tick(.1)   # the office dispatches Linus's task
        [run] = [r for r in self.o.runs.values() if r['kind'] == 'task']
        self.wait(run)
        status = run['trace'][0]['project_status']
        self.assertIn('Product goal:',status)
        self.assertIn('Next usable milestone (Theo):',status)
        self.assertIn('Architecture: agreed v2 by Linus, Ada, Riley',status)
        self.assertIn('Board: 1 in progress, 2 done.',status)
        self.assertIn(f'This run is about #{loop["id"]} Game loop (in progress, owner Linus)',status)
        self.assertIn(f'#{arch["id"]} Architecture (done)',status)
        self.assertLessEqual(len(status), STATUS_LIMIT)
        request = self.model.of('Linus')[0]['messages'][-1]['content']
        self.assertTrue(request.startswith(status + '\n\nTASK: {"id": %d, "title": "Game loop"' % loop['id']), request[:300])
        self.assertTrue(run['trace'][0]['text'].startswith('TASK: '))   # the request entry keeps the request; the status is beside it

    def test_reviews_messages_meetings_and_consultations_read_it_too_and_conversations_get_their_tasks_brief(self):
        arch, palette, loop = self.board(); loop['state'] = 'review'
        self.wait(self.start('Riley', 'REVIEW task ' + json.dumps(task_packet(loop, brief=True)), 'review', loop))
        dm = self.o.send_dm('Theo', 'Mara', 'Is the loop interface final?', task_id=loop['id'])
        with self.o.lock: question = self.o.dms[-1]; question['status'] = 'reading'
        self.wait(self.start('Mara', 'DM from Theo: Is the loop interface final?', 'dm', dm=question['id']))
        meeting = dict(a='Ada', b='Linus', task_id=loop['id'], version=loop['version'], kind='talk', topic='Palette in the loop', status='first')
        self.wait(self.start('Ada', 'MEETING with Linus about the palette', 'meeting', meeting=meeting))
        tools = self.o.tools_for(self.o.agents['Riley'], dict(id='parent', agent='Riley', kind='review', task_id=loop['id'], task_version=loop['version'], cancel=False))
        self.assertIn('Ada replied', tools['consult_specialist']('Ada', 'Which palette file is current?'))
        self.wait(self.start('Theo', 'Hello', 'chat'))
        brief = '\n\nTHE TASK THIS IS ABOUT (its brief): {"id": %d, "title": "Game loop"' % loop['id']
        riley = self.model.of('Riley')[0]['messages'][-1]['content']; mara = self.model.of('Mara')[0]['messages'][-1]['content']
        ada_meeting, ada_consult = (c['messages'][-1]['content'] for c in self.model.of('Ada')[:2])
        for request in (riley, mara, ada_meeting, ada_consult): self.assertTrue(request.startswith('PROJECT STATUS'), request[:120])
        self.assertIn(f'This run is about #{loop["id"]} Game loop (in review, owner Linus)', mara)
        self.assertIn(brief, mara)
        for request in (riley, ada_meeting, ada_consult): self.assertNotIn(brief, request)
        self.assertIn('YOUR RELEVANT PRIOR WORK', ada_consult)
        self.assertTrue(ada_consult.endswith('From Riley: Which palette file is current?'))
        self.assertTrue(self.model.of('Theo')[0]['messages'][-1]['content'].startswith('Hello'))   # a chat is a conversation with the customer: no status

    def test_the_block_stays_bounded_and_keeps_this_runs_task_and_the_open_question(self):
        arch, palette, loop = self.board()
        modules = [self.o.create_task(f'Module {i} with a long descriptive title about collision, input and rendering', owner='Linus', state='todo') for i in range(30)]
        loop['dependencies'] += [m['id'] for m in modules[:3]]
        for i in range(40):
            self.o.path(f'mod{i:02d}/file.js').parent.mkdir(); self.o.path(f'mod{i:02d}/file.js').write_text('x')
            self.o.path(f'design/a-long-sprite-sheet-name-{i:02d}.svg').write_text('<svg/>')
        palette['evidence'] += [dict(kind='file', path=f'design/a-long-sprite-sheet-name-{i:02d}.svg', time=now()) for i in range(40)]
        for name in ('Ada', 'Mara', 'Riley', 'Theo'): self.o.agents[name].update(busy=True, task_id=modules[0]['id'])
        question = 'Should the snake wrap around the walls, or stop at them and lose a life? ' * 2
        self.o.project['customer_questions'] = [dict(id='q', question=question)]
        status = status_digest(self.o.project, self.o.tasks, self.o.agents, self.o.design_state(), self.o.workspace, agent='Linus', task_id=loop['id'])
        self.assertLessEqual(len(status), STATUS_LIMIT)
        lines = status.split('\n')
        self.assertTrue(lines[-2].startswith(f'This run is about #{loop["id"]} Game loop (to do, owner Linus); it depends on #{arch["id"]} Architecture (done), '
                                             f'#{palette["id"]} Palette (done), #{modules[0]["id"]} Module 0'), lines[-2])
        self.assertGreater(len(lines[-2]), 200)   # kept at its full line length while other lines gave way
        self.assertTrue(lines[-1].startswith('Open customer question (Theo asked; the room waits for the answer): “Should the snake wrap around the walls, or stop'), lines[-1])
        self.assertTrue(lines[-1].endswith('”.'))
        self.assertIn('Board: 31 to do, 2 done.', status)
        with patch('theoffice.context_packets.STATUS_LIMIT', 1000):   # tighter: every other line gives way before these two
            tight = status_digest(self.o.project, self.o.tasks, self.o.agents, self.o.design_state(), self.o.workspace, agent='Linus', task_id=loop['id'])
        self.assertLessEqual(len(tight), 1000); self.assertEqual(tight.split('\n')[-2:], lines[-2:])
        code=next(line for line in lines if line.startswith('Code:'))
        self.assertTrue(code.startswith('Code: index.html 46 B, design/ 41 files') and code.endswith('…') and len(code)<200,code)   # the file list gave way


class Reports(Room):
    def test_the_final_message_of_a_task_run_is_the_tasks_last_report(self):
        t = self.o.create_task('Game loop', owner='Linus', state='backlog'); t['state'] = 'ongoing'
        report = 'Built the loop in src/loop.js and published index.html. Left: the pause key.'
        self.model.script = lambda agent, c, n: response(report) if agent == 'Linus' else None
        run = self.wait(self.start('Linus', 'TASK: build the loop', 'task', t))
        self.assertEqual({k: v for k, v in t['last_report'].items() if k != 'time'},
                         dict(agent='Linus', text=report, run_id=run['id'], kind='task', version=t['version']))

    def test_the_board_audit_hears_of_stale_reports_and_work_in_progress_without_a_run(self):
        o = self.o
        stalled = o.create_task('Input module', owner='Linus', state='backlog'); stalled['state'] = 'ongoing'
        moved = o.create_task('Score module', owner='Linus', state='backlog'); moved.update(state='review', review={'status': 'complete', 'verdict': 'pass'}, version=2)
        moved['last_report'] = dict(agent='Linus', time='2026-11-11T10:00:00+00:00', text='Score done.', run_id='r', kind='task', version=1)
        fresh = o.create_task('Sound', owner='Ada', state='backlog'); fresh.update(state='review', review={'status': 'complete', 'verdict': 'pass'})
        fresh['last_report'] = dict(agent='Ada', time=now(), text='Sounds done.', run_id='s', kind='task', version=fresh['version'])
        o.create_task('Research levels', owner='Mara', state='todo')   # an idle teammate with work: the audit is due
        o.audit_board()
        o.runs['done'] = dict(id='done', agent='Ada', kind='task', status='completed', finished=now(), trace=[])
        o.project['board_audit_at'] = time.time() - BOARD_AUDIT_EVERY - 1
        o.audit_board()
        [audit] = [r for r in o.runs.values() if r['kind'] == 'audit']
        request = audit['trace'][0]['text']
        self.assertIn(f'In progress with nobody working on it: #{stalled["id"]} Input module (Linus, no run yet).', request)
        self.assertIn(f'Reports older than their task (written for an earlier version, nobody on it now): #{moved["id"]} (Linus reported on v1 at '
                      f'2026-11-11T10:00:00+00:00; the task is v2, in review).', request)
        self.assertNotIn(f'#{fresh["id"]} (Ada reported', request)


class Consultations(Room):
    def test_a_busy_teammate_answers_when_free_and_the_reply_reaches_the_askers_next_turn(self):
        o = self.o
        o.path('design/palette.json').parent.mkdir(); o.path('design/palette.json').write_text('{"snake": "#3c9"}')
        t = o.create_task('Game loop', owner='Linus', state='backlog'); t['state'] = 'ongoing'
        o.path('src.js').write_text('// loop')
        answered = threading.Event()
        def script(agent, c, n):
            if agent == 'Linus':
                if n == 1: return response(calls=[call('consult_specialist', 'ask', recipient='Ada', question='Which colour is the snake?')])
                if n == 2:
                    assert answered.wait(10)   # Ada answers while Linus works on
                    return response(calls=[call('read_file', 'read', path='src.js')])
                return response('Used the palette colour.')
            if agent == 'Ada':
                if n == 1: return response(calls=[call('read_file', 'pal', path='design/palette.json')])
                assert '#3c9' in c['messages'][-1]['content']
                return response('The snake is #3c9 (design/palette.json).')
        self.model.script = script
        o.agents['Ada']['busy'] = True                             # Ada works on something else
        run = self.start('Linus', 'TASK: build the loop', 'task', t)
        deadline = time.monotonic() + 10
        while not any(d.get('status') == 'waiting' for d in o.dms) and time.monotonic() < deadline: time.sleep(.005)
        [question] = o.dms
        self.assertEqual((question['sender'], question['recipient'], question['queued'], question['task_id']), ('Linus', 'Ada', True, t['id']))
        o.tick(.1); self.assertEqual(question['status'], 'waiting')   # still busy: it waits
        o.agents['Ada']['busy'] = False
        o.tick(.1)                                                   # free: the office delivers the question
        consultation = next(r for r in o.runs.values() if r['kind'] == 'consultation')
        self.wait(consultation); answered.set(); self.wait(run)
        result = next(e for e in run['trace'] if e['kind'] == 'tool_result' and e['name'] == 'consult_specialist')['text']
        self.assertEqual(result, 'Ada is busy: your question is queued. Ada answers when free; the reply reaches your next turn or your next run as a message. '
                                 'Continue with the work that does not depend on it.')
        self.assertEqual((consultation['agent'], consultation['status'], consultation['queued_consultation']), ('Ada', 'completed', True))
        ada = self.model.of('Ada')[0]
        self.assertIn('read_file', ada['tools']); self.assertIn('render_file', ada['tools']); self.assertNotIn('write_file', ada['tools'])
        self.assertIn('This run is about #%d Game loop' % t['id'], ada['messages'][-1]['content'])
        self.assertIn('YOUR RELEVANT PRIOR WORK', ada['messages'][-1]['content'])
        self.assertNotIn('THE TASK THIS IS ABOUT (its brief)', ada['messages'][-1]['content'])
        third = self.model.of('Linus')[2]['messages'][-1]['content']
        self.assertIn('ANSWERS TO YOUR QUEUED QUESTIONS (advice; verify claims independently):\n- Ada replied to your question “Which colour is the snake?”: '
                      'The snake is #3c9 (design/palette.json).', third)
        reply = o.dms[-1]
        self.assertEqual((question['status'], reply['status'], reply['read_run']), ('answered', 'read', run['id']))
        self.assertEqual(run['status'], 'completed')

    def test_a_reply_after_the_askers_run_reaches_their_next_run_and_a_failure_is_said_once(self):
        o = self.o
        t = o.create_task('Score', owner='Linus', state='backlog'); t.update(state='review', review={'status': 'running'})
        o.agents['Ada']['busy'] = o.agents['Mara']['busy'] = True
        def script(agent, c, n):
            if agent == 'Riley' and n == 1:
                return response(calls=[call('consult_specialist', 'a', recipient='Ada', question='Is the score font final?'),
                                       call('consult_specialist', 'm', recipient='Mara', question='Which module owns the score?')])
            if agent == 'Mara': return RuntimeError('Provider unavailable')
            if agent == 'Ada': return response('Yes, the score font is final.')
        self.model.script = script
        first = self.wait(self.start('Riley', 'REVIEW task #%d' % t['id'], 'review', t))
        o.agents['Ada']['busy'] = o.agents['Mara']['busy'] = False
        o.tick(.1)
        for r in [r for r in o.runs.values() if r['kind'] == 'consultation']: self.wait(r)
        t['review'] = {'status': 'running'}
        second = self.wait(self.start('Riley', 'REVIEW task #%d again' % t['id'], 'review', t))
        request = second['trace'][0]['text']
        self.assertIn('Ada → Riley (new): Yes, the score font is final.', request)
        self.assertIn('Mara could not answer your question “Which module owns the score?” (Provider unavailable). Ask again if you still need it.', request)
        third = self.wait(self.start('Riley', 'REVIEW task #%d once more' % t['id'], 'review', t))
        self.assertNotIn('could not answer', third['trace'][0]['text'])
        self.assertEqual(first['status'], 'completed')

    def test_a_consultation_from_a_task_looks_at_the_files_to_answer(self):
        o = self.o
        o.path('docs/notes.md').parent.mkdir(); o.path('docs/notes.md').write_text('Levels load from data/levels/*.json')
        t = o.create_task('Level loader', owner='Linus', state='backlog'); t['state'] = 'ongoing'
        def script(agent, c, n):
            if agent == 'Linus' and n == 1: return response(calls=[call('consult_specialist', 'ask', recipient='Mara', question='Where do levels load from?')])
            if agent == 'Mara' and n == 1: return response(calls=[call('read_file', 'r', path='docs/notes.md')])
            if agent == 'Mara': return response('From data/levels/*.json, per docs/notes.md.')
        self.model.script = script
        run = self.wait(self.start('Linus', 'TASK: load levels', 'task', t))
        result = next(e for e in run['trace'] if e['kind'] == 'tool_result' and e['name'] == 'consult_specialist')['text']
        self.assertEqual(result, 'Mara replied: From data/levels/*.json, per docs/notes.md.\nThis is advice; verify claims independently.')
        consultation = next(r for r in o.runs.values() if r['kind'] == 'consultation')
        self.assertTrue(any(e['kind'] == 'tool_result' and e['name'] == 'read_file' and 'data/levels' in e['text'] for e in consultation['trace']))


if __name__ == '__main__':
    unittest.main()
