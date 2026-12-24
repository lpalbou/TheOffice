"""A product built as a base plus content items (content_plan.py).

The model writes one compact pass per conversation and then reports the work finished. So a project is built as a small
complete base whose content is registered, a plan of content items, and one fresh run per item, whose builder
registers the unit themselves; the product's own self-check accepts an item, not a review run."""
from datetime import datetime, timezone, timedelta
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.content_plan as content_plan
from theoffice.collaboration_policy import ARCHITECTURE_CRITERIA, allowed_tools
from theoffice.engine import Office, now

BUILD = 'A drone that flies left on a 40 px sine and fires one aimed shot every 1.5 s; 3 hit points, 100 points. Check: it appears in stage 1 and its shot can hit the ship.'
UNITS = {'enemy': ['drone'], 'boss': ['warden']}
# What an expert would test, as every check reports it (content_plan.EXPERT_TESTS).
EXPERT = [dict(test='The game can be won by playing, without a test switch', status='works', observed='The play action reached the ending in 148 s with 1 life left'),
          dict(test='The second boss attacks where the player is', status='works', observed='With the ship at y=400 its 6 shots crossed y=380..420'),
          dict(test='A hit costs exactly one life and is not repeated while the ship blinks', status='works', observed='3 hits in 2 s cost 1 life; lives went 3, 2, 2, 2')]


class Rules(unittest.TestCase):
    def test_the_self_check_file_names_a_program_or_a_page(self):
        self.assertEqual(content_plan.selfcheck_spec('{"run": "python -m probe selfcheck"}'), dict(run='python -m probe selfcheck'))
        self.assertEqual(content_plan.selfcheck_spec('{"page": "index.html?check=1"}'), dict(page='index.html?check=1', call='window.__selfcheck()'))
        for bad in ('not json', '[]', '{}', '{"run": "x", "page": "y"}', '{"page": "http://elsewhere/x.html"}', '{"page": "../x.html"}'):
            with self.assertRaises(ValueError, msg=bad): content_plan.selfcheck_spec(bad)

    def test_the_result_is_the_last_json_object_with_ok_and_units_by_kind(self):
        found = content_plan.parse_selfcheck('loading {braces}\n{"note": 1}\n{"ok": true, "units": {"enemy": ["drone", "drone", {"name": "miner"}]}, "used": {"enemy": ["drone"]}, "failed": []}\n')
        self.assertEqual(found, dict(ok=True, units={'enemy': ['drone', 'miner']}, used={'enemy': ['drone']}, failed=[]))
        self.assertFalse(content_plan.parse_selfcheck(dict(ok=True, units={'enemy': ['a']}, failed=[dict(unit='a', error='boom')]))['ok'], 'a failed unit is not ok, whatever the flag says')
        for bad in ('enemy drone: OK', '{"ok": true}', '{"ok": true, "units": ["drone"]}'):
            with self.assertRaises(ValueError, msg=bad): content_plan.parse_selfcheck(bad)

    def test_the_inventory_line_says_what_the_default_run_does_not_reach(self):
        self.assertEqual(content_plan.inventory_line({}), 'nothing yet')
        self.assertEqual(content_plan.inventory_line({'enemy': ['a', 'b']}, {'enemy': ['a']}), '2 enemy (a, b). Registered but not reached by the default run: enemy/b')
        self.assertEqual(content_plan.lost_units({'enemy': ['a', 'b']}, {'enemy': ['b'], 'boss': ['w']}), ['enemy/a'])

    def test_a_unit_is_a_new_file_and_a_core_item_or_a_fix_an_existing_one(self):
        item = lambda **over: dict(dict(title='Drone', kind='enemy', owner='Linus', file='./src/content/drone.js', build=BUILD), **over)
        exists = lambda path: path in ('src/engine.js', 'src/content/old.js')
        accepted, refused = content_plan.check_items([item(), item(title='Report', kind='core', owner='Ada', file='src/engine.js'), item(title='Stage 1', kind='stage', file='src/content/stage1.js', after=['Drone'])], set(), exists)
        self.assertEqual([(a['title'], a['kind'], a['file'], a['after']) for a in accepted],
                         [('Drone', 'enemy', 'src/content/drone.js', []), ('Report', 'core', 'src/engine.js', []), ('Stage 1', 'stage', 'src/content/stage1.js', ['Drone'])])
        self.assertEqual(refused, [])
        cases = [(item(owner='Riley'), 'owner must be one of'), (item(file='src/content/old.js'), 'a unit is a new file'), (item(kind='fix', file='src/missing.js'), 'names the existing file'),
                 (item(build='A drone.'), 'with numbers'), (item(file='../x.js'), 'inside the project'), (item(title=''), 'no title')]
        for bad, why in cases:
            accepted, refused = content_plan.check_items([bad], set(), exists)
            self.assertEqual(accepted, []); self.assertIn(why, refused[0])
        accepted, refused = content_plan.check_items([item(), item(title='Other drone')], set(), exists)
        self.assertEqual(len(accepted), 1); self.assertIn('already the new file of another open item', refused[0])
        self.assertEqual(content_plan.check_items([], set(), exists), ([], []), 'a brief with nothing in the plural needs no item')

    def test_the_architecture_asks_for_the_content_interface_not_an_ownership_table(self):
        text = ' '.join(ARCHITECTURE_CRITERIA)
        self.assertIn('content interface', text); self.assertIn('two deliberately different units', text); self.assertIn(content_plan.SELFCHECK_FILE, text)
        self.assertNotIn('module-ownership table', text)


