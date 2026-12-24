"""The office's model-facing tools after their adversarial review (22 December): arguments read by the tool's own signature,
paths spelled as the project spells them, caps that parallel calls cannot pass together, bounded results, errors that name
the expected form instead of a Python error, and guidance that keeps the control words the model sent."""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.art_station as art_station
import theoffice.browser_actions as browser_actions
import theoffice.content_plan as content_plan
import theoffice.delivery_process as delivery_process
import theoffice.quality_path as quality_path
import theoffice.team_context as team_context
import theoffice.tool_arguments as tool_arguments
from theoffice.engine import Office
from test_art_station import sheet
from test_engine import Fake
from theoffice.tool_feedback import tool_error_feedback


def needs(path: str): pass


def typed(flag: bool = False, n: int = 0, task_id: int = 0, name: str = '', items: list[str] = [], seconds: float = 0, status: str = '', actions: list[dict] = None): pass


class Arguments(unittest.TestCase):
    def test_values_are_read_by_the_signature(self):
        c = lambda **a: tool_arguments.coerce(typed, a)
        self.assertIs(c(flag='false')['flag'], False); self.assertIs(c(flag='True')['flag'], True); self.assertIs(c(flag=0)['flag'], False); self.assertIs(c(flag='')['flag'], False)
        self.assertEqual(c(n='3')['n'], 3); self.assertEqual(c(n=4.0)['n'], 4); self.assertEqual(c(task_id='#7')['task_id'], 7); self.assertEqual(c(n=None)['n'], 0)
        self.assertEqual(c(name=3)['name'], '3'); self.assertEqual(c(seconds='2.5')['seconds'], 2.5); self.assertEqual(c(status='Ready')['status'], 'ready')
        self.assertEqual(c(items='["a"]')['items'], '["a"]', 'a JSON string is left to the tool that reads one'); self.assertEqual(c(actions=[{'action': 'click'}])['actions'], [{'action': 'click'}])
        for bad, words in ((dict(flag='maybe'), 'true or false'), (dict(n='abc'), 'whole number'), (dict(n=True), 'not true or false'), (dict(name=['a']), 'text, not a list'),
                           (dict(items=3), 'is a list'), (dict(seconds='x'), 'is a number'), (dict(actions=3), 'is a list')):
            with self.assertRaisesRegex(ValueError, words): c(**bad)
        with self.assertRaisesRegex(ValueError, 'required'): tool_arguments.coerce(lambda path: None, dict(path=None)) if False else tool_arguments.coerce(needs, dict(path=None))
        self.assertEqual(tool_arguments.coerce(typed, dict(unknown='x')), dict(unknown='x'), 'an unknown name is the tool\'s own error')
        self.assertEqual(tool_arguments.coerce(None, dict(n='3')), dict(n='3'))

    def test_the_guidance_keeps_control_words_and_redacts_payload(self):
        kept = tool_error_feedback('browser_test', lambda inspect_frame: None, {'inspect_frame': 'false'}, ValueError('inspect_frame must be true or false.'))
        self.assertIn('true or false', kept)
        kept = tool_error_feedback('install_kit', lambda name, path: None, {'name': 'motion', 'path': 'SRC/motion.js'}, ValueError('path is a new .js file (for example src/motion.js)'))
        self.assertIn('src/motion.js', kept)
        kept = tool_error_feedback('make_sound', lambda kind, effect: None, {'kind': ['effect'], 'effect': 'shot'}, ValueError('kind is "music" or "effect" (shot, hit)'))
        self.assertIn('"effect" (shot', kept)
        kept = tool_error_feedback('finish_check', lambda expert: None, {'expert': [{'test': 'the hero jumps two tiles', 'status': 'passed', 'observed': 'jumped 2 tiles'}]}, ValueError('status is "passed", "fails" or "not observed".'))
        self.assertIn('"passed"', kept)
        hidden = tool_error_feedback('create_task', lambda title, owner: None, {'title': 'Private notes', 'owner': 'Mara'}, ValueError('“Private notes” repeats open task #2 of Mara'))
        self.assertNotIn('Private notes', hidden); self.assertIn('of Mara', hidden)
        hidden = tool_error_feedback('write_file', lambda path, content: None, {'path': 'src/a.js', 'content': 'apikey'}, ValueError('apikey is refused in src/a.js'))
        self.assertNotIn('apikey', hidden); self.assertIn('src/a.js', hidden)
        # A plan row's title is a board label: the coverage refusal names the findings back, even when an item is titled after one (The Hollow Crown: 'defect, [redacted]').
        rows = {'items': [{'title': 'Progress is lost on reload', 'kind': 'fix', 'owner': 'Linus', 'file': 'src/game.js', 'build': 'Save the journey to localStorage at each region and restore it on load; the check reloads mid-heath.'}]}
        kept = tool_error_feedback('plan_items', lambda items: None, rows, ValueError('This plan leaves 2 finding(s) without an item: defect, Progress is lost on reload | defect, The README presents the product as unfinished work'))
        self.assertIn('defect, Progress is lost on reload', kept); self.assertNotIn('localStorage', kept)


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Fake()); self.o.new_project('Moor game', brief='An original side-scrolling shooter over a moor, five worlds, played from index.html.'); self.o.project['path'] = quality_path.PATH
        self.o._start = lambda agent, prompt, kind, task_id=None, extra=None, defer=False: dict(id='run-kickoff', agent=agent['name'], kind=kind, status='running', task_id=task_id, cancel=False, trace=[], prompt=prompt)
        self.requests = []
        def backend(request):
            self.requests.append(request); return sheet(), {'total_tokens': 300}
        self.o.image_backend = backend
        self.env = patch.dict(os.environ, {art_station.ENV_MODEL: 'gpt-image-2'}); self.env.start()

    def tearDown(self):
        self.env.stop(); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def run_of(self, agent, task=None, kind='task', rid=None):
        return dict(id=rid or f'run-{agent}', agent=agent, kind=kind, task_id=task['id'] if task else None, task_version=task['version'] if task else None, cancel=False, trace=[])

    def task(self, title, owner, state='ongoing', **kw):
        t = self.o.create_task(title, owner, state='backlog', **kw); t['state'] = state; return t

    def write(self, rel, text='x'):
        p = self.o.workspace / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text); return p

    def test_the_real_tools_are_typed_as_the_coercion_expects(self):
        t = self.task('Build the base', 'Linus', state='ongoing'); tools = self.o.tools_for(self.o.agents['Linus'], self.run_of('Linus', t))
        flags = tool_arguments.coerce(tools['edit_file'], dict(path='src/a.js', pattern='let', replacement='const', replace_all='false', use_regex='False'))
        self.assertEqual((flags['replace_all'], flags['use_regex']), (False, False))
        self.assertEqual(tool_arguments.coerce(tools['read_file'], dict(path='src/a.js', start_line='3', end_line='0'))['start_line'], 3)
        self.assertEqual(tool_arguments.coerce(tools['search_files'], dict(pattern='x', path=None, file_pattern=None, context_lines='2')), dict(pattern='x', path='', file_pattern='*', context_lines=2))
        self.assertEqual(tool_arguments.coerce(tools['run_program'], dict(stdin=3.5))['stdin'], '3.5')
        ada = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', self.task('Hero sheet', 'Ada', state='ongoing', deliverable_type='design')))
        picture = tool_arguments.coerce(ada['make_image'], dict(prompt='p', path='design/a.png', transparent='false', slice='False', local='0', pixel_size='64'))
        self.assertEqual((picture['transparent'], picture['slice'], picture['local'], picture['pixel_size']), (False, False, False, 64))
        theo = self.o.tools_for(self.o.agents['Theo'], self.run_of('Theo', kind='audit'))
        self.assertEqual(tool_arguments.coerce(theo['manage_task'], dict(task_id='#1', action='Postpone', reason='later', expected_version='0')), dict(task_id=1, action='postpone', reason='later', expected_version=0))
        with self.assertRaisesRegex(ValueError, 'defects is a list'): tool_arguments.coerce(self.o.tools_for(self.o.agents['Riley'], self.run_of('Riley', t, kind='review'))['finish_review'], dict(verdict='pass', summary='s', defects=3))

    def test_a_path_is_text_spelled_as_the_project_spells_it(self):
        self.write('src/content/miner.js', 'export const miner = 1;\n')
        with self.assertRaisesRegex(ValueError, 'is spelled src/content/miner.js'): self.o.path('SRC/content/miner.js')
        with self.assertRaisesRegex(ValueError, 'is spelled src/content/miner.js'): self.o.path('src/content/Miner.JS')
        self.assertEqual(self.o.path('src/content/miner.js').name, 'miner.js'); self.assertEqual(self.o.path('src/content/drone.js').name, 'drone.js', 'a new file keeps the spelling it is given')
        for bad, words in ((None, 'relative project path'), (3, 'relative project path'), ('', 'relative project path'), ('src/y8.js ', 'space at an end'), (' src/y8.js', 'space at an end')):
            with self.assertRaisesRegex(ValueError, words): self.o.path(bad)
        # Ownership compares case-folded too: a teammate's item file under another spelling is still theirs.
        mara = self.task('Miner', 'Mara', state='ongoing'); mara['item'] = dict(kind='enemy', file='src/content/miner.js', unit='miner')
        linus = self.task('Drone', 'Linus', state='ongoing'); linus['item'] = dict(kind='enemy', file='src/content/drone.js', unit='drone')
        with self.assertRaisesRegex(ValueError, 'another open item|#%d' % mara['id']): self.o.check_output_ownership('Linus', linus, 'SRC/content/miner.js')
        accepted, refused = content_plan.check_items([dict(title='Core: the engine loop', kind='core', owner='Linus', file='SRC/engine.js', build='The loop runs at 60 Hz and draws every layer; the check counts 60 frames in one second of the page.')],
                                                     open_files=['src/other.js'], exists=lambda p: True, writers={'src/engine.js': 'Core: engine'}, planned=['Core: engine'])[:2]
        self.assertEqual((len(accepted), accepted[0]['after']), (1, ['Core: engine']), 'one writer at a time for a file under any spelling')
        refused = content_plan.check_items([dict(title='A new drone', kind='enemy', owner='Linus', file='src/other.JS', build='A drone that strafes twice a second across the lane; the check counts its shots in ten seconds of play.')],
                                           open_files=['src/other.js'], exists=lambda p: False, kinds=('enemy',))[1]
        self.assertTrue(refused and 'already the new file of another open item' in refused[0])
        self.assertEqual(self.o.relativize(f'{self.o.workspace.resolve()}/src/a.js and {self.o.workspace}/b.js'), 'src/a.js and b.js')

    def test_a_missing_task_is_named_and_dependencies_are_checked(self):
        t = self.task('Build the base', 'Linus', state='ongoing')
        with self.assertRaisesRegex(ValueError, 'No task #999'): self.o.task(999)
        with self.assertRaisesRegex(ValueError, 'task number'): self.o.task('x')
        self.assertIs(self.o.task(f'#{t["id"]}'), t)
        with self.assertRaisesRegex(ValueError, 'No task #999'): delivery_process.prerequisites(self.o.tasks, [999])

    def test_pictures_count_from_the_cap_check_so_parallel_calls_cannot_pass_it(self):
        design = self.task('Hero sheet', 'Ada', state='ongoing', deliverable_type='design')
        self.o.project['art'] = dict(images=art_station.ROOM_CAP - 2, tokens=0, log=[])
        results = {}
        def make(i):
            tools = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', design, rid=f'run-{i}'))
            try: results[i] = json.loads(tools['make_image'](prompt='a small original moor beetle, bronze shell, side view, 16-bit', path=f'design/p{i}.png'))
            except ValueError as exc: results[i] = str(exc)
        threads = [threading.Thread(target=make, args=(i,)) for i in range(8)]
        for th in threads: th.start()
        for th in threads: th.join()
        made = [r for r in results.values() if isinstance(r, dict)]; refused = [r for r in results.values() if isinstance(r, str)]
        self.assertEqual((len(made), len(refused)), (2, 6)); self.assertEqual(set(refused), {art_station.CAP_REACHED.format(cap=art_station.ROOM_CAP)})
        art = self.o.project['art']; self.assertEqual((art['images'], len(art['log']), len(self.requests)), (art_station.ROOM_CAP, 2, 2))
        self.assertFalse(any(x.get('pending') for x in art['log']), 'no ticket is left behind')
        # A picture the backend did not make does not count.
        self.o.project['art'] = dict(images=0, tokens=0, log=[])
        def failing(request): raise RuntimeError('image model down')
        self.o.image_backend = failing
        with self.assertRaises(RuntimeError): self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', design))['make_image'](prompt='a small original moor beetle, bronze shell, side view, 16-bit', path='design/q.png')
        self.assertEqual((self.o.project['art']['images'], self.o.project['art']['log']), (0, []))

    def test_browser_and_syntax_results_are_bounded(self):
        big = dict(ok=True, steps=[dict(action='evaluate', expression='x', actual='q' * 200000, ok=True), dict(action='text', actual='short', ok=True)])
        report, warning = browser_actions.bound(big)
        self.assertIn('cut: 197,000 more characters', report['steps'][0]['actual']); self.assertEqual(report['steps'][1]['actual'], 'short'); self.assertIn('Results are cut', warning)
        self.assertLess(len(json.dumps(report)), browser_actions.REPORT_TEXT)
        small = dict(ok=True, steps=[dict(action='text', actual='short', ok=True)]); self.assertEqual(browser_actions.bound(small), (small, ''))
        wide = dict(ok=True, steps=[dict(action='evaluate', actual='w' * 3000, ok=True) for _ in range(40)])
        report, warning = browser_actions.bound(wide); self.assertLess(len(json.dumps(report)), browser_actions.REPORT_TEXT + 5000); self.assertTrue(warning)
        for i in range(320): self.write(f'gen/d{i // 40}/f{i}.json', '{"a": 1}')
        t = self.task('Build the base', 'Linus', state='ongoing'); tools = self.o.tools_for(self.o.agents['Linus'], self.run_of('Linus', t))
        report = tools['validate_files']()
        self.assertIn('PASS syntax: 300 files', report); self.assertIn('20 more files were not checked', report); self.assertLess(len(report), 600)
        self.assertIn('FAIL', tools['validate_files'](paths=[self.write('gen/bad.json', '{').relative_to(self.o.workspace).as_posix()]))

    def test_check_rows_read_strings_and_severity_words(self):
        self.assertEqual((content_plan.line_status('', ok='true'), content_plan.line_status('', ok='false'), content_plan.line_status('', ok=True)), ('works', 'fails', 'works'))
        self.assertEqual([content_plan.severity_word(w) for w in ('Critical', 'blocker', 'High', 'minor', 'cosmetic', 'odd', '')], ['high', 'high', 'high', 'low', 'low', 'medium', 'medium'])

    def test_the_delegate_sees_her_own_visits(self):
        # Cleo judged the opening from the tester's combat shots for three verdicts: her own visits' frames never reached her turn (builders only). Now they do.
        from PIL import Image
        import theoffice.customer_delegate as customer_delegate
        qa = self.o.workspace / '.qa'; qa.mkdir(exist_ok=True); Image.new('RGB', (4, 4), (10, 20, 30)).save(qa / 'v-0.png')
        checks = [dict(inspect_frame=True, screenshot='v-0.png', steps=[])]
        hers = dict(id='v', agent='Cleo', kind=customer_delegate.RUN_KIND, pending_browser_frame='v-0.png', browser_checks=checks)
        [framed] = self.o.builder_frames(hers); self.assertTrue(framed.endswith('v-0-captioned.png'), 'her frame carries its provenance: which visit, after what, opened on what')
        self.assertEqual(Image.open(framed).size, (4, 44), 'the caption strip above the frame')
        self.assertEqual(self.o.builder_frames(dict(hers, kind='task')), [str(qa / 'v-0.png')], 'a builder gets the frame itself'); self.assertEqual(self.o.builder_frames(dict(hers, kind='review')), [], 'a reviewer reads the report')

    def test_a_quota_hold_lifts_when_the_seats_move_to_another_provider(self):
        # 23 December: the relay's accounts hit their weekly limit and the rooms slept four hours at a time; the owner moved them to a local model, and a sleep on the old provider must not hold them.
        import time
        relay = self.o.effective_config().get('endpoint_id', ''); self.o.project['quota_hold'] = dict(until=time.time() + 3600, since='now', reason='429', endpoint_id=relay)
        self.assertTrue(self.o.quota_held(), 'the room sleeps on the provider that refused')
        for a in self.o.agents.values(): a['endpoint_id'] = 'local-omlx'
        self.assertFalse(self.o.quota_held()); self.assertNotIn('quota_hold', self.o.project); self.assertTrue(any('moved to another provider' in e['text'] for e in self.o.events))
        self.o.project['quota_hold'] = dict(until=time.time() + 3600, since='now', reason='429')   # a hold recorded before the endpoint was written in it: the installation default was the provider
        self.assertFalse(self.o.quota_held(), 'the seats are elsewhere than the default endpoint')

    def test_one_question_once(self):
        theo = self.o.tools_for(self.o.agents['Theo'], self.run_of('Theo', self.task('Plan', 'Theo', state='ongoing', deliverable_type='document')))
        if 'ask_customer' in theo:
            theo['ask_customer']('Which of the five worlds opens the game?')
            with self.assertRaisesRegex(ValueError, 'already before the customer'): theo['ask_customer']('Which of the five worlds opens the game?')
            self.assertEqual(len(self.o.project['customer_questions']), 1)


