"""The quality path (quality_path.py): discovery before the proposal, a proposal both the manager and the customer's
delegate judge, a roadmap on the board before the first round, a vertical slice before breadth, and a check that
judges as a user and as an engineer. Rooms from before keep their road."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_customer_delegate as tcd
import theoffice.content_plan as content_plan
import theoffice.customer_delegate as customer_delegate
import theoffice.quality_path as quality_path
from theoffice.context_packets import status_digest
from theoffice.engine import now


class QualityRoom(tcd.Room):
    def setUp(self):
        super().setUp(); self.o.project['path'] = quality_path.PATH

    def kickoff_theo(self):
        with self.o.lock: self.o._kickoff_theo()
        return self.started[-1]['prompt']

    def discovery(self):
        return {t['discovery']: t for t in self.o.tasks if t.get('discovery')}

    # ---- discovery before the proposal ------------------------------------------------------------------------------
    def test_the_kickoff_assigns_the_discovery_and_the_first_plans_depend_on_it(self):
        self.recorded(); prompt = self.kickoff_theo()
        found = self.discovery()
        self.assertEqual({k: (t['owner'], t['output_paths'], t['review_mode'], t['deliverable_type']) for k, t in found.items()},
                         {'sota': ('Mara', [quality_path.SOTA_PATH], 'handoff', 'document'), 'tools': ('Linus', [quality_path.TOOLS_PATH, 'probes'], 'handoff', 'document'), 'design': ('Ada', [quality_path.REFERENCES_PATH], 'handoff', 'document')})
        found['tools']['output_paths'] = [quality_path.TOOLS_PATH]; quality_path.repair_discovery(self.o.tasks)
        self.assertEqual(found['tools']['output_paths'], [quality_path.TOOLS_PATH, 'probes'], 'a room saved before gets the probes folder when it is opened')
        self.assertIn('THE BAR TO BEAT', found['sota']['context']); self.assertIn('PROBES', found['tools']['context']); self.assertIn('THE DESIGN BAR', found['design']['context'])
        self.assertEqual(self.o.project['discovery'], {k: t['id'] for k, t in found.items()})
        self.assertIn(f"THE QUALITY PATH. The office has assigned the discovery: #{found['sota']['id']} (Mara, {quality_path.SOTA_PATH})", prompt)
        self.assertTrue(any('Discovery first: Mara writes the state of the art' in e['text'] for e in self.o.events))
        with self.o.lock: self.o._kickoff_theo()
        self.assertEqual(len(self.discovery()), 3, 'assigned once')
        self.o.project['initialization'] = dict(started=now())   # what the kickoff sets
        architecture = self.o.create_architecture_task('Theo', acceptance_criteria=['It plays'])
        design = self.o.create_first_design('Theo')
        ids = sorted(t['id'] for t in found.values())
        self.assertEqual((sorted(architecture['dependencies']), sorted(design['dependencies'])), (ids, ids), 'the proposal is written from the discovery')
        for t in (architecture, design):
            for p in (quality_path.SOTA_PATH, quality_path.TOOLS_PATH, quality_path.REFERENCES_PATH): self.assertIn(p, t['input_paths'])
        self.assertIn('ALTERNATIVES: two ways of building it', architecture['context']); self.assertIn('ACCEPTANCE EXAMPLES', architecture['context']); self.assertIn('DEFINITION OF DONE', architecture['context'])
        self.assertIn('the design shows the product at the design bar', design['context'])
        self.assertEqual([t['id'] for t in self.o.task_for_me('Mara')], [found['sota']['id']], 'Mara starts with the state of the art; the architecture waits for the three documents')

    def test_a_discovery_document_that_stops_is_taken_up_once_then_the_proposal_goes_on_without_it(self):
        # Before the gate nobody reviews the board: Linus reported the tools task blocked and the room stood idle with the architecture waiting for it.
        self.recorded(); self.kickoff_theo(); found = self.discovery(); self.o.project['initialization'] = record = dict(started=now())
        architecture = self.o.create_architecture_task('Theo', acceptance_criteria=['It plays']); design = self.o.create_first_design('Theo')
        tools = found['tools']; tools.update(state='backlog', resume_required=True, error='Theo must add probes/ to task output_paths', output_paths=[quality_path.TOOLS_PATH])
        self.o._initialization_tick()
        self.assertEqual((tools['state'], tools['output_paths'], tools.get('discovery_resumed')), ('todo', [quality_path.TOOLS_PATH, 'probes'], True))
        self.assertTrue(any('the office takes it up once more' in e['text'] for e in self.o.events))
        tools.update(state='backlog', resume_required=True, error='Still refused'); self.o._initialization_tick()
        self.assertEqual(tools['state'], 'cancelled'); self.assertNotIn(tools['id'], architecture['dependencies']); self.assertNotIn(tools['id'], design['dependencies'])
        self.assertTrue(any('the proposal goes on without it' in e['text'] for e in self.o.events))
        for t in (found['sota'], found['design']): t['state'] = 'done'
        self.o._initialization_tick(); self.assertTrue(record.get('discovery_closed'))
        self.assertEqual([t['id'] for t in self.o.task_for_me('Mara')], [architecture['id']], 'the architecture can start')

    def test_a_room_from_before_keeps_its_road(self):
        self.o.project.pop('path'); self.recorded(); prompt = self.kickoff_theo()
        self.assertEqual(self.discovery(), {}); self.assertNotIn('THE QUALITY PATH', prompt)
        architecture = self.o.create_architecture_task('Theo', acceptance_criteria=['It plays']); self.assertEqual(architecture['dependencies'], [])
        self.assertNotIn('ALTERNATIVES', architecture['context'])

    # ---- the proposal, judged by the customer's delegate and signed off with a roadmap --------------------------------
    def test_she_judges_the_proposal_and_the_sign_off_asks_feasibility_roadmap_and_premortem(self):
        record, design = tcd._design(self); self.o._delegate_tick(); [look] = self.hers()
        self.assertTrue(look['prompt'].startswith('THE PROPOSAL. The team proposes an architecture and a design'))
        self.assertIn(quality_path.SOTA_PATH, look['prompt']); self.assertIn('begin it with "Design:" or "Proposal:"', look['prompt'])
        tcd._look(self, look, 1)
        self.o._open_gate('The team reviewed the architecture.'); self.o._signoff_tick(record); [signoff] = self.theirs()
        self.assertIn('THE QUALITY PATH: three things before the first tasks. (a) FEASIBLE', signoff['prompt']); self.assertIn('(b) THE ROADMAP', signoff['prompt']); self.assertIn('(c) PREMORTEM', signoff['prompt'])
        signoff['status'] = 'completed'; self.o._signed_off(signoff, 'Signed.')
        self.assertTrue(any(e['text'] == quality_path.ROADMAP_MISSING for e in self.o.events), 'no roadmap recorded: said')

    def test_the_team_review_asks_a_premortem(self):
        record, design = tcd._design(self)
        architecture = self.o.task(record['architecture_task_id']); architecture.update(state='ongoing', architecture_round=dict(status='reviewing', version=architecture['version'], reviewers=['Linus'], runs={}, team_review=True, design_task_id=design['id']))
        self.assertIn('PREMORTEM, one line at the end of your answer', self.o._team_review_prompt(self.o.agents['Linus'], architecture))

    # ---- the board before the first round, the vertical slice before breadth ------------------------------------------
    def test_no_round_is_planned_before_the_roadmap_and_round_one_is_the_vertical_slice(self):
        self.recorded(); self.base()
        fresh = dict(id='plan-1', kind='audit', cancel=False, trace=[], findings_pushed=True)
        self.o.project['content_plan']['checks'] = [dict(round=content_plan.BASE_ROUND, brief=[], items=[], defects=[], thin=[], expert=[], clean=True, task_id=99, time=now())]
        steps = self.o._plan_steps([], [])
        self.assertTrue(steps.startswith(quality_path.PLAN_NO_ROADMAP)); self.assertIn('ROUND 1 IS THE VERTICAL SLICE', steps)
        with self.assertRaisesRegex(ValueError, 'has no roadmap yet'): self.plan({}, run=fresh)
        with self.assertRaisesRegex(ValueError, 'has a name and an exit criterion'): self.o.update_delivery_plan('Theo', 'A shooter', ['It plays'], 'Vertical slice', roadmap=[dict(milestone='alpha')])
        saved = self.o.update_delivery_plan('Theo', 'A shooter', ['It plays'], 'Vertical slice',
                                            roadmap=[dict(milestone='walking skeleton', exit='One stage flown end to end', items=['Base']), dict(milestone='vertical slice', exit='Stage one at the bar: art, sound, pacing', items=['Stage one art', 'Stage one music'])])
        self.assertIn('roadmap', saved['changed']); self.assertEqual(len(self.o.project['delivery_plan']['roadmap']), 2)
        steps = self.o._plan_steps([], [])
        self.assertIn('THE ROADMAP (quality path):\n- walking skeleton: exit when One stage flown end to end; items: Base\n- vertical slice: exit when Stage one at the bar', steps)
        self.assertIn('ROUND 1 IS THE VERTICAL SLICE', steps)
        self.assertIn('Roadmap (Theo): - walking skeleton: exit when One stage flown end to end', status_digest(self.o.project, self.o.tasks, self.o.agents, [], self.o.workspace))
        with self.assertRaisesRegex(ValueError, 'a round of repairs alone'): self.plan(dict(title='Repair the return', kind='fix', file='src/engine.js'), run=fresh)
        self.plan({}, dict(title='Repair the return', kind='fix', file='src/engine.js'), run=fresh); self.assertEqual(len(self.o.open_items()), 2, 'the repair rides with the slice')
        self.o.project['content_plan']['rounds'] = 1
        self.assertNotIn('ROUND 1 IS THE VERTICAL SLICE', self.o._plan_steps([], []), 'breadth after the slice')

    # ---- the check judges as a user and as an engineer -------------------------------------------------------------------
    def roadmap(self):
        self.o.update_delivery_plan('Theo', 'A shooter', ['It plays'], 'Vertical slice', roadmap=[dict(milestone='vertical slice', exit='Stage one at the bar', items=['Drone'])])

    def test_the_check_reports_a_user_session_and_engineering_rows_and_the_plan_hears_the_user(self):
        self.recorded(); self.roadmap(); check = self.round_done()
        self.assertIn('AS A USER: before any switch or scenario', self.o.check_request(check)); self.assertIn('AS AN ENGINEER', self.o.check_request(check))
        trace = []
        for n in range(content_plan.CHECK_USES):
            trace += [dict(kind='tool_call', name='browser_test', tool_call_id=f'c{n}', arguments=dict(page=f'index.html?stage={n}')), dict(kind='tool_result', name='browser_test', tool_call_id=f'c{n}', text='{"passed": true}')]
        run = dict(id='check-q', agent='Riley', kind='review', status='running', task_id=check['id'], cancel=False, created=now(), trace=trace); self.o.runs[run['id']] = run
        tools = self.o.tools_for(self.o.agents['Riley'], run)
        brief = [dict(n=1, status='works', observed='Three stages finished with ?god=1 in 95 s')]
        items = [dict(id=i, status='as written', observed='Seen working in the default run for 30 s') for i in check['build_check']['items']]
        expert = [dict(test=f'Expert {k}', status='works', observed='Measured and right') for k in range(3)]
        with self.assertRaisesRegex(ValueError, 'user needs at least 5 moments of first-time use'): tools['finish_check'](brief, items, [], [], expert)
        user = [dict(moment=f'Minute {k}', saw='The first wave came after forty seconds of empty corridor', felt='bored', severity='high' if k == 0 else 'low') for k in range(5)]
        with self.assertRaisesRegex(ValueError, 'engineering needs at least 3 rows'): tools['finish_check'](brief, items, [], [], expert, user, [])
        engineering = [dict(aspect='tests', measured='12 tests, 12 pass', verdict='sound'), dict(aspect='errors', measured='0 console errors in 3 minutes', verdict='sound'), dict(aspect='performance', measured='16.7 ms median frame with 120 actors', verdict='sound')]
        tools['finish_check'](brief, items, [], [], expert, user, engineering)
        self.o._complete(self.o.agents['Riley'], run, 'Checked.')
        last = self.o.project['content_plan']['checks'][-1]
        self.assertEqual((len(last['user']), len(last['engineering'])), (5, 3))
        lines = content_plan.findings_lines(last, for_plan=True)
        self.assertEqual([l for l in lines if 'first-time user' in l], ['- A first-time user would stop here (high): Minute 0: The first wave came after forty seconds of empty corridor; they feel bored'])

    def test_an_item_of_the_designer_carries_the_craft_of_density(self):
        self.recorded(); self.roadmap(); self.base()
        self.plan(dict(title='Opening refinery', owner='Ada', kind='core', file='src/engine.js'), dict(title='Drone', owner='Linus'))
        ada, linus = sorted(self.o.open_items(), key=lambda t: t['id'])
        self.assertIn('HOW A DRAWN OBJECT GETS ITS DENSITY', self.o.item_request(ada)); self.assertIn('at least twelve distinct shapes for an enemy', self.o.item_request(ada))
        self.assertNotIn('HOW A DRAWN OBJECT', self.o.item_request(linus))

    def test_a_room_from_before_checks_as_before(self):
        self.o.project.pop('path'); self.recorded(); check = self.round_done()
        self.assertNotIn('AS A USER', self.o.check_request(check)); self.check(check)
        self.assertEqual(self.o.project['content_plan']['checks'][-1].get('user'), [])

    # ---- the charters ---------------------------------------------------------------------------------------------------
    def test_every_role_has_a_charter(self):
        self.assertEqual(set(quality_path.CHARTERS), {'Theo', 'Mara', 'Linus', 'Ada', 'Riley'})
        self.assertIn('as the first-time user', quality_path.CHARTERS['Riley']); self.assertIn('from the customer\'s seat', quality_path.DELEGATE_CHARTER)


# The fixture is the delegate room's; its own tests run there, not again here.
for _name in dir(tcd.Room):
    if _name.startswith('test_') and _name not in QualityRoom.__dict__: setattr(QualityRoom, _name, None)


if __name__ == '__main__':
    unittest.main()