MINER = dict(title='Miner', file='src/content/miner.js')        # a unit the sample self-check does not list yet


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Comet Run', brief='An original shooter with three stages.')
        self.o.project['content_plan'] = dict(rounds=0)            # what kickoff sets on a new project
        self.write('docs/architecture.md', '# Architecture'); self.write('index.html', '<script src="src/engine.js"></script>\n<!-- content -->\n'); self.write('src/engine.js', 'const Game = {enemies: {}};\n')
        self.theo = dict(id='plan', kind='audit', cancel=False, critique_pushed=True, findings_pushed=True)   # heard and reminded, or asked once already: see the tests of those rules

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def write(self, rel, text):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)

    def base(self, state='done'):
        t = self.o.create_team_task(self.theo, 'Theo', 'Base: Comet Run', 'Linus', acceptance_criteria=['The title screen starts the game'], independence_reason='the base')
        t.update(state=state, preview='index.html', evidence=[dict(kind='file', path='src/engine.js', time=now()), dict(kind='file', path='index.html', time=now())])
        return t

    def plan(self, *items):
        return self.o.plan_items('Theo', self.theo, [dict(dict(title='Drone', kind='enemy', owner='Linus', file='src/content/drone.js', build=BUILD), **item) for item in items])

    def tools(self, t, run_id='item-run'):
        t['state'] = 'ongoing'
        run = dict(id=run_id, kind='task', status='completed', task_id=t['id'], task_version=t['version'], cancel=False, trace=[]); self.o.runs[run_id] = run
        return run, self.o.tools_for(self.o.agents[t['owner']], run)

    def checked(self, units=UNITS, failed=(), ok=None, **over):
        self.o.run_selfcheck = lambda: dict(dict(ok=not failed if ok is None else ok, units=units, used={}, failed=list(failed), error='', output='the output', missing=False, note=''), **over)

    def test_the_first_application_task_is_the_base_and_nothing_else_is_built_before_it_passes(self):
        base = self.base(state='todo')
        self.assertTrue(base['base']); self.assertEqual(self.o.project['content_plan']['base_task_id'], base['id'])
        self.assertEqual(base['acceptance_criteria'][0], 'The title screen starts the game'); self.assertEqual(base['acceptance_criteria'][1:], list(content_plan.BASE_CRITERIA))
        self.assertIn('THIS TASK IS THE BASE', base['context']); self.assertEqual(base['output_paths'], [], 'the base may write any file')
        with self.assertRaisesRegex(ValueError, 'is not accepted yet'):
            self.o.create_team_task(self.theo, 'Theo', 'Stage two', 'Linus', acceptance_criteria=['Stage two plays'], independence_reason='x')
        with self.assertRaisesRegex(ValueError, 'on top of an accepted base'): self.plan({})
        self.o.create_team_task(self.theo, 'Theo', 'Sound notes', 'Mara', deliverable_type='document', acceptance_criteria=['Notes exist'], independence_reason='x')   # documents are not gated

    def test_a_room_started_before_the_content_plan_keeps_its_flow(self):
        del self.o.project['content_plan']
        first = self.o.create_team_task(self.theo, 'Theo', 'Skeleton', 'Linus', acceptance_criteria=['It starts'], independence_reason='x')
        self.assertNotIn('base', first)
        self.o.create_team_task(self.theo, 'Theo', 'Stage two', 'Linus', acceptance_criteria=['Stage two plays'], independence_reason='x', dependencies=[first['id']])

    def test_the_plan_creates_one_task_per_item_and_assemblers_wait_for_their_units(self):
        base = self.base()
        said = self.plan({}, dict(title='Scoring', kind='core', owner='Mara', file='src/engine.js'), dict(title='Stage 1', kind='stage', owner='Ada', file='src/content/stage1.js', after=['Drone']),
                         dict(title='Ghost', file='src/engine.js'))
        drone, scoring, stage = [t for t in self.o.tasks if t.get('item')]
        self.assertIn(f'Planned 3 content item(s): #{drone["id"]}, #{scoring["id"]}, #{stage["id"]}', said); self.assertIn('“Ghost”: src/engine.js already exists', said)
        self.assertEqual(drone['item'], dict(kind='enemy', file='src/content/drone.js', core=False, round=1, unit='drone')); self.assertTrue(scoring['item']['core'])
        self.assertEqual((drone['state'], drone['audience'], drone['review_mode'], drone['preview'], drone['dependencies']), ('todo', 'internal', 'handoff', 'index.html', []))
        self.assertEqual(drone['acceptance_criteria'], [BUILD, content_plan.ITEM_CRITERION]); self.assertEqual(stage['dependencies'], [drone['id']])
        self.assertEqual(self.o.project['content_plan']['rounds'], 1)
        self.assertEqual([t['id'] for t in self.o.task_for_me('Linus')], [drone['id']]); self.assertEqual(self.o.task_for_me('Ada'), [], 'the assembler waits for the unit it assembles')
        self.assertIn('No item planned', self.o.plan_items('Theo', self.theo, [])); self.assertEqual(self.o.project['content_plan']['rounds'], 1, 'a round is what one check measures: a second plan before that check is the same round')

    def test_what_the_product_already_has_or_what_is_already_planned_is_not_planned_again(self):
        self.base(); self.o.project['content_plan']['inventory'] = dict(units={'enemies': ['Drone'], 'boss': ['warden']})
        said = self.plan(dict(title='Better drone', file='src/content/drone2.js', unit='drone'), dict(title='Miner', file='src/content/miner.js'), dict(title='Mining ship', file='src/content/ship.js', unit='miner'),
                         dict(title='Tune the drone', kind='core', file='src/engine.js'), dict(title='Laser', kind='weapon', file='src/content/laser.js'))
        self.assertEqual([(t['title'], t['item']['kind'], t['item']['unit']) for t in self.o.open_items()], [('Miner', 'enemies', 'miner'), ('Tune the drone', 'core', '')])
        for why in ('“Better drone”: a enemies named “drone” is already in the product or already planned', '“Mining ship”: a enemies named “miner” is already in the product or already planned',
                    '“Laser”: “weapon” is not a kind of the content interface (the product has: boss, enemies; or "core", or "fix")'):
            self.assertIn(why, said)

    def test_an_item_run_creates_files_and_makes_exact_edits_and_leaves_a_teammates_new_file_alone(self):
        self.base(); self.plan({}, dict(title='Miner', owner='Mara', file='src/content/miner.js'))
        drone, miner = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.tools(drone)
        tools['write_file']('src/content/drone.js', 'Game.enemies.drone = {};\n'); tools['write_file']('src/content/drone.js', 'Game.enemies.drone = {hp: 3};\n')   # its own new file, again
        tools['write_file']('tests/drone.test.js', '// a test\n')                                                                                    # any new file
        with self.assertRaisesRegex(ValueError, 'already exists and this run did not create it'): tools['write_file']('index.html', '<p>all of it</p>')
        with self.assertRaisesRegex(ValueError, 'index.html changed since you last read it'):                                                     # not read in this run: its text may have moved
            tools['edit_file']('index.html', pattern='<!-- content -->', replacement='<script src="src/content/drone.js"></script>\n<!-- content -->')
        tools['read_file']('index.html')
        tools['edit_file']('index.html', pattern='<!-- content -->', replacement='<script src="src/content/drone.js"></script>\n<!-- content -->')
        tools['edit_file']('index.html', pattern='<!-- content -->', replacement='<!-- more content -->')                                         # its own edit is what it last saw
        self.write('selfcheck.json', '{"page": "index.html"}')
        for change in (lambda: tools['edit_file']('selfcheck.json', pattern='index', replacement='other'), lambda: tools['write_file']('selfcheck.json', '{"run": "python easier.py"}')):
            with self.assertRaisesRegex(ValueError, 'belongs to the base'): change()                                                              # an item does not change the check that accepts it
        for bad in (dict(start_line=1, end_line=1, replacement='x'), dict(pattern='content', replacement='x', replace_all=True), dict(pattern='c.ntent', replacement='x', use_regex=True)):
            with self.assertRaisesRegex(ValueError, 'exact text as it is in the file now'): tools['edit_file']('index.html', **bad)
        tools['edit_file']('src/content/drone.js', start_line=1, end_line=1, replacement='Game.enemies.drone = {hp: 4};')   # free in a file this run created
        with self.assertRaisesRegex(ValueError, f'is the new file of #{miner["id"]}'): tools['write_file']('src/content/miner.js', 'mine')
        self.assertIn('src/content/drone.js', self.o.path('index.html').read_text())

    def test_an_item_run_has_the_tools_to_build_and_nothing_to_plan_or_message_with(self):
        self.base(); self.plan({})
        [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.tools(drone)
        names = allowed_tools(self.o.agents['Linus'], run, drone)
        self.assertLessEqual(names, content_plan.ITEM_TOOLS); self.assertLessEqual({'read_file', 'write_file', 'edit_file', 'browser_test', 'report_progress'}, names)
        self.assertFalse(names & {'create_task', 'send_dm', 'consult_specialist', 'project_info', 'whiteboard_write'})
        self.assertIn('plan_items', allowed_tools(self.o.agents['Theo'], self.theo, None)); self.assertNotIn('plan_items', allowed_tools(self.o.agents['Linus'], dict(kind='chat'), None))

    def test_the_request_and_the_context_of_an_item_run_are_the_item_and_the_core(self):
        base = self.base(); self.plan({}, dict(title='Scoring', kind='core', owner='Mara', file='src/engine.js'))
        drone, scoring = [t for t in self.o.tasks if t.get('item')]
        self.o.project['content_plan']['inventory'] = dict(units=UNITS, used={'enemy': ['drone']})
        request = self.o.item_request(drone)
        self.assertIn(f'ITEM #{drone["id"]}: Drone (kind: enemy; new file: src/content/drone.js).\n{BUILD}', request); self.assertIn('register it yourself', request); self.assertIn('browser_test', request)
        self.assertIn('existing file: src/engine.js', self.o.item_request(scoring)); self.assertIn('Make this ONE change completely', self.o.item_request(scoring))
        context = self.o.item_context(drone)
        for part in ('CUSTOMER BRIEF: An original shooter with three stages.', '1 boss (warden); 1 enemy (drone). Registered but not reached by the default run: boss/warden',
                     '--- docs/architecture.md ---', '--- src/engine.js ---\nconst Game', '--- index.html ---', 'FILES:\ndocs/architecture.md'):
            self.assertIn(part, context)
        self.assertLess(len(context), 4000, 'no board, no history: what an item costs on every turn')

    def test_the_self_check_decides_whether_an_item_is_ready(self):
        self.base(); self.plan({})
        [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.tools(drone); self.write('src/content/drone.js', 'x')
        report = lambda: tools['report_progress']('The drone is built', 'none', status='ready')
        self.checked(missing=True, error='the file does not exist')
        with self.assertRaisesRegex(ValueError, 'selfcheck.json is missing or cannot be read \\(the file does not exist\\)'): report()
        self.checked(units={})
        with self.assertRaisesRegex(ValueError, 'lists no unit'): report()
        self.checked(failed=[dict(unit='drone', error='update is not a function')])
        with self.assertRaisesRegex(ValueError, 'Failed units: drone: update is not a function.*\nOutput:\nthe output'): report()
        self.assertFalse(drone['selfcheck']['ok']); self.assertNotIn('inventory', self.o.project['content_plan'])
        self.checked(); json.loads(report())
        self.assertTrue(drone['selfcheck']['ok']); self.assertEqual(self.o.project['content_plan']['inventory']['units'], UNITS)
        self.assertEqual([e['ok'] for e in run['trace'] if e['kind'] == 'selfcheck'], [False, False, False, True])
        self.assertNotIn('source_files', run['task_submission'], 'teammates edit the same files: an item is not bound to their content')

    def test_a_unit_that_was_there_is_not_lost_and_a_teammates_unfinished_unit_holds_nobody_back(self):
        self.base(); self.plan({})
        [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.tools(drone)
        report = lambda: tools['report_progress']('Built', 'none', status='ready')
        self.o.project['content_plan']['inventory'] = dict(units={'enemy': ['scout'], 'boss': ['warden']})
        self.checked(units={'enemy': ['drone'], 'boss': ['warden']})
        with self.assertRaisesRegex(ValueError, 'were listed before your change and are gone now: enemy/scout'): report()
        self.checked(units={'enemy': ['scout', 'drone', 'miner'], 'boss': ['warden']}, failed=[dict(unit='miner', error='half written')])
        with self.assertRaisesRegex(ValueError, 'Failed units: miner'): report()        # nobody else is building: the failure is this run's to look at
        self.plan(dict(title='Miner', owner='Mara', file='src/content/miner.js'))
        [t for t in self.o.tasks if t['title'] == 'Miner'][0]['state'] = 'ongoing'
        json.loads(report())                                               # the miner is a teammate's, still being written
        self.checked(units={'enemy': ['scout', 'drone', 'miner'], 'boss': ['warden']}, failed=[dict(unit='Drone', error='no draw function')])
        with self.assertRaisesRegex(ValueError, 'Failed units: Drone'): report()        # it carries this item's name
        self.checked(units={'enemy': ['scout', 'drone'], 'boss': ['warden']}, failed=[dict(unit='scout', error='broken by an edit to the core')])
        with self.assertRaisesRegex(ValueError, 'Failed units: scout'): report()

    def test_a_unit_failing_in_a_file_a_teammate_is_changing_now_is_waited_for_and_never_excused(self):
        self.base(); self.write('src/content/swift.js', "Game.hardware['swift-one']={thrust:3};\n")
        self.o.project['content_plan']['inventory'] = dict(units={'enemy': ['drone'], 'hardware': ['swift-one']})
        self.plan(dict(title='Rival reacts', kind='core', owner='Mara', file='src/engine.js'), dict(title='Swift reliability', kind='core', owner='Linus', file='src/content/swift.js'))
        rival, swift = self.o.open_items(); run, tools = self.tools(rival)
        report = lambda: tools['report_progress']('The rival answers a launch within one season', 'none', status='ready')
        wait = content_plan.TEAMMATE_WAIT; content_plan.TEAMMATE_WAIT = 0; self.addCleanup(lambda: setattr(content_plan, 'TEAMMATE_WAIT', wait))
        broken = dict(ok=False, units={'enemy': ['drone'], 'hardware': ['swift-one']}, used={}, failed=[dict(unit='swift-one', error="Cannot assign to read only property 'resolve'")], error='', output='', missing=False, note='')
        runs = []; self.o.run_selfcheck = lambda: runs.append(1) or broken
        with self.assertRaisesRegex(ValueError, 'Failed units: swift-one'): report()
        self.assertEqual(len(runs), 1, 'nobody is changing that file: no waiting')
        swift['state'] = 'ongoing'; runs.clear()
        with self.assertRaisesRegex(ValueError, 'Failed units: swift-one'): report()
        self.assertEqual(len(runs), content_plan.TEAMMATE_WAITS + 1, 'waited for the teammate, and what still fails counts: a name in a file excuses nothing')
        runs.clear(); self.o.run_selfcheck = lambda: runs.append(1) or (broken if len(runs) < 3 else dict(broken, ok=True, failed=[]))
        json.loads(report()); self.assertEqual(len(runs), 3, 'the teammate finished: the check passes on a later run')

    def test_a_unit_failing_only_in_a_file_a_teammate_is_writing_right_now_is_theirs_and_the_item_is_done_on_its_own(self):
        # On a slow model an item run takes hours: a finished renderer was parked as blocked behind a teammate's half-written core for the whole of it.
        self.base(); self.write('src/content/swift.js', "Game.hardware['swift-one']={thrust:3};\n")
        self.o.project['content_plan']['inventory'] = dict(units={'enemy': ['drone'], 'hardware': ['swift-one']})
        self.plan(dict(title='Rival reacts', kind='core', owner='Mara', file='src/engine.js'), dict(title='Swift reliability', kind='core', owner='Linus', file='src/content/swift.js'))
        rival, swift = self.o.open_items(); run, tools = self.tools(rival)
        report = lambda: tools['report_progress']('The rival answers a launch within one season', 'none', status='ready')
        wait = content_plan.TEAMMATE_WAIT; content_plan.TEAMMATE_WAIT = 0; self.addCleanup(lambda: setattr(content_plan, 'TEAMMATE_WAIT', wait))
        broken = dict(ok=False, units={'enemy': ['drone'], 'hardware': ['swift-one']}, used={}, failed=[dict(unit='swift-one', error="Cannot assign to read only property 'resolve'")], error='', output='', missing=False, note='')
        self.o.run_selfcheck = lambda: broken
        swift['state'] = 'ongoing'; self.o.runs['linus'] = dict(id='linus', agent='Linus', kind='task', status='running', task_id=swift['id'], cancel=False, trace=[])
        self.write('src/engine.js', 'Game.rival = {reacts: true};\n'); run.setdefault('changed_files', []).append('src/engine.js')
        json.loads(report()); self.o._complete(self.o.agents['Mara'], run, 'The rival reacts.')
        self.assertEqual((rival['state'], rival['selfcheck']['ok'], rival['selfcheck']['excused'], rival['selfcheck']['excused_by']), ('done', True, ['swift-one'], [swift['id']]))
        self.assertTrue(any(f'#{rival["id"]} is done on its own units. Units failing in a file a teammate is writing right now (swift-one) are theirs to finish' in e['text'] for e in self.o.events))
        # The same failure in a file this run touched is this run's: no excuse.
        other = self.plan(dict(title='Hardware table', kind='core', owner='Ada', file='src/content/table.js')); table = self.o.open_items()[-1]; run2, tools2 = self.tools(table)
        self.write('src/content/table.js', "Game.hardware['swift-one'].thrust = 4;\n"); run2.setdefault('changed_files', []).append('src/content/table.js')
        with self.assertRaisesRegex(ValueError, 'Failed units: swift-one'): tools2['report_progress']('Table', 'none', status='ready')

    def test_an_item_whose_self_check_passed_is_done_without_a_review_run(self):
        self.base(); self.plan({})
        [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.tools(drone); self.write('src/content/drone.js', 'x'); self.checked()
        tools['report_progress']('Built', 'none', status='ready')
        self.o._complete(self.o.agents['Linus'], run, 'The drone is in.')
        self.assertEqual((drone['state'], drone['accepted_by'], drone['review']['status']), ('done', 'self-check', 'self-check'))
        self.assertTrue(any('is in the product: the self-check passes and lists 2 unit(s)' in e['text'] for e in self.o.events))
        self.assertEqual(self.o.next_review(), None, 'no review is queued for an item')

    def test_the_base_is_refused_as_ready_while_its_self_check_fails(self):
        base = self.base(state='todo'); run, tools = self.tools(base)
        with self.assertRaisesRegex(ValueError, 'No progress reports in this run'): tools['report_progress']('Wrote the registry', 'the simulation', status='working')
        tools['report_progress']('Stuck', 'none', status='blocked', blocker='The design files are missing')      # a blocker is always heard
        self.checked(missing=True, error='the file does not exist')
        with self.assertRaisesRegex(ValueError, 'Write it \\(the base owns it\\)'): tools['report_progress']('The base runs', 'the content plan', status='ready')
        self.checked(failed=[dict(unit='warden', error='no draw function')])
        with self.assertRaisesRegex(ValueError, 'Failed units: warden'): tools['report_progress']('The base runs', 'the content plan', status='ready')

    def test_the_base_is_accepted_by_its_self_check_and_then_used_once_as_a_whole(self):
        started = []
        base = self.base(state='todo'); run, tools = self.tools(base); self.checked()
        tools['report_progress']('The base runs end to end', 'the content plan', status='ready')
        self.o._complete(self.o.agents['Linus'], run, 'The base is built.')
        self.assertEqual((base['state'], base['accepted_by'], base['review']['status']), ('done', 'self-check', 'self-check'), 'no review that sends it back one defect at a time')
        self.assertTrue(any('the base is built and its self-check passes (2 unit(s))' in e['text'] for e in self.o.events))
        self.o._start = lambda agent, prompt, kind, *a, **k: started.append((agent['name'], kind, prompt)) or dict(id='r'); self.o._capacity_waited = lambda quiet: False
        self.o.project['delivery_audit_signature'] = 'before'; self.o.audit_board(); self.assertEqual(started, [], 'Theo plans after the check of the base')
        self.o._round_tick(); check = self.o.build_check_task()
        self.assertEqual((check['title'], check['build_check']), ('Check of the base', dict(round=0, items=[])))
        request = self.o.check_request(check)
        self.assertIn('BUILD CHECK OF THE BASE.', request); self.assertIn('THIS IS THE BASE: the central journey of the product on a minimal case', request); self.assertIn('Report every defect you find in one go', request)
        run, tools = self.check_run(check)
        tools['finish_check']([dict(n=1, status='works', observed='One stage and its boss played to the ending in 40 s')], [], [dict(title='Enter does nothing on game over with no continue left', where='game over', steps='lose every life', severity='medium')],
                              [dict(what='Stages', measured='1 stage', expected='3 stages')])
        self.o._complete(self.o.agents['Riley'], run, 'The base works on its minimal case.')
        self.assertTrue(any('Theo plans the first round from this.' in e['text'] for e in self.o.events)); self.o._round_tick()
        self.assertIsNone(self.o.final_task(), 'a clean check of the base is not a final'); self.assertIsNone(self.o.build_check_task())
        self.o.project['delivery_audit_signature'] = 'before'; self.o.audit_board()
        prompt = started[0][2]
        self.assertIn('CONTENT PLAN: the base is built and checked, and nothing else is built yet', prompt)
        self.assertIn('WHAT THE CHECK OF THE BASE FOUND (Riley):\n- Defect (medium): Enter does nothing on game over with no continue left', prompt); self.assertIn('- Thin: Stages (measured: 1 stage; expected: 3 stages)', prompt)
        self.assertNotIn('hear the specialists', prompt, 'the first plan is not held up by a critique'); self.assertNotIn('can go to the customer', prompt)
        with self.assertRaisesRegex(ValueError, 'it found 2 point'): self.o.plan_items('Theo', self.theo, [])
        self.plan(dict(title='Miner', file='src/content/miner.js')); [miner] = self.o.open_items(); miner.update(state='done'); self.o._round_tick()
        self.assertEqual(self.o.build_check_task()['build_check']['round'], 1, 'the check of the base is not a round of items'); self.assertTrue(self.o.rounds_left())
        request = self.o.check_request(self.o.build_check_task())
        self.assertIn('FOUND BY THE PREVIOUS CHECK (replay each of these first', request); self.assertIn('- Defect (medium): Enter does nothing on game over with no continue left', request); self.assertNotIn('- Thin: Stages', request)

    def test_a_product_whose_base_already_does_everything_goes_out_after_the_check_of_the_base(self):
        base = self.base(state='todo'); run, tools = self.tools(base); self.checked(); self.o.project['level'] = 'prototype'
        tools['report_progress']('The tool works', 'none', status='ready'); self.o._complete(self.o.agents['Linus'], run, 'Built.'); self.o._round_tick()
        run, tools = self.check_run(self.o.build_check_task())
        tools['finish_check']([dict(n=1, status='works', observed='The one command printed the expected table for the sample')])
        self.o._complete(self.o.agents['Riley'], run, 'It does what the brief asks.')
        self.assertIn('goes to the customer as the final', self.o.plan_items('Theo', self.theo, [])); self.o._round_tick()
        self.assertEqual(self.o.final_task()['checked_build']['round'], 0)

    def test_theo_is_not_woken_for_each_finished_item_and_plans_when_the_round_is_over(self):
        started = []
        self.o._start = lambda agent, prompt, kind, *a, **k: started.append((agent['name'], kind, prompt, k.get('extra'))) or dict(id='r')
        self.o._capacity_waited = lambda quiet: False
        base = self.base(); self.o.project['delivery_audit_signature'] = 'before'
        self.o.audit_board()
        [(who, kind, prompt, extra)] = started
        self.assertEqual(extra, dict(plan_round=True), 'a plan reads the product, not the history of the board')
        context = self.o.item_context()
        self.assertIn('ITEMS SO FAR:\n(none yet)', context); self.assertIn('--- docs/architecture.md ---', context); self.assertNotIn('--- src/engine.js ---', context)
        self.assertEqual((who, kind), ('Theo', 'audit')); self.assertIn('CONTENT PLAN: the base is built and checked, and nothing else is built yet', prompt); self.assertIn('ONE call to plan_items', prompt)
        self.assertNotIn('next small piece', prompt); self.assertNotIn('every free teammate has work', prompt)
        self.plan({}, dict(title='Miner', owner='Mara', file='src/content/miner.js')); drone, miner = [t for t in self.o.tasks if t.get('item')]
        del started[:]; drone.update(state='done'); self.o.project['delivery_audit_signature'] = 'before'
        self.o.audit_board(); self.assertEqual(started, [], 'a round is under way')
        miner.update(state='backlog', error='Checkpoint saved without a ready submission'); self.o.project['delivery_audit_signature'] = 'before'
        self.o.audit_board()
        self.assertIn(f'These items stopped or are blocked:\n- #{miner["id"]} Miner (Mara, src/content/miner.js): Checkpoint saved without a ready submission', started[0][2])
        self.assertEqual(started[0][3], dict(plan_round=True), 'after the base, every board review reads the product and the items')
        del started[:]; miner.update(state='done', error=''); self.o.project['delivery_audit_signature'] = 'before'; self.o.project['content_plan']['inventory'] = dict(units=UNITS)
        self.o.audit_board(); self.assertEqual(started, [], 'the round is over: the whole build is checked before Theo plans again')
        self.o.project['content_plan'].pop('planned_since_check')
        self.o.project['content_plan']['checks'] = [dict(round=1, clean=False, covered=[drone['id'], miner['id']], brief=[dict(asks='Three stages', ok=False, observed='The game ends after stage 2 at 95 s')], items=[], thin=[],
                                                         defects=[dict(title='Enter does nothing on game over', where='game-over screen', steps='lose three lives, press Enter', severity='high')])]
        self.o.project['delivery_audit_signature'] = 'before'; self.o.audit_board()
        prompt = started[0][2]
        self.assertIn('CONTENT PLAN, round 2: every item planned so far is done (2 item(s) in 1 round(s))', prompt); self.assertIn('1 boss (warden); 1 enemy (drone)', prompt)
        self.assertIn('WHAT THE CHECK OF THE WHOLE BUILD FOUND (Riley, round 1):\n- The brief asks for “Three stages”: fails. Observed: The game ends after stage 2 at 95 s\n'
                      '- Defect (high): Enter does nothing on game over [game-over screen]. Steps: lose three lives, press Enter', prompt)
        self.assertIn('every defect is a fix item', prompt); self.assertIn('Never plan an item whose purpose is to prove, verify, re-test', prompt)

    def round_done(self, *extra):
        base = self.base(); self.plan({}, *extra)
        for t in self.o.tasks:
            if t.get('item'): t.update(state='done')
        self.o._round_tick()
        return base, self.o.build_check_task()

    def check_run(self, t, uses=content_plan.CHECK_USES):
        trace = []
        for n in range(uses):
            trace += [dict(kind='tool_call', name='browser_test', tool_call_id=f'c{n}', arguments=dict(page=f'index.html?stage={n}')), dict(kind='tool_result', name='browser_test', tool_call_id=f'c{n}', text='{"passed": true}')]
        run = dict(id='check-run', kind='review', status='done', task_id=t['id'], cancel=False, created=now(), trace=trace); self.o.runs[run['id']] = run
        tools = self.o.tools_for(self.o.agents['Riley'], run); report = tools['finish_check']
        return run, dict(tools, finish_check=lambda brief, items=[], defects=[], thin=[], expert=EXPERT: report(brief, items, defects, thin, expert))

    def test_when_a_round_is_done_riley_checks_the_whole_build_by_using_it(self):
        base, check = self.round_done()
        [drone] = [t for t in self.o.tasks if t.get('item')]
        self.assertEqual((check['title'], check['state'], check['review'], check['owner'], check['preview']), ('Check of the whole build, round 1', 'review', {'status': 'pending'}, 'Linus', 'index.html'))
        self.assertEqual(check['build_check'], dict(round=1, items=[drone['id']])); self.assertEqual(self.o.next_review()['id'], check['id'])
        self.o._round_tick(); self.assertEqual(len([t for t in self.o.tasks if t.get('build_check')]), 1, 'one check per round')
        request = self.o.check_request(check)
        self.assertIn('BUILD CHECK, round 1.', request); self.assertNotIn('THIS IS THE BASE', request); self.assertIn(f'#{drone["id"]} Drone (enemy, src/content/drone.js): {BUILD}', request)
        self.assertIn('from the first screen to the end', request); self.assertIn(f'at least {content_plan.CHECK_USES} times', request); self.assertIn('what you could not observe is told to the customer as a limit and is nobody\'s work', request)
        run, tools = self.check_run(check)
        names = allowed_tools(self.o.agents['Riley'], run, check)
        self.assertEqual(names, set(content_plan.CHECK_TOOLS) & (set(self.o.agents['Riley']['tools']) | {'finish_check', 'run_check'}))
        self.assertNotIn('finish_review', names); self.assertNotIn('finish_check', allowed_tools(self.o.agents['Riley'], dict(kind='review'), drone))
        with self.assertRaisesRegex(ValueError, 'report what you measured with finish_check'): tools['finish_review']('pass', 'Fine')
        context = self.o.item_context(check)
        self.assertIn('--- docs/architecture.md ---', context); self.assertNotIn('--- src/engine.js ---', context, 'the check uses the product; it does not review its code')

    def test_a_check_is_reported_after_enough_real_uses_and_with_a_measurement_per_line(self):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        brief = [dict(n=1, asks='Three stages each ending with a boss', ok=True, observed='With ?god=1 reached the ending in 212 s; 3 bosses seen')]
        run, tools = self.check_run(check, uses=2)
        with self.assertRaisesRegex(ValueError, 'You have used the product 2 time\\(s\\) in this run.*Use it at least 6 times'): tools['finish_check'](brief)
        run['trace'] += [dict(kind='tool_call', name='run_program', tool_call_id=f'e{n}', arguments=dict(args=['x'])) for n in range(9)] + [dict(kind='tool_result', name='run_program', tool_call_id=f'e{n}', text='ERROR: it did not start') for n in range(9)]
        run['trace'] += [dict(kind='tool_call', name='browser_test', tool_call_id=f'r{n}', arguments=dict(page='index.html?stage=0')) for n in range(9)] + [dict(kind='tool_result', name='browser_test', tool_call_id=f'r{n}', text='{"passed": true}') for n in range(9)]
        with self.assertRaisesRegex(ValueError, 'You have used the product 2 time'): tools['finish_check'](brief)   # a failed call is not a use, and the same call again counts once
        run, tools = self.check_run(check)
        with self.assertRaisesRegex(ValueError, f'Report on every item built since the last check; missing: #{drone["id"]}'): tools['finish_check'](brief)
        with self.assertRaisesRegex(ValueError, 'Say what you observed for: Pause'): tools['finish_check'](brief + [dict(asks='Pause', ok=True, observed='ok')], [dict(id=drone['id'], status='thin', observed='')])
        with self.assertRaisesRegex(ValueError, f'“as written” needs the measurement that shows it; missing for: #{drone["id"]}'): tools['finish_check'](brief, [dict(id=drone['id'], status='as written', observed='yes')])
        said = json.loads(tools['finish_check'](brief, [dict(id=f'#{drone["id"]}', status='as written', observed='Seen in stage 1 at 6 s on a sine path; fired at 7.5 s and 9 s')], [], [dict(what='Bosses', measured='1 attack each', expected='2 phases')]))
        self.assertEqual(said, dict(recorded=True, brief=1, items=1, defects=0, thin=1)); self.assertEqual(run['build_report']['uses'], content_plan.CHECK_USES)

    def test_a_check_reports_on_every_line_the_product_must_do(self):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        self.o.update_delivery_plan('Theo', 'Comet Run', ['Three stages, each ending with a boss', 'Game over restarts by keyboard'], 'Round 1')
        self.assertIn('1. Three stages, each ending with a boss\n2. Game over restarts by keyboard', self.o.check_request(check))
        run, tools = self.check_run(check); item = [dict(id=drone['id'], status='thin', observed='')]
        with self.assertRaisesRegex(ValueError, 'missing: 2. Game over restarts by keyboard'): tools['finish_check']([dict(n=1, ok=True, observed='Three bosses beaten with ?god=1 in 212 s')], item)
        tools['finish_check']([dict(n=1, ok=True, observed='Three bosses beaten with ?god=1 in 212 s'), dict(asks='Game over restarts by keyboard', ok=False, observed='Enter did nothing in 3 tries')], item)
        self.assertEqual([(l['n'], l['ok']) for l in run['build_report']['brief']], [(1, True), (2, False)])

    def test_findings_go_to_the_next_round_and_a_clean_check_is_presented_as_the_final(self):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.check_run(check)
        tools['finish_check']([dict(n=1, asks='Game over with restart', ok=False, observed='Enter on the game-over screen did nothing in 3 tries')],
                              [dict(id=drone['id'], status='thin', observed='Flies straight; no sine, never fires in 30 s')], [dict(title='No restart', where='game over', steps='lose 3 lives', severity='high')])
        self.o._complete(self.o.agents['Riley'], run, 'One sentence of the brief does not work.')
        [first] = self.o.project['content_plan']['checks']
        self.assertEqual((check['state'], first['round'], first['clean'], first['task_id']), ('done', 1, False, check['id']))
        self.assertTrue(any('Check of round 1: 0 of 1 things the brief asks for work, 1 fail, 0 could not be observed; 1 defect(s) (1 high); 1 thin or missing. Theo plans the next round from this.' in e['text'] for e in self.o.events))
        self.o._round_tick(); self.assertIsNone(self.o.final_task(), 'not clean and not the last round: Theo plans')
        self.assertIn(f'- Item #{drone["id"]} Drone is thin: Flies straight', self.o._plan_steps([], []))
        self.plan(dict(title='Restart', kind='fix', file='src/engine.js'))
        [fix] = self.o.open_items(); fix.update(state='done'); self.o._round_tick()
        second = self.o.build_check_task(); self.assertEqual(second['build_check'], dict(round=2, items=[fix['id']]))
        run, tools = self.check_run(second)
        tools['finish_check']([dict(n=1, asks='Game over with restart', ok=True, observed='Enter restarted with 3 lives and score 0, twice')], [dict(id=fix['id'], status='as written', observed='Restart works from game over and from the ending')])
        self.o._complete(self.o.agents['Riley'], run, 'Everything the brief asks for works.')
        self.o._round_tick()
        final = self.o.final_task()
        self.assertEqual((final['title'], final['delivery_scope'], final['audience'], final['state'], final['owner'], final['preview']), ('Final: Comet Run', 'final', 'customer', 'review', 'Linus', 'index.html'))
        self.assertEqual((final['review']['verdict'], final['review']['limits'], final['checked_build']['round'], final['checked_build']['measured']), ('pass', [], 2, 'pass')); self.assertTrue(self.o.review_ready(final))
        frozen = self.o.path(final['presentation']['preview']); self.assertEqual(frozen.parts[-3], 'accepted-builds')
        self.write('index.html', '<h1>broken after the check</h1>')
        self.assertEqual(frozen.read_text(), '<script src="src/engine.js"></script>\n<!-- content -->\n', 'the customer opens the build as it was measured')
        self.assertEqual(self.o.prepare_presentation(final['id'])['id'], final['presentation']['id'], 'not a new copy of the working files')
        self.assertEqual(self.o.final_delivery_blockers(final), []); self.assertIn('Nothing the brief asks for fails, no expert test fails', final['context'])
        self.o._round_tick(); self.assertEqual(len([t for t in self.o.tasks if t.get('delivery_scope') == 'final']), 1)
        started = []; self.o._start = lambda *a, **k: started.append(a); self.o._capacity_waited = lambda quiet: False
        self.o.project['delivery_audit_signature'] = 'before'; self.o.audit_board(); self.assertEqual(started, [], 'the final is with the customer: nothing to plan')

    def test_a_line_works_fails_or_was_not_observed_and_what_was_not_observed_is_nobodys_work(self):
        self.o.update_delivery_plan('Theo', 'Comet Run', ['Three stages, each ending with a boss', 'Sound plays for shots and hits', 'Game over restarts by keyboard'], 'Round 1')
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.check_run(check)
        lines = [dict(n=1, status='works', observed='Three bosses beaten with ?god=1 in 212 s'), dict(n=2, status='not observed', observed='The tools here cannot hear sound; 14 oscillator starts counted'),
                 dict(n=3, status='works', observed='Enter restarted with 3 lives and score 0, twice')]
        item = [dict(id=drone['id'], status='not observed', observed='Not reached in my run of stage 1')]
        with self.assertRaisesRegex(ValueError, 'This report is not taken yet: 2 entries are "not observed": line 2 “Sound plays for shots and hits”; item #' + str(drone['id'])): tools['finish_check'](lines, item)
        tools['finish_check'](lines, [dict(id=drone['id'], status='as written', observed='Seen at 6 s on a sine path; fired at 7.5 s and 9 s')])   # she went and looked; sound stays a limit
        self.o._complete(self.o.agents['Riley'], run, 'Two lines work; sound cannot be heard here.')
        [record] = self.o.project['content_plan']['checks']
        self.assertTrue(record['clean'], 'nothing fails and two lines in three were seen working')
        self.assertTrue(any('2 of 3 things the brief asks for work, 0 fail, 1 could not be observed' in e['text'] for e in self.o.events))
        self.assertEqual(content_plan.findings_lines(record, for_plan=True), [], 'nothing for the builders')
        self.o._round_tick(); final = self.o.final_task()
        self.assertEqual(final['review']['limits'], ['Not observed by the check: “Sound plays for shots and hits”. The tools here cannot hear sound; 14 oscillator starts counted'])

    def clean_check_with(self, thin):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.check_run(check)
        tools['finish_check']([dict(n=1, status='works', observed='Three stages finished with ?god=1 in 95 s')], [dict(id=drone['id'], status='as written', observed='Seen at 6 s on a sine path; fired twice')], [], thin)
        self.o._complete(self.o.agents['Riley'], run, 'Clean.'); self.o._round_tick()
        return check

    def failing_check_with(self, defects):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.check_run(check)
        tools['finish_check']([dict(n=1, status='fails', observed='Enter on the title did nothing in 10 s')], [dict(id=drone['id'], status='as written', observed='Seen at 6 s on a sine path; fired twice')], defects, [])
        self.o._complete(self.o.agents['Riley'], run, 'Not clean.'); self.o._round_tick()
        return check

    def test_a_failing_check_is_not_rechecked_when_the_criteria_change(self):
        # The Hollow Crown, 22 December: after a failing check the manager's dashboard edit changed the criteria, and the office opened "round 2" with no items: a check of an unchanged build.
        self.failing_check_with([dict(title='Enter does not start the game', where='index.html', steps='press Enter', severity='high')])
        self.assertIsNone(self.o.build_check_task()); self.assertIsNone(self.o.final_task())
        plan = self.o.project.setdefault('delivery_plan', {}); plan['acceptance_criteria'] = self.o.check_criteria() + ['A pause screen exists']; plan['revision'] = plan.get('revision', 0) + 1
        self.o._round_tick(); self.assertIsNone(self.o.build_check_task(), 'nothing was built: the next round\'s check reads the new criteria')
        self.plan(dict(title='Enter starts the game', kind='fix', file='src/engine.js'), dict(title='A pause screen', kind='core', file='src/engine.js'))
        for t in self.o.open_items(): t.update(state='done')
        self.o._round_tick(); self.assertEqual(self.o.build_check_task()['build_check']['round'], 2, 'the round built is checked, at the new criteria')

    def test_the_coverage_refusal_is_asked_once_a_check_and_yields_to_a_full_round(self):
        # The Hollow Crown: a check of 25 findings; two audits in a row sent 20-odd items, were refused for the findings left over, and planned nothing.
        defects = [dict(title=f'Defect {i}: the {w} is missing', where='index.html', steps='play', severity='medium') for i, w in enumerate(('pause', 'map', 'credits', 'save', 'story'), 1)]
        check = self.failing_check_with(defects)
        first = dict(id='audit-1', kind='audit', cancel=False, critique_pushed=True); second = dict(id='audit-2', kind='audit', cancel=False, critique_pushed=True)
        item = lambda n, title: dict(title=title, kind='core', owner='Linus', file='src/engine.js', build=BUILD)
        with self.assertRaisesRegex(ValueError, 'leaves [45] finding'): self.o.plan_items('Theo', first, [item(1, 'The pause screen')])
        self.assertEqual(self.o.project['content_plan']['findings_asked'], check and self.o.project['content_plan']['checks'][-1]['time'])
        self.assertIn('Planned 1 content item', self.o.plan_items('Theo', second, [item(1, 'The pause screen')]), 'asked once a check, not once a run')
        for t in self.o.open_items(): t.update(state='cancelled')
        self.o.project['content_plan'].pop('findings_asked'); self.o.project['content_plan'].pop('planned_since_check', None)
        most = self.o.level()['most']; full = [dict(title=f'Core change {i}', kind='core', owner='Linus', file='src/engine.js', build=BUILD) for i in range(most)]
        self.assertIn(f'Planned {most} content item', self.o.plan_items('Theo', dict(id='audit-3', kind='audit', cancel=False, critique_pushed=True), full), 'a full round yields nothing to coverage')

    def test_a_clean_check_that_found_things_thin_gets_one_round_of_improvement_before_the_final(self):
        self.clean_check_with([dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        self.assertIsNone(self.o.final_task(), 'clean, but the product can be better: Theo plans a round first')
        steps = self.o._plan_steps([], [])
        self.assertIn('THE CHECK OF THE WHOLE BUILD WAS CLEAN (Riley, round 1)', steps); self.assertIn('- Thin: Stage length (measured: 30 s per stage; expected: 60 to 75 s of authored waves)', steps)
        self.plan(dict(title='Longer stage one', kind='core', file='src/engine.js'))
        [longer] = self.o.open_items(); longer.update(state='done'); self.o._round_tick()
        second = self.o.build_check_task(); self.assertEqual(second['build_check']['round'], 2)
        run, tools = self.check_run(second)
        tools['finish_check']([dict(n=1, status='works', observed='Three stages finished in 205 s')], [dict(id=longer['id'], status='as written', observed='Stage one lasted 68 s with 31 enemies')])
        self.o._complete(self.o.agents['Riley'], run, 'Clean, nothing thin.'); self.o._round_tick()
        self.assertEqual(self.o.final_task()['checked_build']['round'], 2)

    def test_an_empty_plan_is_not_an_answer_to_a_clean_check_that_found_something_while_a_round_is_left(self):
        self.clean_check_with([dict(what='Music', measured='one tune', expected='a tune per stage')])
        with self.assertRaisesRegex(ValueError, 'it found 1 point\\(s\\) that make the product better: Thin: Music'): self.o.plan_items('Theo', self.theo, [])
        self.assertIsNone(self.o.final_task())
        record = self.o.project['content_plan']; record['extra_rounds'] = 1 - content_plan.MAX_ROUNDS      # no round left: the build goes out with the point as a limit
        self.o._round_tick()
        self.assertEqual(self.o.final_task()['checked_build']['round'], 1); self.assertIn('Thin: Music', ' '.join(self.o.final_task()['review']['limits']))

    def test_every_check_reports_what_an_expert_would_test_and_a_failing_one_is_work_for_the_team(self):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        run, tools = self.check_run(check)
        line = [dict(n=1, status='works', observed='Three stages finished with ?god=1 in 95 s')]; item = [dict(id=drone['id'], status='as written', observed='Seen at 6 s on a sine path; fired twice')]
        with self.assertRaisesRegex(ValueError, 'expert needs at least 3 tests of whether the product does what it is FOR'): tools['finish_check'](line, item, [], [], [])
        with self.assertRaisesRegex(ValueError, 'expert needs at least 3 tests'): tools['finish_check'](line, item, [], [], EXPERT[:2] + [dict(test='Bosses differ', status='works', observed='yes')])
        tools['finish_check'](line, item, [], [], EXPERT[:2] + [dict(test='The game can be won without the invulnerable switch', status='fails', observed='Five runs with the play action all ended at the first boss with 0 lives')])
        self.o._complete(self.o.agents['Riley'], run, 'Not winnable.')
        [record] = self.o.project['content_plan']['checks']
        self.assertFalse(record['clean'], 'every line works, and a player cannot win: not a pass')
        self.assertIn("- An expert's test fails: The game can be won without the invulnerable switch. Observed: Five runs", '\n'.join(content_plan.findings_lines(record, for_plan=True)))

    def test_expert_tests_are_distinct_and_two_must_have_been_seen_working(self):
        report = lambda tests: content_plan.check_report([dict(n=1, status='works', observed='Three stages finished in 95 s')], [], [], [], [], ['Three stages'], expert=tests)
        with self.assertRaisesRegex(ValueError, 'expert needs at least 3 tests'): report([EXPERT[0]] * 3)
        unknown = [EXPERT[0]] + [dict(e, status='not observed') for e in EXPERT[1:]]
        self.assertFalse(content_plan.check_clean(report(unknown)), 'one seen working and two unknown is not a pass'); self.assertTrue(content_plan.check_clean(report(EXPERT)))

    def test_only_an_actual_change_counts_as_progress_before_a_blocked_report(self):
        self.base(); self.plan({}); [drone] = self.o.open_items()
        run, tools = self.tools(drone); tools['write_file']('src/content/drone.js', 'x'); tools['write_file']('src/content/drone.js', 'x')
        self.assertEqual(run['changed_files'], ['src/content/drone.js'])
        tools['report_progress']('Stopped for today', 'none', status='blocked', blocker='Out of turns'); self.assertNotIn('blocked_reports', drone, 'it changed the product: a stop, not a blocker')
        run, tools = self.tools(drone, 'second'); tools['read_file']('src/content/drone.js')
        with self.assertRaises(ValueError): tools['edit_file']('src/content/missing.js', pattern='a', replacement='b')   # a refused edit changes nothing
        self.assertFalse(run.get('changed_files'))
        tools['report_progress']('Nothing done', 'none', status='blocked', blocker='No parser'); self.assertEqual(drone['blocked_reports']['count'], 1)

    def test_an_item_that_exists_to_prove_something_is_not_planned(self):
        self.base()
        said = self.plan(dict(title='Default itinerary whole-run reachability', kind='core', file='src/engine.js'), dict(title='Independent scoring controls', file='tests/controls.js'),
                         dict(title='Regression tests for the stage flow', file='tests/flow.js'))
        self.assertEqual([t['title'] for t in self.o.open_items()], ['Regression tests for the stage flow'], 'a test suite is product work')
        self.assertIn('“Default itinerary whole-run reachability”: it reads as proving, verifying or re-testing something', said); self.assertIn('“Independent scoring controls”: it reads as proving', said)
        [suite] = self.o.open_items(); suite['state'] = 'backlog'
        with self.assertRaisesRegex(ValueError, 'An item is one sitting of work and is not cut into steps'): self.o.manage_delivery_task('Theo', suite['id'], 'narrow', 'Too big', step='Write the first test of the stage flow and run it.')

    def test_a_clean_check_with_nothing_to_improve_goes_straight_to_the_customer(self):
        self.clean_check_with([]); self.assertEqual(self.o.final_task()['checked_build']['round'], 1)

    def test_in_a_full_room_the_specialists_are_heard_after_every_clean_check(self):
        qa = self.o.workspace / '.qa'; qa.mkdir(exist_ok=True); (qa / 'check-run-0.png').write_text('frame 0'); (qa / 'check-run-1.png').write_text('frame 1')
        self.o.project['level'] = 'full'
        global EXPERT; standard = EXPERT; self.addCleanup(lambda: globals().__setitem__('EXPERT', standard))
        EXPERT = standard + [dict(test='The charged shot does more damage than three normal shots', status='works', observed='Charged 8 against 3 x 1 on the same drone'),
                             dict(test='Score is kept across stages', status='works', observed='6200 at the end of stage 1 and still 6200 at the start of stage 2')]
        self.clean_check_with([]); self.assertIsNone(self.o.final_task(), 'a round is left: Theo hears the specialists first')
        steps = self.o._plan_steps([], [])
        self.assertIn('THE CHECK OF THE WHOLE BUILD WAS CLEAN (Riley, round 1) and found nothing thin or wrong', steps)
        self.assertIn('hear the specialists on this build, each once, with consult_specialist: Ada on how it looks, moves and sounds', steps)
        self.assertIn('run-output/check-1/shot-1.png, run-output/check-1/shot-2.png', steps); self.assertEqual(self.o.path('run-output/check-1/shot-2.png').read_text(), 'frame 1')
        with self.assertRaisesRegex(ValueError, 'This is a Full room: the product goes to the customer after at least 3 checked rounds of work, and 1 are checked'): self.o.plan_items('Theo', self.theo, [])
        record = self.o.project['content_plan']; record['checks'] += [dict(record['checks'][-1], round=2), dict(record['checks'][-1], round=3)]
        self.assertIn('goes to the customer as the final', self.o.plan_items('Theo', self.theo, [])); self.o._round_tick()
        self.assertEqual(self.o.final_task()['checked_build']['round'], 3)

    def test_a_round_planned_after_a_check_without_hearing_the_specialists_is_asked_for_them_once(self):
        self.clean_check_with([dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        fresh = dict(id='plan-2', kind='audit', cancel=False); longer = dict(title='Longer stage one', kind='core', file='src/engine.js', owner='Linus', build=BUILD)
        with self.assertRaisesRegex(ValueError, 'No specialist has been heard since the check of round 1'): self.o.plan_items('Theo', fresh, [longer])
        self.assertEqual(self.o.open_items(), []); self.assertIn('Planned 1 content item', self.o.plan_items('Theo', fresh, [longer]), 'asked once: Theo decides')
        self.o.runs['said'] = dict(id='said', kind='consultation', agent='Ada', status='completed', created=now())
        self.assertIn('Planned 1 content item', self.o.plan_items('Theo', dict(id='plan-3', kind='audit', cancel=False), [dict(title='Miner', kind='enemy', owner='Linus', file='src/content/miner.js', build=BUILD)]), 'heard: no reminder')

    def test_a_plan_that_leaves_a_defect_of_the_last_check_without_an_item_is_asked_for_it_once(self):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]; run, tools = self.check_run(check)
        tools['finish_check']([dict(n=1, status='fails', observed='Stage two never starts: the campaign lists one stage of the three registered')],
                              [dict(id=drone['id'], status='missing', observed='Registered, and absent from the list of what the default run uses')],
                              [dict(title='Artillery never scheduled in the default campaign', where='campaign', steps='play stage one to the end', severity='medium')])
        self.o._complete(self.o.agents['Riley'], run, 'Not clean.')
        fresh = dict(id='plan-2', kind='audit', cancel=False, critique_pushed=True); miner = dict(MINER, kind='enemy', owner='Linus', build=BUILD.replace('drone', 'miner'))
        with self.assertRaisesRegex(ValueError, r'leaves 2 finding\(s\) of the last check without an item: defect, Artillery never scheduled in the default campaign \| not in the default run, #\d+ Drone'):
            self.o.plan_items('Theo', fresh, [miner])
        self.assertEqual(self.o.open_items(), []); self.assertIn('Planned 1 content item', self.o.plan_items('Theo', fresh, [miner]), 'asked once')
        covered = dict(title='Schedule artillery and the drone in the campaign', kind='core', owner='Mara', file='src/engine.js',
                       build='The default campaign schedules the artillery in stage two at 40 s and the drone in stage one at 6 s; 2 more units in the used list. Check: both appear in the default run.')
        self.assertEqual(content_plan.uncovered_findings(self.o.project['content_plan']['checks'][-1], {drone['id']: 'Drone'}, [covered]), [])

    def test_a_round_that_is_due_and_was_not_planned_is_asked_for_again(self):
        started = []; self.o._start = lambda agent, prompt, kind, *a, **k: started.append((agent['name'], kind, prompt)) or dict(id='r'); self.o._capacity_waited = lambda quiet: False
        self.clean_check_with([dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        self.o.audit_board(); self.assertEqual(len(started), 1, 'the check closed: Theo plans')
        self.o.runs['a1'] = dict(id='a1', agent='Theo', kind='audit', status='completed', created=now(), finished=now())   # he ended it to wait for an answer that had arrived
        self.assertTrue(self.o.planning_due()); self.o.audit_board(); self.assertEqual(len(started), 1, 'not at once')
        self.o.runs['a1']['finished'] = '2026-12-13T10:00:00+00:00'; self.o.audit_board()
        self.assertEqual(len(started), 2); self.assertIn('THE ROOM IS WAITING FOR YOUR PLAN', started[-1][2]); self.assertEqual(self.o.project['content_plan']['plan_nudges'], 1)
        # After PLAN_NUDGES asks the office backs off to a quarter of an hour, and repeats the words his last plan was refused with: a room never dies silently (The Hollow Crown, 22 December).
        self.o.project['content_plan']['plan_nudges'] = content_plan.PLAN_NUDGES; self.o.runs['a1']['finished'] = now(); self.assertFalse(self.o.plan_nudge_ready(), 'not at once')
        self.o.runs['a1']['finished'] = (datetime.now(timezone.utc) - timedelta(seconds=content_plan.PLAN_NUDGE_DELAY * content_plan.PLAN_NUDGE_BACKOFF + 5)).isoformat(timespec='seconds')
        self.o.runs['a1']['trace'] = [dict(kind='tool_call', name='plan_items', tool_call_id='p', arguments={}), dict(kind='tool_result', name='plan_items', tool_call_id='p', text='ERROR: ROUND 1 IS THE VERTICAL SLICE: only repairs stood.\nValid signature: plan_items(items)\nException: ValueError')]
        self.assertTrue(self.o.plan_nudge_ready(), 'asked again after the backoff')
        self.o.audit_board(); self.assertEqual(len(started), 3); self.assertIn('YOUR LAST PLAN WAS REFUSED, in these words: “ROUND 1 IS THE VERTICAL SLICE: only repairs stood.”', started[-1][2])
        self.plan(dict(title='Longer stage one', kind='core', file='src/engine.js'))
        self.assertFalse(self.o.planning_due(), 'a round is under way'); self.assertNotIn('plan_nudges', self.o.project['content_plan'])

    def test_in_a_full_room_a_check_is_made_in_parts_each_a_fresh_run(self):
        lines = [f'The player can do thing {n} and see result {n}' for n in range(1, 13)]
        self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines, 'The base'); self.o.project['level'] = 'full'
        global EXPERT; standard = EXPERT; self.addCleanup(lambda: globals().__setitem__('EXPERT', standard))
        EXPERT = standard + [dict(test='The charged shot does more damage than three normal shots', status='works', observed='Charged 8 against 3 x 1 on the same drone'),
                             dict(test='Score is kept across stages', status='works', observed='6200 at the end of stage 1 and still 6200 at the start of stage 2')]
        base, check = self.round_done(MINER); drone, miner = [t for t in self.o.tasks if t.get('item')]
        parts = check['build_check']['parts']
        self.assertEqual([(p['lines'], p['items'], bool(p.get('expert'))) for p in parts], [([1, 2, 3, 4], [drone['id']], False), ([5, 6, 7, 8], [miner['id']], False), ([9, 10, 11, 12], [], False), ([], [], True)])
        request = self.o.check_request(check)
        self.assertIn('THIS CHECK IS MADE IN 4 RUNS', request); self.assertIn('THIS RUN IS PART 1: lines 1, 2, 3, 4 and the 1 item(s) listed below; no expert test in this run', request)
        self.assertIn('4. The player can do thing 4', request); self.assertNotIn('5. The player can do thing 5', request); self.assertNotIn('Miner', request.split('Items built since the last check')[1].split('Do this, in order')[0])
        self.assertIn('a game lost says nothing about the product if the policy did not play', request)
        entry = lambda n, status='works': dict(n=n, status=status, observed=f'Did thing {n} three times and saw result {n} each time')
        seen = lambda i: dict(id=i, status='as written', observed='Seen at 6 s on a sine path; it fired twice')
        def part(brief, items=(), **more):
            run, tools = self.check_run(check); run['id'] = f'check-run-{len([p for p in parts if p.get("done")])}'; self.o.runs[run['id']] = run
            said = tools['finish_check'](brief, list(items), **more); self.o._complete(self.o.agents['Riley'], run, 'Part reported.'); return said
        with self.assertRaisesRegex(ValueError, 'Report on every line the product must do; missing: 3'): part([entry(1), entry(2), entry(4), entry(9)], [seen(drone['id'])], expert=[])
        self.assertFalse(parts[0].get('done'), 'refused: nothing recorded'); parts[0].pop('retried', None)
        part([entry(n) for n in (1, 2, 3, 4)], [seen(drone['id'])], expert=[])
        self.assertTrue(parts[0]['done']); self.assertEqual((check['state'], check['review']['status']), ('review', 'pending'), 'the next part is a fresh run of the same check')
        self.assertTrue(any('part 1 of 4 reported (4 of 4 lines seen working). Riley goes on with part 2.' in e['text'] for e in self.o.events)); self.assertEqual(len(self.o.project['content_plan'].get('checks') or []), 0)
        self.assertIn('THIS RUN IS PART 2: lines 5, 6, 7, 8', self.o.check_request(check))
        part([entry(5), entry(6), entry(7, 'fails'), entry(8)], [seen(miner['id'])], expert=[], defects=[dict(title='Thing 7 does nothing', where='stage 2', steps='press 7', severity='medium')])
        part([entry(n) for n in (9, 10, 11, 12)], expert=[])
        self.assertIn('THIS RUN IS PART 4: no numbered line and no item', self.o.check_request(check))
        part([], thin=[dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        [made] = self.o.project['content_plan']['checks']
        self.assertEqual(([l['n'] for l in made['brief']], sum(l['ok'] for l in made['brief']), len(made['items']), len(made['defects']), len(made['thin']), len(made['expert']), made['clean'], made['uses']),
                         (list(range(1, 13)), 11, 2, 1, 1, 5, False, 4 * content_plan.CHECK_USES))
        self.plan(dict(title='Thing seven', kind='fix', file='src/engine.js')); [fix] = self.o.open_items(); fix.update(state='done'); self.o._round_tick()
        request = self.o.check_request(self.o.build_check_task())
        self.assertNotIn('5. The player can do thing 5', request, 'part 1 of the next check: lines 1 to 4, each with what the last check saw')
        self.assertIn('4. The player can do thing 4 and see result 4\n   [the check of round 1 said works: Did thing 4 three times and saw result 4 each time]', request)
        self.assertIn('that part is seen unless this round changed it', request)
        self.assertEqual(check['state'], 'done'); self.assertTrue(any('Check of round 1: 11 of 12 things the brief asks for work, 1 fail' in e['text'] for e in self.o.events))

    def test_the_parts_of_a_check_list_one_defect_a_title_at_its_worst_severity(self):
        # Lunar · art 3, 21 December: five parts, five rows "Stage audio samples indistinguishable".
        lines = [f'The player can do thing {n} and see result {n}' for n in range(1, 13)]
        self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines, 'The base'); self.o.project['level'] = 'full'
        global EXPERT; standard = EXPERT; self.addCleanup(lambda: globals().__setitem__('EXPERT', standard))
        EXPERT = standard + [dict(test='The charged shot does more damage than three normal shots', status='works', observed='Charged 8 against 3 x 1 on the same drone'),
                             dict(test='Score is kept across stages', status='works', observed='6200 at the end of stage 1 and still 6200 at the start of stage 2')]
        base, check = self.round_done(MINER); drone, miner = [t for t in self.o.tasks if t.get('item')]; parts = check['build_check']['parts']
        entry = lambda n: dict(n=n, status='works', observed=f'Did thing {n} three times and saw result {n} each time')
        seen = lambda i: dict(id=i, status='as written', observed='Seen at 6 s on a sine path; it fired twice')
        same = lambda severity: dict(title='Stage audio samples indistinguishable', where='HQ and control', steps='listen at both: one fingerprint', severity=severity)
        def part(brief, items=(), **more):
            run, tools = self.check_run(check); run['id'] = f'check-run-{len([p for p in parts if p.get("done")])}'; self.o.runs[run['id']] = run
            said = tools['finish_check'](brief, list(items), **more); self.o._complete(self.o.agents['Riley'], run, 'Part reported.'); return said
        part([entry(n) for n in (1, 2, 3, 4)], [seen(drone['id'])], expert=[], defects=[same('low')])
        part([entry(n) for n in (5, 6, 7, 8)], [seen(miner['id'])], expert=[], defects=[same('medium'), dict(title='Thing 7 hesitates', where='stage 2', steps='press 7', severity='low')])
        part([entry(n) for n in (9, 10, 11, 12)], expert=[], defects=[same('low')])
        part([], thin=[])
        [made] = self.o.project['content_plan']['checks']
        self.assertEqual([(d['title'], d['severity']) for d in made['defects']], [('Stage audio samples indistinguishable', 'medium'), ('Thing 7 hesitates', 'low')])

    def test_the_cap_on_rounds_is_100_by_default_per_room_configurable_and_may_be_none(self):
        # The owner, 22 December: a cap of eight rounds made no sense; 100 by default, any number per room, or none.
        self.assertEqual((content_plan.LEVELS['standard']['rounds'], content_plan.LEVELS['full']['rounds']), (100, 100))
        self.assertEqual(self.o.rounds_cap(), 100); self.assertIn('at most 100 round(s) of items', self.o.level_line())
        self.o.project['content_plan']['rounds'] = 100; self.o.project['content_plan']['checks'] = [dict(round=n, clean=False, brief=[], items=[], defects=[], thin=[], covered=[]) for n in range(1, 101)]
        self.assertFalse(self.o.rounds_left(), 'the cap holds')
        said = self.o.set_rounds(0); self.assertEqual((said['rounds'], said['cap']), (0, None)); self.assertTrue(self.o.rounds_left(), 'no cap: the room goes on')
        self.assertIn('no cap on rounds', self.o.level_line()); self.assertTrue(any('The cap on rounds of this room is now no cap on rounds' in e['text'] for e in self.o.events))
        self.o.set_rounds('infinite'); self.assertIsNone(self.o.rounds_cap())
        self.o.set_rounds(250); self.assertEqual(self.o.rounds_cap(), 250); self.assertTrue(self.o.rounds_left())
        self.o.set_rounds(None); self.assertEqual(self.o.rounds_cap(), 100)
        with self.assertRaisesRegex(ValueError, 'whole number'): self.o.set_rounds('eight')
        with self.assertRaisesRegex(ValueError, 'positive'): self.o.set_rounds(-1)
        import tempfile
        from theoffice.engine import Office
        with tempfile.TemporaryDirectory() as root:
            fresh = Office(root, llm=object()); fresh.new_project('Capped', brief='An original shooter with three stages.', level='full', rounds=12)
            self.assertEqual((fresh.project['rounds'], fresh.rounds_cap()), (12, 12))
            fresh.pool.shutdown(wait=True); fresh.preview_sites.shutdown()

    def test_a_line_the_last_check_could_not_observe_gets_a_run_of_its_own(self):
        # Aurora · art, 21 December: eight of fourteen lines "not observed" after eight rounds, the same lines each time, each with a fifth of a run.
        lines = [f'The player can do thing {n} and see result {n}' for n in range(1, 13)]
        self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines, 'The base'); self.o.project['level'] = 'full'
        global EXPERT; standard = EXPERT; self.addCleanup(lambda: globals().__setitem__('EXPERT', standard))
        EXPERT = standard + [dict(test='The charged shot does more damage than three normal shots', status='works', observed='Charged 8 against 3 x 1 on the same drone'),
                             dict(test='Score is kept across stages', status='works', observed='6200 at the end of stage 1 and still 6200 at the start of stage 2')]
        base, check = self.round_done(MINER); drone, miner = [t for t in self.o.tasks if t.get('item')]; parts = check['build_check']['parts']
        entry = lambda n, status='works': dict(n=n, status=status, observed=f'Did thing {n} three times and saw result {n} each time' if status == 'works' else 'The run ended before stage 5')
        seen = lambda i: dict(id=i, status='as written', observed='Seen at 6 s on a sine path; it fired twice')
        def part(brief, items=(), **more):
            run, tools = self.check_run(check); run['id'] = f'check-run-{len([p for p in parts if p.get("done")])}'; self.o.runs[run['id']] = run
            try: said = tools['finish_check'](brief, list(items), **more)
            except ValueError as refused:   # a line not observed is tried once more before the report is taken
                if 'not taken yet' not in str(refused): raise
                said = tools['finish_check'](brief, list(items), **more)
            self.o._complete(self.o.agents['Riley'], run, 'Part reported.'); return said
        part([entry(n) for n in (1, 2, 3, 4)], [seen(drone['id'])], expert=[])
        part([entry(5), entry(6), entry(7, 'not observed'), entry(8)], [seen(miner['id'])], expert=[])
        part([entry(9), entry(10), entry(11, 'not observed'), entry(12)], expert=[])
        part([], thin=[])
        [made] = self.o.project['content_plan']['checks']; self.assertEqual([l['n'] for l in made['brief'] if l['status'] == 'not observed'], [7, 11])
        self.plan(dict(title='Thing seven', kind='fix', file='src/engine.js')); [fix] = self.o.open_items(); fix.update(state='done'); self.o._round_tick()
        again = self.o.build_check_task(); parts = again['build_check']['parts']
        self.assertEqual([(p['lines'], bool(p.get('hard')), bool(p.get('expert'))) for p in parts],
                         [([7], True, False), ([11], True, False), ([1, 2, 3, 4, 5], False, False), ([6, 8, 9, 10, 12], False, False), ([], False, True)])
        self.assertEqual(sum(len(p['items']) for p in parts), 1, 'the round\'s items are shared by the ordinary parts')
        request = self.o.check_request(again)
        self.assertIn('THIS RUN IS PART 1: line 7 alone, which the last check could not observe', request); self.assertIn('play to the ending with step', request)
        self.assertIn('7. The player can do thing 7', request); self.assertNotIn('8. The player can do thing 8', request)

    def test_a_part_of_a_check_that_gives_no_report_twice_leaves_its_lines_not_observed(self):
        lines = [f'The player can do thing {n} and see result {n}' for n in range(1, 9)]
        self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines, 'The base'); self.o.project['level'] = 'full'
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]; parts = check['build_check']['parts']
        silent = lambda: self.o._complete(self.o.agents['Riley'], self.check_run(check)[0], 'Nothing reported.')
        silent(); self.assertTrue(parts[0]['retried']); self.assertFalse(parts[0].get('done')); silent(); self.assertTrue(parts[0]['done'])
        run, tools = self.check_run(check); tools['finish_check']([dict(n=n, status='works', observed=f'Did thing {n} three times and saw result {n} each time') for n in (5, 6, 7, 8)], [], expert=[])
        self.o._complete(self.o.agents['Riley'], run, 'Part 2.'); silent(); silent()
        [made] = self.o.project['content_plan']['checks']
        self.assertEqual([content_plan.line_state(l) for l in made['brief']], ['not observed'] * 4 + ['works'] * 4); self.assertEqual((made['expert'], made['clean']), ([], False), 'no expert test: not a pass')
        self.assertEqual([i['status'] for i in made['items']], ['not observed'])

    def test_a_pass_belongs_to_the_level_it_was_made_at(self):
        self.clean_check_with([dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        record = self.o.project['content_plan']; last = record['checks'][-1]
        self.assertEqual(last['level'], 'standard'); self.assertTrue(self.o.credited(last))
        self.o.configure(dict(level='full')); self.assertFalse(self.o.credited(last), 'three expert tests and two lines in three are not a pass in a full room')
        self.assertIn('WHAT THE CHECK OF THE WHOLE BUILD FOUND', self.o._plan_steps([], []), 'no longer announced as clean')
        self.o._round_tick(); self.assertEqual(self.o.build_check_task()['build_check']['round'], 2, 'the build is checked again at the level now asked for')
        self.o.configure(dict(level='prototype')); self.assertTrue(self.o.credited(last), 'a pass made at a stricter level holds')
        lines = lambda works, unseen: dict(brief=[dict(n=i, asks='x', status='works' if i <= works else 'not observed', ok=i <= works, observed='y') for i in range(1, works + unseen + 1)], defects=[], items=[], thin=[])
        full = content_plan.level('full')['seen']
        self.assertTrue(content_plan.check_clean(lines(12, 5))); self.assertFalse(content_plan.check_clean(lines(12, 5), seen=full), 'twelve lines in seventeen seen working is not a full pass')
        self.assertTrue(content_plan.check_clean(lines(15, 2), seen=full))

    def base_checked(self, status='works', defects=(), thin=(), expert=None):
        base = self.base(state='todo'); run, tools = self.tools(base); self.checked()
        tools['report_progress']('The base runs end to end', 'the content plan', status='ready'); self.o._complete(self.o.agents['Linus'], run, 'The base is built.')
        self.o._round_tick(); run, tools = self.check_run(self.o.build_check_task())
        tools['finish_check']([dict(n=1, status=status, observed='Pressed Enter on the title five times: the stage opened' if status == 'works' else 'Pressed Enter on the title five times: nothing happened')], [], list(defects), list(thin), **(dict(expert=expert) if expert else {}))
        self.o._complete(self.o.agents['Riley'], run, 'The base was used as a whole.')
        return base

    def test_the_base_is_one_sitting_and_what_it_leaves_out_is_planned_for_the_team(self):
        with self.assertRaisesRegex(ValueError, 'The base takes at most 6 acceptance criteria and this has 7'):
            self.o.create_team_task(self.theo, 'Theo', 'Base: Comet Run', 'Linus', acceptance_criteria=[f'The player can do thing {n}' for n in range(7)], independence_reason='the base')
        self.assertEqual(self.o.tasks, [], 'refused before anything is created')
        base = self.base(state='todo')
        self.assertIn('It is ONE SITTING of work, for you alone', base['context']); self.assertIn('list each in the README under "Not in the base yet"', base['context'])
        self.assertIn('The base is the central journey of the product, end to end, on a minimal case', base['acceptance_criteria'][1])
        started = []; self.o._start = lambda agent, prompt, kind, *a, **k: started.append(prompt) or dict(id='r')
        linus = self.o.agents['Linus']; ready = lambda: (linus.update(busy=False, target=None), self.o.tick())
        ready(); self.assertTrue(started and 'THIS BASE HAS ALREADY TAKEN' not in started[-1], 'the first run is not hurried')
        self.o.runs['first'] = dict(id='first', kind='task', agent='Linus', task_id=base['id'], status='completed', created=now()); base.update(state='todo'); started.clear()
        ready(); self.assertIn('THIS BASE HAS ALREADY TAKEN 1 RUN(S). A base is one sitting', started[-1]); self.assertIn('call report_progress(status="ready")', started[-1])
        self.base_checked_from(base); steps = self.o._plan_steps([], [])
        self.assertIn('What the base left out is listed in README.md under "Not in the base yet": every entry is work of this first round', steps)

    def base_checked_from(self, base):
        run, tools = self.tools(base); self.checked(); tools['report_progress']('The journey runs end to end', 'the content plan', status='ready'); self.o._complete(self.o.agents['Linus'], run, 'Built.')
        self.o._round_tick(); run, tools = self.check_run(self.o.build_check_task())
        tools['finish_check']([dict(n=1, status='works', observed='Pressed Enter on the title five times: the stage opened')]); self.o._complete(self.o.agents['Riley'], run, 'Used as a whole.')

    def test_nothing_is_planned_while_riley_checks_the_build(self):
        base = self.base(state='todo'); run, tools = self.tools(base); self.checked()
        tools['report_progress']('The base runs end to end', 'the content plan', status='ready'); self.o._complete(self.o.agents['Linus'], run, 'The base is built.')
        with self.assertRaisesRegex(ValueError, 'Riley is using the base as a whole'): self.plan({})
        self.o._round_tick()
        with self.assertRaisesRegex(ValueError, 'Riley is using the base as a whole'): self.plan({})
        self.assertEqual(self.o.open_items(), [])

    def test_no_check_opens_while_someone_is_still_writing(self):
        self.base(); self.plan({}); [drone] = self.o.open_items(); drone.update(state='done')
        self.o.runs['design'] = dict(id='design', agent='Ada', kind='task', status='running', task_id=None, created=now())   # the designer revising beside the build
        self.o._round_tick(); self.assertIsNone(self.o.build_check_task(), 'its report would be for a tree that moved')
        self.o.runs['design']['status'] = 'completed'; self.o._round_tick(); self.assertEqual(self.o.build_check_task()['build_check']['round'], 1)

    def test_nothing_is_planned_while_riley_checks_a_round(self):
        self.round_done()
        with self.assertRaisesRegex(ValueError, 'Riley is checking the whole build'): self.plan(dict(title='Miner', file='src/content/miner.js'))

    def stopped_base(self):
        self.base_checked('fails', [dict(title='The game does not start from the title', where='title', steps='open index.html and press Enter', severity='high')])
        return self.o.project['content_plan']['base_hold']

    def replay(self, status):
        self.o._round_tick(); check = self.o.build_check_task(); run, tools = self.check_run(check)
        said = dict(works='Pressed Enter on the title five times: the stage opened each time', fails='Pressed Enter on the title five times: still nothing happened')
        report = lambda: tools['finish_check']([dict(n=1, status=status, observed=said.get(status, 'The browser test could not send Enter to the title in five attempts'))],
                                               [dict(id=i, status='as written', observed='Replayed after this fix: Enter was pressed on the title five times') for i in check['build_check']['items']])
        try: report()
        except ValueError as asked:                      # "not observed" is asked for once more, then taken
            if 'not taken yet' not in str(asked): raise
            report()
        self.o._complete(self.o.agents['Riley'], run, 'Replayed.')
        return check

    def test_what_stops_the_central_journey_of_the_base_holds_the_content_until_its_fix_is_replayed(self):
        hold = self.stopped_base(); self.assertEqual((hold['state'], len(hold['findings'])), ('fixing', 2), 'the high defect and the line that fails')
        self.assertIn('THE CENTRAL JOURNEY IS STOPPED: The game does not start from the title', self.o._plan_steps([], []))
        with self.assertRaisesRegex(ValueError, r'found 2 thing\(s\) that stop the central journey: The game does not start from the title'): self.plan(MINER)
        with self.assertRaisesRegex(ValueError, 'An empty plan leaves them in the product'): self.o.plan_items('Theo', self.theo, [])
        self.plan(dict(title='Start from the title', kind='fix', file='src/engine.js')); [fix] = self.o.open_items()
        said = self.plan(MINER, dict(title='Sniper', file='src/content/sniper.js'))            # a second call does not pass the hold
        miner, sniper = [t for t in self.o.open_items() if t['id'] != fix['id']]
        self.assertEqual((miner['dependencies'], miner['item']['held']), ([fix['id']], True)); self.assertIn(f'2 item(s) wait until the fix of the base (#{fix["id"]}) is in the product and Riley has replayed it', said)
        self.assertEqual([t['id'] for t in self.o.task_for_me('Linus')], [fix['id']])
        fix.update(state='done'); self.assertEqual(self.o.task_for_me('Linus'), [], 'the fix is in and not replayed yet: the content still waits')
        self.o._round_tick(); check = self.o.build_check_task()
        self.assertEqual((check['title'], check['build_check']['round'], check['build_check']['replay']), ('Replay of the base', 0, True))
        with self.assertRaisesRegex(ValueError, 'Riley is using the base as a whole'): self.plan(dict(title='Ghost', file='src/content/ghost.js'))
        request = self.o.check_request(check); self.assertIn('THIS IS A REPLAY OF THE BASE after a fix', request)
        self.assertIn('- The game does not start from the title [title]. Steps: open index.html and press Enter', request); self.assertIn('THIS IS THE BASE: the central journey', request)
        self.replay('fails')
        self.assertEqual((hold['state'], fix['state']), ('fixing', 'todo'), 'the fix goes back once'); self.assertIn('RILEY REPLAYED THE BASE AFTER YOUR FIX AND IT STILL FAILS', fix['restart_note'])
        self.assertEqual([t['id'] for t in self.o.task_for_me('Linus')], [fix['id']])
        fix.update(state='done'); self.replay('works')
        self.assertEqual(hold['state'], 'released'); self.assertTrue(any('The central journey of the base works. 2 item(s) that waited start now.' in e['text'] for e in self.o.events))
        self.assertEqual({t['id'] for t in self.o.task_for_me('Linus')}, {miner['id'], sniper['id']})
        self.assertEqual(self.o.rounds_checked(), 0, 'replays of the base are not rounds')

    def test_a_base_still_stopped_after_two_replays_does_not_stop_the_room(self):
        hold = self.stopped_base(); self.plan(dict(title='Start from the title', kind='fix', file='src/engine.js'), MINER)
        fix, miner = sorted(self.o.open_items(), key=lambda t: t['item']['kind'] != 'fix')
        for n in range(content_plan.BASE_REPLAYS): fix.update(state='done'); self.replay('fails')
        self.assertEqual((hold['state'], hold['replays'], fix['state']), ('released', 2, 'done'))
        self.assertTrue(any('The content starts so that the room does not stop on it' in e['text'] for e in self.o.events)); self.assertEqual([t['id'] for t in self.o.task_for_me('Linus')], [miner['id']])

    def test_a_failing_replay_sends_back_the_fixes_only(self):
        # Lunar · art 3, 21 December: a failing replay reset seven finished content items to todo beside the two fixes.
        hold = self.stopped_base(); self.plan(dict(title='Start from the title', kind='fix', file='src/engine.js'), MINER)
        fix, miner = sorted(self.o.open_items(), key=lambda t: t['item']['kind'] != 'fix')
        hold['fixes'] = [fix['id'], miner['id']]; fix.update(state='done'); miner.update(state='done')
        self.replay('fails')
        self.assertEqual((hold['state'], fix['state'], miner['state']), ('fixing', 'todo', 'done'), 'the content item keeps its work')
        hold['fixes'] = [miner['id']]; fix.update(state='done')
        self.replay('fails')
        self.assertEqual((hold['state'], hold['unverified'], miner['state']), ('released', True, 'done'), 'nothing to send back: the room goes on, the finding kept')
        self.assertTrue(any('The content starts so that the room does not stop on it' in e['text'] for e in self.o.events))

    def test_a_replay_that_did_not_see_the_failed_thing_work_is_not_a_pass(self):
        hold = self.stopped_base(); self.plan(dict(title='Start from the title', kind='fix', file='src/engine.js'), MINER)
        fix, miner = sorted(self.o.open_items(), key=lambda t: t['item']['kind'] != 'fix')
        fix.update(state='done'); self.replay('not observed')
        self.assertEqual((hold['state'], hold['unverified'], len(hold['findings'])), ('released', True, 2), 'the finding is kept')
        self.assertFalse(any('The central journey of the base works' in e['text'] for e in self.o.events))
        self.assertTrue(any('It is NOT verified' in e['text'] and 'not observed' in e['text'] for e in self.o.events))
        miner.update(state='done'); self.o._round_tick(); check = self.o.build_check_task(); self.assertEqual(check['build_check']['round'], 1)
        self.assertIn('- Stopped the central journey of the base and was never seen fixed: The game does not start from the title', self.o.check_request(check))
        run, tools = self.check_run(check)
        tools['finish_check']([dict(n=1, status='works', observed='Pressed Enter on the title five times: the stage opened each time')], [dict(id=miner['id'], status='as written', observed='Seen at 9 s laying two mines on a diagonal')])
        self.o._complete(self.o.agents['Riley'], run, 'Checked.'); self.assertFalse(hold['unverified'], 'a check of a round was given it to replay first')

    def test_a_cancelled_fix_no_longer_holds_what_waited_for_it(self):
        hold = self.stopped_base(); self.plan(dict(title='Start from the title', kind='fix', file='src/engine.js'), MINER)
        fix, miner = sorted(self.o.open_items(), key=lambda t: t['item']['kind'] != 'fix')
        fix.update(state='cancelled'); self.replay('works')
        self.assertEqual((hold['state'], miner['dependencies']), ('released', [])); self.assertEqual([t['id'] for t in self.o.task_for_me('Linus')], [miner['id']])

    def test_the_customers_lines_are_not_merged_in_a_board_review(self):
        lines = [f'The player can do thing {n}' for n in range(1, 6)]
        self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines, 'The base')
        with self.assertRaisesRegex(ValueError, "The product criteria are the customer's lines: they would go from 5 to 2"):
            self.o.update_delivery_plan('Theo', 'Deliver Comet Run', ['The player can do things 1 to 3', 'The player can do things 4 and 5'], 'Round 1', decision='Merged for clarity.')
        self.assertEqual(len(self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines + ['The player can do thing 6'], 'Round 1')['acceptance_criteria']) if isinstance(self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines + ['The player can do thing 6'], 'Round 1').get('acceptance_criteria'), list) else 6, 6)
        self.assertEqual(len(self.o.project['delivery_plan']['acceptance_criteria']), 6, 'lines can be added')
        self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines[:4], 'Round 1', decision='The customer dropped thing 5 and thing 6.', with_customer=True)
        plan = self.o.project['delivery_plan']; self.assertEqual((len(plan['acceptance_criteria']), len(plan['first_criteria'])), (4, 4), 'the customer changes what they asked for')

    def test_criteria_merged_before_are_restored_when_the_next_check_opens(self):
        lines = [f'The player can do thing {n}' for n in range(1, 6)]
        self.o.update_delivery_plan('Theo', 'Deliver Comet Run', lines, 'The base')
        plan = self.o.project['delivery_plan']; plan['acceptance_criteria'] = ['The player can do things 1 to 5']   # as a room saved before the rule
        base, check = self.round_done()
        self.assertEqual(plan['acceptance_criteria'], lines); self.assertEqual(check['check_inputs']['criteria'], lines)
        self.assertTrue(any("the 5 first recorded are back in place of the 1" in e['text'] for e in self.o.events))
        self.assertIn('it works only when EVERY one of them has been seen working', self.o.check_request(check))

    def test_an_expert_test_that_fails_on_the_base_holds_the_content_too(self):
        self.base_checked('works', expert=EXPERT[:2] + [dict(test='A new game can be started from the title', status='fails', observed='Enter did nothing on the title in five attempts')])
        hold = self.o.project['content_plan']['base_hold']; self.assertEqual(hold['state'], 'fixing'); self.assertIn('A new game can be started from the title', hold['findings'][0])
        with self.assertRaisesRegex(ValueError, r'found 1 thing\(s\) that stop the central journey'): self.plan(MINER)

    def test_a_revised_base_keeps_its_contract(self):
        base = self.base(state='backlog')
        self.o.revise_delivery_task('Theo', base['id'], 'A smaller journey: the title, one stage, the ending.', ['The title starts stage one', 'Stage one ends on the ending screen'], [], 'Linus', base['version'])
        base = self.o.task(base['id'])
        self.assertEqual(base['acceptance_criteria'], ['The title starts stage one', 'Stage one ends on the ending screen'] + list(content_plan.BASE_CRITERIA)); self.assertEqual(base['context'].count('THIS TASK IS THE BASE'), 1)
        with self.assertRaisesRegex(ValueError, 'The base takes at most 6 acceptance criteria and this has 7'):
            self.o.revise_delivery_task('Theo', base['id'], 'More.', [f'Thing {n} works' for n in range(7)] + list(content_plan.BASE_CRITERIA), [], 'Linus', base['version'])

    def test_a_defect_of_the_base_that_does_not_stop_the_journey_is_fixed_beside_the_content(self):
        self.base_checked('works', [dict(title='Enter does nothing on game over with no continue left', where='game over', steps='lose every life', severity='medium')])
        self.assertNotIn('THE CENTRAL JOURNEY IS STOPPED', self.o._plan_steps([], [])); self.assertNotIn('base_hold', self.o.project['content_plan']); self.plan(MINER); [miner] = self.o.open_items(); self.assertEqual(miner['dependencies'], [])

    def test_in_a_standard_room_the_check_of_the_base_is_never_the_build_that_goes_out(self):
        self.base_checked(); record = self.o.project['content_plan']; base_check = record['checks'][0]
        self.assertEqual((base_check['round'], base_check['clean'], base_check['level']), (0, True, 'standard'))
        self.assertIn('Riley now checks the build against the whole brief', self.o.plan_items('Theo', self.theo, [])); self.o._round_tick()
        self.assertIsNone(self.o.final_task()); check = self.o.build_check_task()
        self.assertEqual(check['build_check'], dict(round=1, items=[])); self.assertNotIn('THIS IS THE BASE', self.o.check_request(check))
        check.update(state='done'); record['rounds'] = 3; record['planned_since_check'] = False; self.o.project['rounds'] = 3   # this room's cap: three rounds
        record['checks'] += [dict(base_check, round=n, clean=False) for n in (1, 2, 3)]; self.o._round_tick()
        self.assertEqual(self.o.final_task()['checked_build']['round'], 3, 'a base measured on its minimal case is not the earlier clean build a room falls back on: the last checked build is delivered with its limits, and the customer is not asked')

    def test_the_pass_of_the_base_belongs_to_the_files_it_was_given_for(self):
        base = self.base(state='todo'); run, tools = self.tools(base); self.checked()
        tools['report_progress']('The base runs end to end', 'the content plan', status='ready'); self.assertTrue(base['selfcheck']['manifest'])
        self.write('src/engine.js', 'const Game = {};\n'); self.o._complete(self.o.agents['Linus'], run, 'The base is built.')
        self.assertEqual((base['state'], base['selfcheck']['ok']), ('todo', False), 'changed after its self-check passed: reported ready again')

    def test_the_screenshots_kept_for_the_team_include_the_first_and_the_last(self):
        qa = self.o.workspace / '.qa'; qa.mkdir(exist_ok=True)
        for n in range(15): (qa / f'check-run-{n}.png').write_text(f'frame {n}')
        kept = self.o.keep_check_shots(dict(id='check-run'), 4)
        self.assertEqual(len(kept), 8); self.assertEqual([self.o.path(kept[0]).read_text(), self.o.path(kept[-1]).read_text()], ['frame 0', 'frame 14'])

    def test_a_room_has_a_level_that_sizes_rounds_plans_and_checks(self):
        self.assertEqual(self.o.project['level'], 'standard', 'a new room is standard unless asked otherwise')
        self.base(); steps = self.o._plan_steps([], [])
        self.assertNotIn('hear the specialists', steps, 'the first plan has no build to criticise'); self.assertIn('between 10 and 24 items in a round', steps)
        self.assertIn('THE LEVEL THE CUSTOMER ASKED FOR: a STANDARD product', steps); self.assertEqual((self.o.level()['rounds'], self.o.level()['improve']), (content_plan.MAX_ROUNDS, 'findings'))
        self.o.configure(dict(level='full'))
        self.assertTrue(any('This room now works at the Full level' in e['text'] for e in self.o.events))
        steps = self.o._plan_steps([], [])
        self.assertIn('a FULL product: fully featured, fully tested, polished and competitive', steps); self.assertIn('between 20 and 30 items in a round', steps)
        self.assertEqual((self.o.level()['rounds'], self.o.level()['improve'], self.o.level()['expert']), (100, 'always', 5))
        self.assertIn('THE LEVEL THE CUSTOMER ASKED FOR: a FULL product', self.o.item_context())
        self.o.configure(dict(level='prototype'))
        self.assertEqual((self.o.level()['rounds'], self.o.level()['improve'], self.o.level()['critique']), (2, 'never', False)); self.assertIn('between 4 and 10 items', self.o._plan_steps([], []))
        with self.assertRaisesRegex(ValueError, 'prototype, standard or full'): self.o.configure(dict(level='epic'))
        with self.assertRaisesRegex(ValueError, 'prototype, standard or full'): self.o.new_project('Another', brief='x', level='epic')
        del self.o.project['level']; self.assertEqual(self.o.level()['label'], 'Standard', 'a room saved before levels existed is standard')

    def test_a_prototype_goes_to_the_customer_at_its_first_clean_check_even_with_thin_points(self):
        self.o.project['level'] = 'prototype'
        self.clean_check_with([dict(what='Stage length', measured='30 s per stage', expected='60 s')])
        self.assertEqual(self.o.final_task()['checked_build']['round'], 1); self.assertIn('Thin: Stage length', ' '.join(self.o.final_task()['review']['limits']))

    def test_when_a_later_round_does_not_pass_the_last_clean_build_is_the_final(self):
        self.clean_check_with([dict(what='Stage length', measured='30 s', expected='60 s')])
        record = self.o.project['content_plan']; first = record['checks'][0]
        record['checks'] += [dict(round=n, clean=False, covered=[], criteria=first['criteria'], brief=[dict(n=1, asks='x', status='fails', ok=False, observed='The game freezes after stage 1')], items=[], defects=[], thin=[]) for n in range(2, content_plan.MAX_ROUNDS + 1)]
        record['rounds'] = content_plan.MAX_ROUNDS; self.o._round_tick()
        final = self.o.final_task()
        self.assertEqual(final['checked_build']['round'], 1); self.assertIn('A later round did not pass its check, so this is the build of round 1', final['context'])
        self.assertEqual(final['presentation']['id'], first['frozen']['id']); self.assertEqual([q for q in self.o.project.get('customer_questions', []) if q.get('candidate') is not None], [])

    def test_a_check_that_observed_little_is_not_a_pass(self):
        report = lambda *states: dict(brief=[dict(n=i, asks='x', status=s, ok=s == 'works', observed='y') for i, s in enumerate(states, 1)], defects=[], items=[], thin=[])
        self.assertTrue(content_plan.check_clean(report('works', 'works', 'not observed'))); self.assertFalse(content_plan.check_clean(report('works', 'not observed', 'not observed')))
        self.assertFalse(content_plan.check_clean(report('works', 'works', 'fails'))); self.assertTrue(content_plan.check_clean(dict(brief=[dict(n=1, asks='x', ok=True, observed='y')], defects=[])), 'a record from before the three states')

    def test_after_the_base_work_is_planned_as_items_not_as_tasks(self):
        self.base()
        for kind in ('application', 'document'):
            with self.assertRaisesRegex(ValueError, 'After the base, work on the product is planned with plan_items'):
                self.o.create_team_task(self.theo, 'Theo', 'Default itinerary whole-run reachability', 'Linus', deliverable_type=kind, acceptance_criteria=['Demonstrate one continuous run'], independence_reason='x')
        self.o.create_team_task(self.theo, 'Theo', 'Boss portraits', 'Ada', deliverable_type='design', acceptance_criteria=['Three portraits'], independence_reason='x')   # a design is still a task

    def test_an_item_reported_blocked_twice_is_not_resumed_unchanged(self):
        self.base(); self.plan({}); [drone] = self.o.open_items()
        run, tools = self.tools(drone)
        tools['report_progress']('Built the drone', 'none', status='blocked', blocker='No independent parser is installed')
        self.assertEqual(drone['blocked_reports']['count'], 1)
        run, tools = self.tools(drone, 'second-run')
        with self.assertRaisesRegex(ValueError, 'already reported blocked 1 time\\(s\\) on this brief.*that is a limit, not a blocker'): tools['report_progress']('Still no parser', 'none', status='blocked', blocker='No independent parser')
        tools['report_progress']('Still no parser', 'none', status='blocked', blocker='No independent parser')          # insisting is heard
        drone['state'] = 'backlog'
        for r in self.o.runs.values(): r['status'] = 'completed'
        with self.assertRaisesRegex(ValueError, f'#{drone["id"]} was reported blocked 2 times on its present brief, so it is not resumed as it is.*or cancel it'):
            self.o.manage_delivery_task('Theo', drone['id'], 'resume', 'Try again')
        drone['context'] += ' The parser check is replaced by the unit\'s own grammar check.'      # Theo revised what it asks
        self.assertFalse(self.o.blocked_twice(drone)); self.o.manage_delivery_task('Theo', drone['id'], 'resume', 'Revised')

    def test_a_new_project_states_its_criteria_as_outcomes_for_the_customer(self):
        import theoffice.engine as engine
        self.assertIn('one line per thing the customer brief asks for, saying what the customer can do and get', engine.KICKOFF_PLANNED)
        self.assertIn('name no tool', engine.KICKOFF_PLANNED); self.assertNotIn('something QA can observe with its tools', engine.KICKOFF_PLANNED)
        self.assertIn('Use ask_customer only for a question whose answer changes the plan', engine.KICKOFF_PLANNED); self.assertIn('The two first plans', engine.KICKOFF_PLANNED)
        record = self.o._initialization() or self.o.project.setdefault('initialization', dict(started=now()))
        self.assertIn('keep the acceptance criteria as outcomes for the customer', self.o._signoff_prompt(record)); self.assertNotIn('browser_test(origin="file")', self.o._signoff_prompt(record))

    def last_round(self):
        base, check = self.round_done(); [drone] = [t for t in self.o.tasks if t.get('item')]
        self.o.project['content_plan']['checks'] = [dict(round=n, clean=False, brief=[], items=[], defects=[], thin=[], covered=[]) for n in range(1, content_plan.MAX_ROUNDS)]
        run, tools = self.check_run(check)
        tools['finish_check']([dict(n=1, asks='An ending screen after the third boss', ok=False, observed='After the third boss the screen stays on stage 3 for 60 s')], [dict(id=drone['id'], status='as written', observed='Seen in stage 1, fires every 1.5 s')])
        self.o._complete(self.o.agents['Riley'], run, 'The ending is missing.'); self.o._round_tick()
        return check

    def test_after_the_last_round_a_build_that_is_not_clean_is_delivered_with_its_limits_and_the_customer_is_not_asked(self):
        check = self.last_round()
        self.assertEqual(check['review']['verdict'], 'incomplete')
        self.assertEqual([q for q in self.o.project.get('customer_questions', []) if q.get('candidate') is not None], [], 'no question: the customer gave their request')
        final = self.o.final_task()
        self.assertEqual((final['checked_build']['measured'], final['review']['limits']), ('accepted with limits', ['The brief asks for “An ending screen after the third boss”: fails. Observed: After the third boss the screen stays on stage 3 for 60 s']))
        self.assertEqual(self.o.final_delivery_blockers(final), []); self.assertIn('delivered as it stands', final['context'])
        self.assertTrue(any('is delivered as it stands, with what is still open told as known limits' in e['text'] for e in self.o.events))
        self.o._round_tick(); self.assertEqual(len([t for t in self.o.tasks if t.get('delivery_scope') == 'final']), 1, 'delivered once')
        self.assertEqual(self.o.delivery_state(), 'customer', 'theirs to decide: the keeper does not wake Theo')
        with self.assertRaisesRegex(ValueError, 'the team does not cancel or replace it'): self.o.manage_delivery_task('Theo', final['id'], 'cancel', 'Premature.')
        with self.assertRaisesRegex(ValueError, 'Nothing more is planned'): self.o.plan_items('Theo', dict(id='plan-late', kind='audit', cancel=False, trace=[]), [dict(title='More', kind='enemy', owner='Linus', file='src/content/more.js', build='More of it, checked by a count of 3.')])
        final['state'] = 'cancelled'; self.o._save(force=True); self.o.open_project(self.o.project['id'])   # a room saved after the final was cancelled
        self.assertNotIn('candidate', self.o.project['content_plan'], 'the delivery stands again when the room is quiet')
        with self.assertRaisesRegex(ValueError, 'Nothing more is planned'): self.o.plan_items('Theo', dict(id='plan-gap', kind='audit', cancel=False, trace=[]), [dict(title='More', kind='enemy', owner='Linus', file='src/content/more.js', build='More of it, checked by a count of 3.')])
        self.o._round_tick(); self.assertEqual(len([t for t in self.o.tasks if t.get('delivery_scope') == 'final' and t['state'] != 'cancelled']), 1, 'delivered again')

    def test_a_check_that_ends_without_a_report_is_taken_once_more_and_never_stops_the_room(self):
        base, check = self.round_done()
        run, tools = self.check_run(check)
        self.o._complete(self.o.agents['Riley'], run, 'I ran out of turns.')
        self.assertEqual((check['state'], check['review'], self.o.project['content_plan'].get('checks', [])), ('review', {'status': 'pending'}, []))
        run, tools = self.check_run(check); run['id'] = 'check-run-2'
        self.o._complete(self.o.agents['Riley'], run, 'Again nothing.')
        [record] = self.o.project['content_plan']['checks']
        self.assertEqual((check['state'], record['clean'], record['unreported'], check['review']['verdict']), ('done', False, True, 'unverified'))
        self.assertTrue(any('ended without a report' in e['text'] and 'goes on' in e['text'] for e in self.o.events))


class Tools(unittest.TestCase):
    """What a team needs to look at a product whose pages are written by a program, and to reach any part of a page."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('GraphLoom', brief='Turn files into a graph and browse it.')
        self.t = self.o.create_task('Base', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['It runs']); self.t['state'] = 'ongoing'
        self.run = dict(id='run', kind='task', status='running', task_id=self.t['id'], task_version=0, cancel=False, trace=[]); self.o.runs['run'] = self.run
        self.tools = self.o.tools_for(self.o.agents['Linus'], self.run)

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def write(self, rel, text):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)

    def test_a_program_run_keeps_the_files_asked_for_where_the_browser_can_open_them(self):
        import theoffice.programs as programs
        self.write('make.py', "import pathlib; pathlib.Path('out').mkdir(exist_ok=True); pathlib.Path('out/report.html').write_text('<h1 id=t>Report</h1>')")
        report = programs.run(self.o.workspace, dict(command='python3 make.py'), [], '', scratch=self.o.workspace / '.runs', keep_files=['out/report.html', 'out/missing.html'], keep_to=self.o.workspace / 'run-output')
        if report.get('error'): self.skipTest('no sandbox on this machine: ' + str(report['error']))
        self.assertEqual(report['kept_files'], [dict(path='out/report.html', bytes=20), dict(path='out/missing.html', error='the program did not write this file')])
        self.assertEqual(self.o.path('run-output/out/report.html').read_text(), '<h1 id=t>Report</h1>'); self.assertFalse(self.o.path('out').exists(), 'the run itself stays in its disposable copy')
        with self.assertRaisesRegex(ValueError, 'read-only'): self.tools['write_file']('run-output/out/report.html', 'edited')

    def test_the_browser_test_opens_a_named_page_with_its_query(self):
        with self.assertRaisesRegex(ValueError, 'run_program\\(save_files'): self.tools['browser_test']([dict(action='wait', ms=10)])
        self.write('index.html', '<h1>x</h1>'); self.write('notes.txt', 'x')
        with self.assertRaisesRegex(ValueError, 'Publish the product entry first'): self.tools['browser_test']([dict(action='wait', ms=10)], page='index.html?stage=2')
        self.t['program'] = dict(command='python3 make.py')
        for bad, why in (('http://elsewhere/x.html', 'is a file of this project'), ('notes.txt', 'is not an HTML file'), ('missing.html', 'is not an HTML file')):
            with self.assertRaisesRegex(ValueError, why): self.tools['browser_test']([dict(action='wait', ms=10)], page=bad)

    def test_a_page_a_program_wrote_is_opened_in_the_browser_for_a_product_that_has_no_preview(self):
        import shutil
        if not shutil.which('node'): self.skipTest('node is needed for the browser test')
        self.write('run-output/001-abc/out/report.html', '<h1 id="t">Report for the perfect subject</h1><script>document.title = new URLSearchParams(location.search).get("subject") || "none"</script>')
        self.t['program'] = dict(command='python3 make.py')                      # a program product: nothing is published as a preview
        report = json.loads(self.tools['browser_test']([dict(action='text', selector='#t', value='perfect subject'), dict(action='assert', expression='document.title', expected='human')],
                                                       page='run-output/001-abc/out/report.html?subject=human'))
        self.assertTrue(report['passed'], report)

    def test_the_tester_plays_by_looking_until_the_end(self):
        """A target moves; the play action reads the page's state at every step and holds the key that follows it, with
        real key events, until the game says it is over. A fixed key sequence cannot do this."""
        import shutil
        if not shutil.which('node'): self.skipTest('node is needed for the browser test')
        self.write('index.html', """<canvas id=c></canvas><script>
const S={x:5,target:9,hits:0,screen:'playing',downs:0};
window.__state=()=>({...S});
const held=new Set();
addEventListener('keydown',e=>{if(!held.has(e.key)){held.add(e.key);S.downs++}});addEventListener('keyup',e=>held.delete(e.key));
setInterval(()=>{if(S.screen!=='playing')return;
  if(held.has('ArrowRight'))S.x++;if(held.has('ArrowLeft'))S.x--;
  if(S.x===S.target&&held.has(' ')){S.hits++;S.target=S.hits%2?1:9;if(S.hits>=4)S.screen='ending'}},40);
</script>""")
        self.t['preview'] = 'index.html'
        policy = "(()=>{const s=window.__state();return s.x<s.target?'ArrowRight':s.x>s.target?'ArrowLeft':'Space'})()"
        report = json.loads(self.tools['browser_test']([dict(action='play', expression=policy, until="window.__state().screen==='ending'", ms=40),
                                                        dict(action='assert', expression='window.__state().hits', expected=4)]))
        self.assertTrue(report['passed'], report); play = report['steps'][0]
        self.assertTrue(play['reached']); self.assertGreater(play['steps'], 8)
        blind = json.loads(self.tools['browser_test']([dict(action='play', expression="'ArrowRight+Space'", until="window.__state().screen==='ending'", ms=40, times=40)]))
        self.assertFalse(blind['passed']); self.assertIn('The condition was still false after 40 step(s)', json.dumps(blind))

    def test_a_long_game_is_played_through_its_own_clock_in_seconds(self):
        """A game of ten minutes cannot be played in real time inside one test. With `step`, the play action holds the
        keys and advances the product by its own stepping, so the same rules run faster: here 36000 ticks, ten minutes
        at 60 ticks a second, to an ending that only correct play reaches."""
        import shutil, time
        if not shutil.which('node'): self.skipTest('node is needed for the browser test')
        self.write('index.html', """<canvas id=c></canvas><script>
const S={tick:0,y:5,gate:5,passed:0,lives:3,screen:'playing'};
const held=new Set();addEventListener('keydown',e=>held.add(e.key));addEventListener('keyup',e=>held.delete(e.key));
function update(){if(S.screen!=='playing')return;S.tick++;
  if(S.tick%30===0){if(held.has('ArrowUp'))S.y=Math.max(0,S.y-1);if(held.has('ArrowDown'))S.y=Math.min(9,S.y+1)}
  if(S.tick%300===0){if(S.y===S.gate)S.passed++;else if(--S.lives<=0)S.screen='gameover';S.gate=(S.gate*7+3)%10}
  if(S.tick>=36000&&S.screen==='playing')S.screen='ending'}
window.__state=()=>({...S});window.__step=n=>{for(let i=0;i<n;i++)update();return S.tick};   // the clock only moves when stepped
</script>""")
        self.t['preview'] = 'index.html'
        policy = "(()=>{const s=window.__state();return s.y<s.gate?'ArrowDown':s.y>s.gate?'ArrowUp':''})()"; over = "['ending','gameover'].includes(window.__state().screen)"
        started = time.time()
        report = json.loads(self.tools['browser_test']([dict(action='play', expression=policy, until=over, step='__step(30)', times=1500),
                                                        dict(action='assert', expression='[__state().screen,__state().passed,__state().lives]', expected=['ending', 120, 3])]))
        self.assertTrue(report['passed'], report); self.assertEqual(report['steps'][0]['steps'], 1200); self.assertLess(time.time() - started, 90)
        self.assertEqual((report['steps'][0].get('passive'), report['steps'][0]['keys_pressed'] > 100), (None, True))
        idle = json.loads(self.tools['browser_test']([dict(action='play', expression="''", until=over, step='__step(30)', times=1500), dict(action='assert', expression='__state().screen', expected='gameover')]))
        self.assertTrue(idle['passed'], 'the same rules: doing nothing loses'); self.assertEqual((idle['steps'][0]['keys_pressed'], idle['steps'][0]['passive']), (0, True), 'it watched: not an interaction')
        bad = json.loads(self.tools['browser_test']([dict(action='play', expression=policy, until=over, step='')]))
        self.assertFalse(bad['passed']); self.assertIn('advances the product by its own clock', json.dumps(bad))

    def test_the_base_is_never_cut_into_steps_and_theo_does_not_commission_the_final(self):
        self.o.project['content_plan'] = dict(rounds=0)
        base = self.o.create_team_task(dict(id='plan', kind='audit'), 'Theo', 'Base: GraphLoom', 'Linus', acceptance_criteria=['It runs'], independence_reason='the base')
        base['unsubmitted_stops'] = dict(count=5, causes=['turn limit'])
        self.assertFalse(self.o.needs_narrowing(base)); self.assertTrue(self.o.needs_narrowing(dict(self.t, unsubmitted_stops=dict(count=5))))
        with self.assertRaisesRegex(ValueError, 'Do not commission a final'):
            self.o.create_team_task(dict(id='plan', kind='audit'), 'Theo', 'Final', 'Linus', acceptance_criteria=['It runs'], delivery_scope='final', audience='customer')


if __name__ == '__main__': unittest.main()