class BuilderContext(unittest.TestCase):
    """A builder's run does not resend the discovery's research pages, the customer's dossier files or the proposal-stage documents on every call."""
    def room(self, tmp):
        (Path(tmp) / 'docs').mkdir(); (Path(tmp) / 'design').mkdir()
        for name in ('architecture.md', 'tools.md', 'state-of-the-art.md', 'design-references.md'): (Path(tmp) / 'docs' / name).write_text(f'# {name}\nCURRENT_{name.split(".")[0].upper().replace("-", "_")} the moor shooter, five worlds, bosses, keyboard.\n')
        (Path(tmp) / 'design' / 'handoff.md').write_text('# Handoff\nCURRENT_HANDOFF the moor shooter: five worlds, bosses, keyboard.\n')
        linus = dict(name='Linus', role='Software engineer', tools=[]); theo = dict(name='Theo', role='Engineering manager', tools=[])
        tasks = [dict(id=1, title='State of the art: Moor game', owner='Mara', state='done', version=1, dependencies=[], output_paths=['docs/state-of-the-art.md'], discovery='state_of_the_art'),
                 dict(id=2, title='Design: Moor game', owner='Ada', state='done', version=1, dependencies=[], output_paths=['design/handoff.md'], deliverable_type='design'),
                 dict(id=4, title='Tools and probes: Moor game', owner='Linus', state='done', version=1, dependencies=[], output_paths=['docs/tools.md'], discovery='tools'),
                 dict(id=5, title='Design references: Moor game', owner='Ada', state='done', version=1, dependencies=[], output_paths=['docs/design-references.md'], discovery='design_references'),
                 dict(id=3, title='Walking skeleton of the moor shooter: five worlds, bosses, keyboard', owner='Linus', state='ongoing', version=1, dependencies=[1, 2, 4, 5], output_paths=['src/game.js'], context='Build the shooter skeleton: five worlds, bosses, keyboard controls.', acceptance_criteria=['The page opens on the title.'])]
        runs = {'research': dict(id='research', project_id='room', task_id=1, task_version=1, agent='Mara', kind='task', status='done',
                                 trace=[dict(kind='tool_call', name='fetch_url', tool_call_id='f', arguments={'url': 'https://example.test/shooters'}),
                                        dict(kind='tool_result', name='fetch_url', tool_call_id='f', text='RIVAL_PAGE a store page of another moor shooter with five worlds, bosses and keyboard play.')]),
                'design': dict(id='design', project_id='room', task_id=2, task_version=1, agent='Ada', kind='task', status='done',
                               trace=[dict(kind='tool_call', name='read_file', tool_call_id='r', arguments={'path': 'dossier/ref.png'}),
                                      dict(kind='tool_result', name='read_file', tool_call_id='r', text='CUSTOMER_PICTURE a moor shooter screen with five worlds, bosses and keyboard hints.')])}
        project = dict(id='room', title='Moor game', brief='An original shooter over a moor, five worlds, played from index.html.', architecture=dict(path='docs/architecture.md', version=1),
                       discovery={'state_of_the_art': 1, 'tools': 4, 'design_references': 5}, program_network_enabled=False)
        return dict(project=project, tasks=tasks, agents={'Linus': linus, 'Theo': theo}, runs=runs, workspace=tmp), linus, theo

    def test_a_builder_gets_the_contracts_and_not_the_bibliography(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot, linus, theo = self.room(tmp)
            built = team_context.build_context(snapshot, linus, task_id=3)
            self.assertIn('CURRENT_HANDOFF', built['text']); self.assertIn('CURRENT_ARCHITECTURE', built['text']); self.assertIn('CURRENT_TOOLS', built['text'])
            self.assertNotIn('CURRENT_STATE_OF_THE_ART', built['text']); self.assertNotIn('CURRENT_DESIGN_REFERENCES', built['text'])
            self.assertNotIn('RIVAL_PAGE', built['text']); self.assertNotIn('CUSTOMER_PICTURE', built['text'])
            reasons = {(o.get('kind'), o.get('label')): o.get('reason') for o in built['manifest']['omitted']}
            self.assertEqual(reasons.get(('fetch_url', 'https://example.test/shooters')), team_context.OTHER_RESEARCH); self.assertEqual(reasons.get(('read_file', 'dossier/ref.png')), team_context.OTHER_RESEARCH)
            managed = team_context.build_context(snapshot, theo, task_id=3, run_kind='audit')
            self.assertIn('RIVAL_PAGE', managed['text'], 'the manager keeps the research he judges the proposal by')


if __name__ == '__main__':
    unittest.main()
