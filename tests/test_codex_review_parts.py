"""Exercise split checks through the scheduler as well as direct reporting, without inference."""
import copy
import unittest
import test_content_plan as fixtures


class SplitChecks(unittest.TestCase):
    def setUp(self):
        self.c = fixtures.Room()
        self.c.setUp()
        self.addCleanup(self.c.tearDown)
        self.o = self.c.o
        self.lines = [f'The player can complete task {i} and see result {i}' for i in range(1,18)]
        self.o.update_delivery_plan('Theo','Deliver Comet Run',self.lines,'The base')
        self.o.project['level'] = 'full'
        self.base, self.t = self.c.round_done(fixtures.MINER)
        self.starts = []
        self.o._start = lambda a, prompt, kind, *args, **kw: self.starts.append((a['name'], kind)) or dict(id='stub')
        self.o._capacity_waited = lambda quiet: False
        self.called = 0

    def next(self):
        self.o.agents['Riley'].update(target=None, busy=False, visit=None)
        before = len(self.starts)
        self.o.tick()
        self.assertIn(('Riley','review'), self.starts[before:])
        return self.o.check_part(self.t)[0]

    def submit(self, silent=False, defects=(), broken=False):
        self.called += 1
        run, tools = self.c.check_run(self.t)
        run['id'] = f'check-{self.called}'
        self.o.runs[run['id']] = run
        if broken:
            for row in run['trace']:
                if row['kind']=='tool_result':
                    row['text']='{"passed": false,"steps":[{"passed": false}]}'
        if not silent:
            index, part = self.o.check_part(self.t)
            brief = [dict(n=n,status='works',observed=f'Pressed the control and saw item {n} update') for n in part['lines']]
            items = [dict(id=k,status='as written',observed='Encountered at 5s and fired twice.') for k in part['items']]
            extra = [dict(test='The last stage has working credits',status='works',observed='The credits followed the stage three results.'),
                     dict(test='The score carries over from the previous mission',status='works',observed='6200 after stage one, 6200 on opening stage two.')]
            tools['finish_check'](brief,items,defects=list(defects),expert=fixtures.EXPERT+extra if part.get('expert') else [])
        self.o._complete(self.o.agents['Riley'],run,'Done.')

    def test_part_one_allows_only_one_retry_through_tick(self):
        indices = []
        for i in range(4):
            indices.append(self.next())
            self.submit(silent=True)
        self.assertEqual(indices,[0,0,1,1])

    def test_a_later_high_finding_is_preserved_in_either_order(self):
        original = dict(title='Results after the boss',where='Credits',steps='Open the results',severity='low')
        self.submit(defects=[original])
        self.submit()
        self.submit()
        self.submit()
        self.submit(defects=[dict(original, severity='high')])
        report = self.o.project['content_plan']['checks'][-1]
        self.assertFalse(report['clean'])
        self.assertIn('high', [row['severity'] for row in report['defects']])

    def test_all_failed_attempts_cannot_supply_a_positive_expert_review(self):
        for i in range(4): self.submit()
        with self.assertRaisesRegex(ValueError,'used the product 0 time'):
            self.submit(broken=True)

    def test_new_requirement_and_source_restart_the_parts(self):
        self.submit()
        self.submit()
        before = copy.deepcopy(self.t['check_inputs'])
        self.c.write('change.js','// Changed between the second and third reviews')
        self.o.update_delivery_plan('Theo','Deliver Comet Run',self.lines+['Resume the game on the next visit.'],'Play it again')
        self.assertEqual(self.next(),0)
        self.assertNotEqual(before['digest'],self.t['check_inputs']['digest'])
        self.assertFalse(any(p.get('done') for p in self.t['build_check']['parts']))
        for i in range(5): self.submit()
        [check] = self.o.project['content_plan']['checks']
        self.assertTrue(check['clean'])
        self.assertEqual([x['n'] for x in check['brief']],list(range(1,19)))

    def test_whole_review_keeps_distinct_findings_and_removes_only_exact_copies(self):
        a = dict(title='Campaign ending after defeating the last boss and viewing the results in the final scene: text',where='Credits',steps='Read the results',severity='low')
        b = dict(a,title=a['title'][:-4]+'crash',where='Final stage',severity='high')
        self.submit(defects=[a])
        self.submit(defects=[a,b])
        self.submit()
        self.submit()
        self.submit()
        report = self.o.project['content_plan']['checks'][-1]
        self.assertFalse(report['clean'])
        self.assertEqual(len(report['defects']),2)
