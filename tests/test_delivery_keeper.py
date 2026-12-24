"""The room never sits idle on an undelivered product: when nothing runs and nothing can start after the sign-off, the
office tells Theo why each open task cannot start; reviews that start no work are followed by the office moving the board
itself (parked work resumed, a held review queued again, the final solution commissioned), and by a question to the
customer when even that moves nothing."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.engine as engine
from theoffice.engine import Office
from theoffice.collaboration_policy import DELIVERY_REVIEWS, DELIVERY_RESUMES


class Keeper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Ledger', brief='A ledger for the terminal.')
        self.o.project['initialization'] = dict(started='t', gate_opened='t', signoff=dict(status='done'))
        self.o.project['delivery_plan'] = dict(acceptance_criteria=['Entries persist between runs', 'A monthly report is shown'])
        self.quiet, engine.DELIVERY_QUIET = engine.DELIVERY_QUIET, 0
        self.started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: self.started.append(dict(agent=a['name'], kind=kind, prompt=prompt, extra=extra or {})) or {}

    def tearDown(self):
        engine.DELIVERY_QUIET = self.quiet
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def done(self, title='Runnable entry', **fields):
        t = self.o.create_task(title, owner='Linus', state='backlog', audience='internal', acceptance_criteria=['It starts'])
        t.update(state='done', accepted_by='team', program=dict(command='python3 -m ledger', build_command=''), **fields)
        return t

    def tick(self, times=1):
        for _ in range(times): self.o.keep_delivering()   # with DELIVERY_QUIET at 0 the quiet clock starts and ends in one pass

    def events(self, text):
        return [e for e in self.o.events if text in e['text']]

    def test_a_finished_board_without_a_final_solution_wakes_theo_then_the_office_commissions_it(self):
        base = self.done(); self.o.project['delivery_plan']['integration_task_id'] = base['id']
        self.tick()
        self.assertEqual([(s['agent'], s['kind']) for s in self.started], [('Theo', 'audit')])
        prompt = self.started[0]['prompt']
        for part in ('DELIVERY STALLED', 'No task is open', 'No final integrated application', 'Entries persist between runs', 'delivery_scope="final"'):
            self.assertIn(part, prompt)
        self.assertTrue(self.started[0]['extra'].get('delivery_keeper'))
        self.tick(DELIVERY_REVIEWS - 1)
        self.assertEqual(len(self.started), DELIVERY_REVIEWS)
        self.assertIn('the office moves the board itself', self.started[-1]['prompt'])
        self.tick()                                                         # his reviews started no work: the office acts
        final = self.o.tasks[-1]
        self.assertEqual((final['delivery_scope'], final['owner'], final['audience'], final['state'], final['created_by']), ('final', 'Linus', 'customer', 'todo', 'office'))
        self.assertEqual(final['acceptance_criteria'], ['Entries persist between runs', 'A monthly report is shown'])
        self.assertIn('python3 -m ledger', final['context'])
        self.assertTrue(self.events('commissioned the final solution'))
        self.assertEqual(len(self.started), DELIVERY_REVIEWS)               # no third review of the same picture

    def test_parked_work_and_a_held_review_are_resumed_when_theo_starts_nothing(self):
        self.done()
        parked = self.o.create_task('Add and list', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['Add then list shows the entry'])
        parked.update(resume_required=True, submission_hold=True, error='Checkpoint saved without a ready submission; remaining acceptance work needs scheduling.')
        held = self.o.create_task('Report', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['Totals per category'])
        held.update(state='review', review=dict(status='blocked', verdict='blocked', summary='Not observed.'), team_hold='Architect follow-up required after two internal escalation attempts.')
        waiting = self.o.create_task('Export', owner='Linus', state='todo', audience='internal', dependencies=[parked['id']], acceptance_criteria=['CSV is written'])
        self.tick()
        prompt = self.started[0]['prompt']
        self.assertIn(f'#{parked["id"]} “Add and list” [backlog, Linus] cannot start', prompt); self.assertIn('checkpoint', prompt)
        self.assertIn('Team hold: Architect follow-up required', prompt)
        self.assertIn(f'Waiting for prerequisite #{parked["id"]}', prompt)
        self.tick(DELIVERY_REVIEWS)
        self.assertEqual((parked['state'], parked.get('submission_hold'), parked.get('resume_required')), ('todo', None, None))
        self.assertIn('The office resumed this task', parked['restart_note'])
        self.assertEqual((held['state'], held['review'], held.get('team_hold')), ('review', {'status': 'pending'}, None))
        self.assertEqual((waiting['state'], waiting.get('delivery_resumes')), ('todo', None))   # it waits for the task just resumed
        self.assertEqual([t.get('delivery_scope') for t in self.o.tasks].count('final'), 0)     # work is open: no final yet
        self.assertIn(parked, self.o.task_for_me('Linus'))

    def test_work_in_between_starts_the_count_again_and_a_task_is_resumed_a_bounded_number_of_times(self):
        parked = self.o.create_task('Add and list', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['x'])
        for round_ in range(DELIVERY_RESUMES):
            self.started.clear(); self.tick(DELIVERY_REVIEWS + 1)
            self.assertEqual(len(self.started), DELIVERY_REVIEWS); self.assertEqual(parked['state'], 'todo')
            self.o.runs[f'work{round_}'] = dict(id=f'work{round_}', agent='Linus', kind='task', status='failed', task_id=parked['id'])   # it ran and stopped again
            parked.update(state='backlog', resume_required=True)
        self.started.clear(); self.tick(DELIVERY_REVIEWS + 1)
        self.assertEqual((parked['state'], parked['delivery_resumes']), ('backlog', DELIVERY_RESUMES))   # not resumed a third time
        question = self.o.project['customer_questions'][-1]
        self.assertIn('cannot move this project forward', question['question']); self.assertIn('Add and list', question['question'])
        self.assertTrue(self.o.waiting_for_customer()); self.assertTrue(self.events('The team is stuck'))
        self.started.clear(); self.tick(3)
        self.assertEqual((self.started, len(self.o.project['customer_questions'])), ([], 1))   # the room waits for the answer

    def test_new_small_tasks_do_not_keep_a_blocked_task_waiting(self):
        """Theo answers each review with a new little task that runs and completes: the blocked task is still counted."""
        blocked = self.o.create_task('Add and list', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['x'])
        blocked.update(resume_required=True, error='Checkpoint saved without a ready submission.')
        for n in range(DELIVERY_REVIEWS):
            self.tick()
            extra = self.done(f'Polish {n}'); self.o.runs[f'extra{n}'] = dict(id=f'extra{n}', agent='Linus', kind='task', status='completed', task_id=extra['id'])
            self.assertEqual(blocked['state'], 'backlog')
        self.tick()
        self.assertEqual((blocked['state'], len(self.started)), ('todo', DELIVERY_REVIEWS))

    def test_a_passed_review_is_never_discarded_and_an_exhausted_recovery_is_renewed_once(self):
        final = self.o.create_task('Final', owner='Linus', state='backlog', audience='customer', acceptance_criteria=list(self.o.project['delivery_plan']['acceptance_criteria']), delivery_scope='final')
        passed = dict(status='complete', verdict='pass', source_files={})
        final.update(state='review', preview='index.html', review=dict(passed))
        spent = self.o.create_task('Report', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['x'])
        spent.update(state='review', program=dict(command='python3 -m ledger', build_command=''), review=dict(status='blocked', verdict='blocked'),
                     verification_recovery=dict(status='exhausted', epoch=0), team_hold='Three automatic verification recovery attempts exhausted.')
        self.assertEqual(self.o.delivery_state(), 'open')                       # the final waits behind open work
        self.tick(DELIVERY_REVIEWS + 1)
        self.assertIn('it passed QA and waits for the other open tasks', self.started[0]['prompt'])
        self.assertEqual(final['review'], passed)                               # its pass stands
        self.assertEqual((spent['review'], spent['recovery_epoch'], spent.get('team_hold')), ({'status': 'pending'}, 1, None))
        self.o.runs['again'] = dict(id='again', agent='Riley', kind='review', status='completed', task_id=spent['id'])
        spent.update(review=dict(status='blocked', verdict='blocked'), verification_recovery=dict(status='exhausted', epoch=1), team_hold='Exhausted again.')
        self.started.clear(); self.tick(DELIVERY_REVIEWS + 1)
        self.assertEqual((spent['recovery_epoch'], spent['review']['status']), (1, 'blocked'))   # not renewed a second time
        self.assertTrue(self.o.waiting_for_customer()); self.assertEqual(final['review'], passed)

    def test_an_exhausted_recovery_whose_repair_run_is_used_is_renewed_without_asking_theo(self):
        spent = self.o.create_task('Final', owner='Linus', state='backlog', audience='customer', acceptance_criteria=list(self.o.project['delivery_plan']['acceptance_criteria']), delivery_scope='final')
        spent.update(state='review', program=dict(command='python3 -m ledger', build_command=''), review=dict(status='blocked', verdict='blocked'),
                     verification_recovery=dict(status='exhausted', epoch=0, repair_used=True), team_hold='Exhausted.')
        self.tick()
        self.assertEqual(self.started, [])                                      # Theo has no tool that moves it: no review is spent
        self.assertEqual((spent['review'], spent['recovery_epoch']), ({'status': 'pending'}, 1))

    def test_a_kickoff_that_stopped_is_started_again_then_the_customer_is_asked(self):
        self.o.project.pop('initialization'); self.o.tasks.clear()
        self.o.runs['k'] = dict(id='k', agent='Theo', kind='chat', status='failed', error='The model service failed.'); self.o.project['kickoff_run_id'] = 'k'
        kicked = []; self.o.kickoff = lambda automatic=False: kicked.append(automatic)
        self.tick(DELIVERY_RESUMES + 1)
        self.assertEqual(kicked, [True] * (DELIVERY_RESUMES + 1)); self.assertFalse(self.o.waiting_for_customer())
        self.tick()
        self.assertIn('planning of the project stopped', self.o.project['customer_questions'][-1]['question'])

    def test_the_customer_is_asked_about_the_blocker_not_its_dependents_and_an_answer_starts_the_count_again(self):
        blocker = self.o.create_task('Add and list', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['x'])
        blocker.update(resume_required=True, delivery_resumes=DELIVERY_RESUMES)                      # the office already resumed it twice
        waiting = self.o.create_task('Export', owner='Linus', state='todo', audience='internal', dependencies=[blocker['id']], acceptance_criteria=['y'])
        self.tick(DELIVERY_REVIEWS + 1)
        question = self.o.project['customer_questions'][-1]
        self.assertIn('Add and list', question['question']); self.assertNotIn('Export', question['question'])
        self.o.project['customer_questions'][-1]['answer'] = 'Try again with a different approach'  # Theo only thanks the customer: nothing changes
        self.started.clear(); self.tick(DELIVERY_REVIEWS + 1)
        self.assertEqual(len(self.started), DELIVERY_REVIEWS)                                        # reviewed again, not idle for good
        self.assertEqual((blocker['state'], blocker['delivery_resumes']), ('todo', 1))               # and moved again with a fresh budget

    def test_what_the_customer_parked_is_left_alone_and_a_task_that_never_passes_reaches_the_customer(self):
        parked = self.o.create_task('Themes', owner='Ada', state='todo', deliverable_type='design')
        self.o.update_task(parked['id'], {'state': 'backlog'})                                       # the customer parks it
        self.assertTrue(parked.get('customer_parked'))
        self.done(); self.tick(DELIVERY_REVIEWS + 1)
        self.assertEqual(parked['state'], 'backlog'); self.assertNotIn('Themes', self.started[0]['prompt'])
        busy = self.o.create_task('Combat', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['x']); busy['state'] = 'ongoing'
        for n in range(engine.DELIVERY_EFFORT):
            self.o.runs[f'e{n}'] = dict(id=f'e{n}', agent='Linus', kind='task' if n % 2 == 0 else 'review', status='completed', task_id=busy['id'], created=f'2026-12-11T01:{n:02d}:00+00:00')
        self.o.agents['Linus']['busy'] = True                                                        # the room is never quiet
        self.o.keep_delivering()
        self.assertIn(f'has taken {engine.DELIVERY_EFFORT} work and review runs without passing QA', self.o.project['customer_questions'][-1]['question'])
        self.o.keep_delivering(); self.assertEqual(len(self.o.project['customer_questions']), 1)     # asked once for this much effort

    def test_the_short_runs_of_a_repair_loop_do_not_use_up_the_effort_a_task_is_given(self):
        """A final went through thirteen runs in eleven minutes, most of them a few turns long (blocked on a teammate's file, a
        quick review), and the customer was asked how to go on. A run counts for the share of a full run it took."""
        self.done()
        final = self.o.create_task('Final solution', owner='Linus', state='backlog', audience='internal', acceptance_criteria=['x']); final['state'] = 'ongoing'
        steps = [6, 3, 10, 4, 3, 6, 5, 2, 4, 8, 3, 4, 5]                                              # as recorded: 7.6 full runs
        for n, turns in enumerate(steps):
            self.o.runs[f's{n}'] = dict(id=f's{n}', agent='Linus', kind='task' if n % 2 == 0 else 'review', status='completed', steps=turns, task_id=final['id'], created=f'2026-12-11T02:{n:02d}:00+00:00')
        self.o.agents['Linus']['busy'] = True
        self.o.keep_delivering()
        self.assertEqual(self.o.project.get('customer_questions', []), [])
        for n in range(5):                                                                             # five more full runs reach twelve
            self.o.runs[f'f{n}'] = dict(id=f'f{n}', agent='Linus', kind='task', status='failed', steps=50, task_id=final['id'], created=f'2026-12-11T03:{n:02d}:00+00:00')
        self.o.keep_delivering()
        self.assertIn(f'has taken {engine.DELIVERY_EFFORT} work and review runs without passing QA', self.o.project['customer_questions'][-1]['question'])

    def test_it_stays_out_of_a_room_that_is_moving_waiting_or_delivered(self):
        self.done()
        self.o.project['initialization']['signoff']['status'] = 'running'; self.tick(); self.assertEqual(self.started, [])   # the sign-off comes first
        self.o.project['initialization']['signoff']['status'] = 'done'
        self.o.agents['Linus']['busy'] = True; self.tick(); self.assertEqual(self.started, [])                              # someone is working
        self.o.agents['Linus']['busy'] = False
        todo = self.o.create_task('Next piece', owner='Ada', state='todo', deliverable_type='design'); self.tick(); self.assertEqual(self.started, [])   # work can start
        todo['state'] = 'done'
        self.o.project['paused_at'] = 't'; self.tick(); self.assertEqual(self.started, [])
        self.o.project.pop('paused_at')
        final = self.o.create_task('Final', owner='Linus', state='backlog', audience='customer', acceptance_criteria=['x'], delivery_scope='final')
        final.update(state='done', accepted_by='customer'); self.tick(); self.assertEqual(self.started, [])                  # delivered
        final.update(state='review', preview='index.html', acceptance_criteria=list(self.o.project['delivery_plan']['acceptance_criteria']),
                     review=dict(status='complete', verdict='pass', source_files={}))
        self.assertEqual(self.o.delivery_state(), 'customer'); self.tick(); self.assertEqual(self.started, [])              # the customer decides

    def test_a_dependency_on_cancelled_work_and_a_stale_escalation_do_not_hold_the_board(self):
        gone = self.o.create_task('Probe', owner='Mara', state='backlog', deliverable_type='document')
        gone.update(state='cancelled', cancellation=dict(reason='obsolete'))
        waiting = self.o.create_task('Build', owner='Linus', state='todo', audience='internal', dependencies=[gone['id']], acceptance_criteria=['x'])
        reviewed = self.done('Menu'); reviewed.update(version=3)
        stale = self.o.create_task('Resolve verification approach for #3 (v1)', owner='Mara', state='backlog', deliverable_type='document')
        stale.update(peer_review=True, escalation_for=reviewed['id'], escalation_version=1)
        self.tick(DELIVERY_REVIEWS + 1)
        self.assertEqual((waiting['state'], waiting['dependencies']), ('todo', []))
        self.assertEqual(stale['state'], 'cancelled')
        self.assertIn(waiting, self.o.task_for_me('Linus'))


if __name__ == '__main__':
    unittest.main()
