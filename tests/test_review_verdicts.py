"""What a QA verdict means: an exercised increment passes and carries what stayed unverified, "blocked" is for a
deliverable that could not be exercised, the final solution tests each gap or names it as a limit for the customer,
and a defect written as an object is kept as text instead of failing the review afterwards."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office

PASSING = dict(passed=True, errors=[], target='implementation', steps=[dict(action='click', selector='#start', passed=True),
                                                                      dict(action='assert', expression='started', expected=True, passed=True)])
LOOKED_ONLY = dict(passed=True, errors=[], target='implementation', steps=[dict(action='visible', selector='#title', passed=True)])


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Game')
        (self.o.workspace / 'index.html').write_text('<button id="start">Start</button>')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def task(self, **fields):
        t = self.o.create_task('First playable increment', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['The game starts'])
        t.update(preview='index.html', state='review', review=dict(status='running'), evidence=[dict(kind='file', path='index.html')], **fields)
        return t

    def review(self, t, checks=(PASSING,)):
        run = dict(id=f'qa{len(self.o.runs)}', agent='Riley', kind='review', task_id=t['id'], task_version=t['version'], status='running', cancel=False, trace=[],
                   source_files=self.o.review_sources(t), read_paths=[], browser_checks=[dict(c) for c in checks])
        self.o.runs[run['id']] = run
        return run, self.o.tools_for(self.o.agents['Riley'], run)

    def test_an_exercised_increment_is_a_pass_that_carries_what_stayed_unverified(self):
        t = self.task(); run, tools = self.review(t)
        said = tools['finish_review']('blocked', 'Start works. Opening the file directly was not observed.', coverage_gaps=['Direct file launch was not observed.'])
        self.assertIn('Verdict recorded: pass. Changed from blocked', said)
        self.assertEqual((run['verdict']['verdict'], run['verdict']['requested_verdict']), ('pass', 'blocked'))
        self.assertEqual(run['verdict']['coverage_gaps'], ['Direct file launch was not observed.'])
        self.o._complete(self.o.agents['Riley'], run, 'Checked the start journey.')
        self.assertEqual((t['state'], t['accepted_by']), ('done', 'team'))
        self.assertFalse([x for x in self.o.tasks if x.get('escalation_for') == t['id']])           # nothing goes to Mara
        self.assertEqual(self.o.verification_debt(), ['#1 First playable increment: Direct file launch was not observed.'])

    def test_a_pass_cannot_leave_most_of_an_increments_own_criteria_untested(self):
        criteria = ['Eight-direction movement', 'A charged shot on release', 'The boss is defeated through combat', 'Pause freezes and resumes', 'Game over restarts fresh']
        t = self.task(acceptance_criteria=criteria); run, tools = self.review(t)
        gaps = ['Movement in all eight directions is to verify.', 'The charged shot is to verify.', 'The boss fight is to verify.', 'FOLLOW-UP: three-sector progression belongs to #11.']
        with self.assertRaises(ValueError) as refused: tools['finish_review']('pass', 'It starts and fires.', coverage_gaps=gaps)
        self.assertIn('3 points unverified on a task with 5 criteria', str(refused.exception)); self.assertIn('FOLLOW-UP', str(refused.exception))
        self.assertNotIn('verdict', run)
        self.assertIn('Verdict recorded', tools['finish_review']('pass', 'Movement, the charged shot and the start were exercised.', coverage_gaps=gaps[2:]))   # one of its own left, and the follow-up
        self.assertEqual(run['verdict']['verdict'], 'pass')
        other, tools = self.review(self.task(acceptance_criteria=criteria))
        with self.assertRaises(ValueError): tools['finish_review']('pass', 'It starts.', coverage_gaps=gaps)
        self.assertIn('Verdict recorded', tools['finish_review']('pass', 'It starts; the rest could not be driven from the page.', coverage_gaps=gaps))      # refused once only
        single, tools = self.review(self.task())                                                            # one criterion: nothing to cap
        self.assertIn('Verdict recorded', tools['finish_review']('pass', 'Start works.', coverage_gaps=['Direct file launch was not observed.']))
    def test_blocked_stands_when_the_deliverable_was_not_exercised_or_a_defect_is_named(self):
        t = self.task()
        for checks in ((), (LOOKED_ONLY,), (dict(PASSING, passed=False),), (dict(PASSING, errors=['TypeError: x is undefined']),)):
            run, tools = self.review(t, checks)
            self.assertIn('Verdict recorded.', tools['finish_review']('blocked', 'Could not exercise it.', coverage_gaps=['start']))
            self.assertEqual(run['verdict']['verdict'], 'blocked')
        run, tools = self.review(t)
        tools['finish_review']('blocked', 'A defect is suspected.', defects=['The ship does not move.'])
        self.assertEqual(run['verdict']['verdict'], 'blocked')

    def test_the_final_solution_tests_each_gap_or_names_it_as_a_limit(self):
        self.o.project['delivery_plan'] = dict(acceptance_criteria=['The game starts'])
        t = self.task(delivery_scope='final', audience='customer'); run, tools = self.review(t)
        with self.assertRaises(ValueError) as refused: tools['finish_review']('blocked', 'Sound was not heard.', coverage_gaps=['Sound was not heard.'])
        self.assertIn('move it to limits', str(refused.exception))
        with self.assertRaises(ValueError) as gaps: tools['finish_review']('pass', 'Works.', coverage_gaps=['Sound was not heard.'])
        self.assertIn('limits', str(gaps.exception))
        with self.assertRaises(ValueError) as each: tools['finish_review']('pass', 'Works.', limits=['How the sound effects sound: no tool here can hear them.'])
        self.assertIn('one line for each of its 1 acceptance criteria', str(each.exception))        # one check does not pass a final
        self.assertIn('Verdict recorded.', tools['finish_review']('pass', 'Works.', limits=['How the sound effects sound: no tool here can hear them.'],
                                                                     verified=['The game starts: clicking Start hid the title and the page reported started.']))
        self.assertEqual((run['verdict']['verdict'], run['verdict']['limits']), ('pass', ['How the sound effects sound: no tool here can hear them.']))
        self.o._complete(self.o.agents['Riley'], run, 'Checked the complete journey.')
        self.assertEqual(t['review']['limits'], ['How the sound effects sound: no tool here can hear them.'])
        self.assertEqual(self.o.final_delivery_blockers(t), [])                                      # a limit is disclosed, it does not block
        again, tools = self.review(t)
        with self.assertRaises(ValueError): tools['finish_review']('blocked', 'Still unsure.', coverage_gaps=['x'])
        self.assertIn('Verdict recorded.', tools['finish_review']('blocked', 'Still unsure.', coverage_gaps=['x']))   # insisted: Mara decides
        self.assertEqual(again['verdict']['verdict'], 'blocked')

    def test_a_final_pass_cannot_be_boilerplate_hide_the_product_in_limits_or_stand_on_a_failed_check(self):
        criteria = ['The game starts', 'The score is kept', 'It pauses', 'It has sound']
        self.o.project['delivery_plan'] = dict(acceptance_criteria=list(criteria))
        t = self.task(delivery_scope='final', audience='customer'); t['acceptance_criteria'] = list(criteria); run, tools = self.review(t)
        seen = ['The game starts: clicking Start hid the title screen.', 'The score is kept: the HUD showed 30 after three hits.',
                'It pauses: pressing P froze the ship and showed the pause panel.', 'It has sound: an AudioContext was running after the first shot.']
        with self.assertRaises(ValueError) as boilerplate: tools['finish_review']('pass', 'Works.', verified=['ok', 'ok', 'ok', 'ok'])
        self.assertIn('what you observed', str(boilerplate.exception))
        with self.assertRaises(ValueError) as hidden: tools['finish_review']('pass', 'Works.', verified=seen, limits=['Score', 'Pause', 'Sound'])
        self.assertIn('3 of 4 criteria are listed as limits', str(hidden.exception))
        self.assertIn('Verdict recorded.', tools['finish_review']('pass', 'Works.', verified=seen, limits=['How the shots sound.']))
        # An increment: a check failed in this review, so Riley's "blocked" is not turned into a pass.
        inc = self.task(); run, tools = self.review(inc, (dict(PASSING, passed=False), PASSING))
        tools['finish_review']('blocked', 'Movement was not established.', coverage_gaps=['movement'])
        self.assertEqual(run['verdict']['verdict'], 'blocked')

    def test_a_module_with_nothing_runnable_is_handed_off_and_the_final_is_never_followed(self):
        entry = self.task()                                                                             # the application's entry is published by another task
        module = self.o.create_task('Theme tokens', owner='Ada', state='backlog', audience='internal', acceptance_criteria=['Tokens match the design'])
        (self.o.workspace / 'src').mkdir(); (self.o.workspace / 'src' / 'theme.js').write_text('export const ink = "#112";')
        module.update(state='ongoing', evidence=[dict(kind='file', path='src/theme.js')])
        run = dict(id='own', agent='Ada', kind='task', task_id=module['id'], task_version=module['version'], status='running', cancel=False, trace=[], submission_required=True,
                   task_submission=dict(status='ready', task_version=module['version']))
        self.o.runs['own'] = run; self.o.submission_ready = lambda t, r: True
        self.assertTrue(self.o.complete_handoff(self.o.agents['Ada'], module, run))
        self.assertEqual((module['state'], module['review']['status']), ('done', 'handoff'))            # not an independent review it could never pass
        final = self.task(delivery_scope='final', audience='customer'); (self.o.workspace / 'style.css').write_text('a{}')
        qa, _ = self.review(final); qa['created'] = '2026-01-01T00:00:00+00:00'; qa['source_files']['style.css'] = 'old'
        other = self.o.create_task('Styles', owner='Ada', state='backlog', deliverable_type='design'); other['evidence'] = [dict(kind='file', path='style.css', time='2026-06-01T00:00:00+00:00')]
        self.assertEqual(self.o.review_interrupted(final, qa), ['style.css'])                           # a teammate's write restarts the final's review

    def test_changes_requested_with_nothing_reproduced_follows_the_same_rule_as_blocked(self):
        t = self.task(); run, tools = self.review(t)                         # an increment whose checks pass
        said = tools['finish_review']('changes_requested', 'The menu report was not seen.', defects=['No defect was confirmed: my seed used another database.'])
        self.assertIn('Verdict recorded: pass', said)
        self.assertEqual((run['verdict']['verdict'], run['verdict']['defects']), ('pass', []))
        self.assertIn('No defect was confirmed: my seed used another database.', run['verdict']['coverage_gaps'])
        self.o.project['delivery_plan'] = dict(acceptance_criteria=['The game starts'])
        final = self.task(delivery_scope='final', audience='customer'); run, tools = self.review(final)
        with self.assertRaises(ValueError) as back: tools['finish_review']('changes_requested', 'Not everything was seen.', defects=['Nothing was reproduced.'])
        self.assertIn('test it now', str(back.exception))                    # sent back to test, not to Mara
        self.assertNotIn('verdict', run)

    def test_a_line_that_says_part_of_its_criterion_is_unverified_does_not_verify_it(self):
        mapped, rejected = Office.verified_criteria(['1: Enter launched the run from the title screen at file origin.',
                                                     '2: Holding Up collected the starting orb and the score showed 50; combat remains unverified.',
                                                     '3: The shield absorbed one contact; rapid fire and slow time were not tested in this review.'], 3)
        self.assertEqual(list(mapped), [1]); self.assertEqual(len(rejected), 2)

    def test_a_defect_written_as_an_object_is_kept_as_text_and_reaches_the_owner(self):
        t = self.task(); run, tools = self.review(t, (dict(PASSING, passed=False),))
        tools['finish_review']('changes_requested', 'Add then list loses the entry.',
                               defects=[dict(expected='The entry is listed.', actual='No entries yet.', reproduction=dict(step=2))], coverage_gaps='Menu mode was not tested.')
        self.assertEqual(run['verdict']['defects'], ['Expected: The entry is listed.\nActual: No entries yet.\nReproduction: {"step": 2}'])
        self.assertEqual(run['verdict']['coverage_gaps'], ['Menu mode was not tested.'])
        self.o._complete(self.o.agents['Riley'], run, 'Reproduced.')                                  # used to fail here and lose the review
        self.assertEqual(t['state'], 'todo')
        self.assertIn('Expected: The entry is listed.', t['revisions'][-1]['feedback'])

    def test_product_criteria_do_not_shrink_silently_and_the_final_follows_the_dashboard(self):
        plan = lambda criteria, decision='': self.o.update_delivery_plan('Theo', 'A game', criteria, 'Next increment', decision=decision)
        plan(['It starts', 'It keeps score', 'It has sound'])
        final = self.o.create_task('Final game', owner='Linus', state='backlog', audience='customer', delivery_scope='final',
                                   acceptance_criteria=['It starts', 'It keeps score', 'It has sound', 'No console errors'])
        with self.assertRaises(ValueError) as shrunk: plan(['It starts'])
        self.assertIn('from 3 to 1', str(shrunk.exception))
        plan(['It starts', 'It keeps the best score', 'It has sound', 'It pauses'])                    # reworded and extended
        self.assertEqual(final['acceptance_criteria'], ['It starts', 'It keeps the best score', 'It has sound', 'It pauses', 'No console errors'])
        self.assertNotIn('Final acceptance omits product criteria from the delivery dashboard.', self.o.final_delivery_blockers(final))
        plan(['It starts', 'It has sound'], decision='Scores and pause are dropped: the customer asked for a demo.')
        self.assertEqual(final['acceptance_criteria'], ['It starts', 'It has sound', 'No console errors'])

    def final(self, criteria):
        self.o.project['delivery_plan'] = dict(acceptance_criteria=list(criteria))
        t = self.task(delivery_scope='final', audience='customer'); t['acceptance_criteria'] = list(criteria)
        return t

    def done(self, run, text='Reviewed.'):
        self.o._complete(self.o.agents['Riley'], run, text); run['status'] = 'completed'

    def test_the_final_review_accumulates_across_reviews_of_an_unchanged_build(self):
        import theoffice.engine as engine
        t = self.final(['The game starts', 'It pauses', 'It keeps the best score'])
        run, tools = self.review(t)
        said = tools['finish_review']('blocked', 'Start works; pause and score not reached.', coverage_gaps=['pause', 'score'],
                                      verified=['1: clicking Start hid the title and the HUD appeared.'])
        self.assertIn('partial progress', said); self.assertEqual(run['verdict']['verdict'], 'partial')
        self.assertEqual([c['number'] for c in run['verdict']['criteria_verified']], [1])
        self.done(run)
        self.assertEqual((t['state'], t['review']['status']), ('review', 'pending'))                  # queued again, not sent to the owner
        self.assertFalse(t.get('revisions')); self.assertFalse([x for x in self.o.tasks if x.get('escalation_for') == t['id']])
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append((kind, prompt)) or {}
        self.o.injected_llm = None; self.o.tick()
        prompt = next(p for kind, p in started if kind == 'review')
        self.assertIn('VERIFIED criteria 1: do not repeat them', prompt); self.assertIn('2: It pauses | 3: It keeps the best score', prompt)
        # An earlier failed check was a script mistake: the latest passes, so "acceptance is incomplete" is not a defect.
        run, tools = self.review(t, (dict(PASSING, passed=False), PASSING))
        tools['finish_review']('changes_requested', 'Pause works.', defects=['Release acceptance is incomplete: the score was not verified.'],
                               verified=['2: pressing P froze the ship and showed the pause panel.'])
        self.assertEqual(run['verdict']['verdict'], 'partial'); self.done(run)
        self.assertEqual(sorted(self.o.final_verified(t)), [1, 2])
        for r in self.o.runs.values(): r['created'] = '2026-01-01T00:00:00+00:00'
        saved, engine.DELIVERY_EFFORT = engine.DELIVERY_EFFORT, 1
        try:
            self.assertFalse(self.o._effort_spent({}))                     # two partial reviews that made progress are not wasted effort
            self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=t['id'], status='completed', created='2026-01-01T00:00:01+00:00')
            self.assertTrue(self.o._effort_spent({}))                      # an owner run still counts
        finally: engine.DELIVERY_EFFORT = saved; del self.o.runs['owner']; self.o.project['customer_questions'] = []
        run, tools = self.review(t)
        with self.assertRaises(ValueError) as short: tools['finish_review']('pass', 'All verified.', verified=[])
        self.assertIn('verified 1, 2', str(short.exception)); self.assertIn('3: It keeps the best score', str(short.exception))
        self.assertIn('Verdict recorded.', tools['finish_review']('pass', 'All verified.', verified=['3: after a reload the best score 120 was still in the table.']))
        self.assertEqual([c['number'] for c in run['verdict']['criteria_verified']], [3])
        self.done(run)
        self.assertEqual(t['review']['status'], 'complete')
        self.assertEqual(sorted(self.o.final_verified(t)), [1, 2, 3])

    def test_a_changed_build_starts_the_final_review_again(self):
        t = self.final(['The game starts', 'It pauses'])
        run, tools = self.review(t)
        tools['finish_review']('blocked', 'Start works.', verified=['1: clicking Start hid the title and the HUD appeared.'])
        self.done(run); self.assertEqual(sorted(self.o.final_verified(t)), [1])
        (self.o.workspace / 'index.html').write_text('<button id="start">Start!</button>')          # the owner changed the build
        self.assertEqual(self.o.final_verified(t), {})
        self.assertNotIn('EARLIER REVIEWS', self.o.final_review_note(t))
        run, tools = self.review(t)
        with self.assertRaises(ValueError) as again: tools['finish_review']('pass', 'Pause works.', verified=['2: pressing P froze the ship and showed the panel.'])
        self.assertIn('Still unverified: 1: The game starts', str(again.exception))
        tools['finish_review']('blocked', 'Pause works.', verified=['2: pressing P froze the ship and showed the panel.'])
        self.done(run)
        self.assertEqual(sorted(self.o.final_verified(t)), [2])                                       # the old build's line is gone
        self.assertEqual(t['final_verification']['partial_reviews'], 1)

    def test_partial_final_reviews_are_bounded_and_a_reproduced_failure_still_goes_to_the_owner(self):
        criteria = [f'Feature {n} works as described' for n in range(1, 7)]
        t = self.final(criteria)
        for n in range(1, 5):
            run, tools = self.review(t)
            tools['finish_review']('blocked', 'Part.', verified=[f'{n}: exercised feature {n} and saw it respond correctly.'])
            self.assertEqual(run['verdict']['verdict'], 'partial'); self.done(run)
        run, tools = self.review(t)
        with self.assertRaises(ValueError) as bounded: tools['finish_review']('blocked', 'Part.', verified=['5: exercised feature 5 and saw it respond correctly.'])
        self.assertIn('it is not blocked', str(bounded.exception))                                   # past FINAL_PARTIAL_REVIEWS: today's rule
        run, tools = self.review(t, (PASSING, dict(PASSING, passed=False)))                           # the review ends on a failing check
        tools['finish_review']('changes_requested', 'Feature 6 fails.', defects=['Clicking Start does nothing on the second run.'],
                               verified=['5: exercised feature 5 and saw it respond correctly.'])
        self.assertEqual(run['verdict']['verdict'], 'changes_requested'); self.done(run)
        self.assertEqual(t['state'], 'todo')
        self.assertEqual(t['final_verification']['partial_reviews'], 0)

    def test_the_final_review_is_given_the_debt_of_the_increments(self):
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append((a['name'], kind, prompt)) or {}
        done = self.task(); done.update(state='done', accepted_by='team', review=dict(status='complete', verdict='pass', coverage_gaps=['Pause was not exercised.']))
        final = self.o.create_task('Final game', owner='Linus', state='backlog', audience='customer', acceptance_criteria=['The game starts'], delivery_scope='final')
        final.update(preview='index.html', state='review', review=dict(status='pending'))
        self.o.injected_llm = None; self.o.tick()
        prompt = next(p for name, kind, p in started if kind == 'review')
        self.assertIn('VERIFICATION DEBT', prompt); self.assertIn('Pause was not exercised.', prompt)


if __name__ == '__main__':
    unittest.main()
