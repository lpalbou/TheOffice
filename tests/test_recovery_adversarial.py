"""Recovery invariants across restart, cancellation, and customer ownership."""
import tempfile
import unittest

from theoffice.engine import Office
from theoffice.collaboration_policy import allowed_tools


class RecoveryAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.offices = []
        self.office = self.load()
        self.office.new_project('Adversarial recovery', 'Build a working result')
        self.office.path('index.html').write_text('<main>Result</main>')

    def tearDown(self):
        for office in self.offices:
            office.pool.shutdown()
        self.directory.cleanup()

    def load(self):
        office = Office(self.directory.name, llm=object())
        self.offices.append(office)
        return office

    def held_task(self):
        task = self.office.create_task('Result', state='backlog')
        task.update(state='review', preview='index.html', team_hold='Missing behavioral evidence')
        return task

    def test_stop_intent_survives_restart_before_provider_returns(self):
        task = self.held_task()
        self.office.runs['stopping'] = dict(id='stopping', task_id=task['id'],
            task_version=task['version'], status='running', cancel=True)
        self.office._save()
        restored = self.load()
        self.assertTrue(restored.runs['stopping']['cancel'])
        self.assertEqual(restored.runs['stopping']['status'], 'interrupted')
        restored.recover_verification()
        self.assertEqual(restored.meetings, [])

    def test_interrupted_meeting_stops_after_three_attempts_without_resetting_epoch(self):
        task = self.held_task()
        epoch = task.get('recovery_epoch', 0)
        self.office.recover_verification()
        self.assertEqual(task['verification_recovery']['attempts'], 1)
        restored = self.load()
        restored.recover_verification()
        task = restored.task(task['id'])
        self.assertEqual(task['verification_recovery']['attempts'], 2)
        self.assertEqual(task.get('recovery_epoch', 0), epoch)
        restored.meetings.clear()
        task['verification_recovery'].update(status='failed', retryable=True)
        restored._save()
        third = self.load()
        third.recover_verification()
        self.assertEqual(third.task(task['id'])['verification_recovery']['attempts'], 3)
        third.meetings.clear()
        third.task(task['id'])['verification_recovery'].update(status='failed',retryable=True)
        third._save()
        exhausted = self.load()
        exhausted.recover_verification()
        self.assertEqual(exhausted.meetings, [])
        self.assertEqual(exhausted.task(task['id'])['verification_recovery']['attempts'], 3)
        self.assertEqual(exhausted.task(task['id'])['verification_recovery']['status'], 'exhausted')

    def test_cancelled_task_rejects_inflight_recovery_and_releases_meeting(self):
        task = self.held_task()
        self.office.recover_verification()
        run = dict(cancel=False, task_id=task['id'], task_version=task['version'])
        self.office.update_task(task['id'], dict(state='cancelled', cancellation_reason='Customer changed scope'))
        with self.assertRaises(InterruptedError):
            self.office._guard(self.office.agents['Theo'], run)
        self.office.tick(.1)
        self.assertEqual(self.office.meetings, [])
        self.assertEqual(task['state'], 'cancelled')

    def test_ready_customer_decision_and_accepted_result_are_not_recovery(self):
        task = self.held_task()
        task.pop('team_hold')
        task['review'] = dict(status='complete', verdict='pass', source_files=self.office.source_manifest())
        self.assertEqual(self.office.customer_status(task)['action'], 'decide')
        self.office.recover_verification()
        self.assertEqual(self.office.meetings, [])
        task.update(state='done', accepted_by='customer')
        self.office.recover_verification()
        self.assertEqual(self.office.meetings, [])

    def test_replan_cannot_erase_cancelled_customer_design_approval(self):
        design = self.office.create_task('Choose a design', owner='Ada', state='backlog',
            deliverable_type='document', audience='customer')
        design['state'] = 'cancelled'
        task = self.office.create_task('Implement design', state='todo', dependencies=[design['id']])
        captured = []
        def start(agent, prompt, kind, task_id=None, extra=None):
            run = dict(kind=kind, task_id=task_id, task_version=task['version'], cancel=False)
            captured.append(run)
            return run
        self.office._start = start
        self.office.recover_orchestration()
        self.assertEqual(len(captured), 1)
        try:
            self.office.resolve_stall(captured[0], 'replan', 'The design was cancelled',
                'Continue with a new interpretation of the same design.')
        except ValueError:
            pass
        self.assertTrue(task['dependencies'], 'Prose cannot replace an approval checkpoint')
        self.assertFalse(all(self.office.dependency_ready(self.office.task(d)) for d in task['dependencies']))
        self.assertEqual(design['state'], 'cancelled')

    def test_stall_tools_are_exposed_only_to_manager_triage(self):
        for name in ('Theo', 'Linus', 'Ada', 'Mara', 'Riley'):
            agent = dict(name=name, tools=['project_info', 'ask_customer', 'resolve_stall'])
            for kind in ('task', 'chat', 'dm', 'meeting', 'review', 'peer_review'):
                self.assertNotIn('resolve_stall', allowed_tools(agent, {'kind': kind}))
            triage = allowed_tools(agent, {'kind': 'orchestration'})
            if name == 'Theo':
                self.assertIn('resolve_stall', triage)
            else:
                self.assertNotIn('resolve_stall', triage)
                self.assertNotIn('ask_customer', triage)

    def test_fresh_kickoff_does_not_inherit_old_terminal_diagnosis(self):
        self.office.project['delegate'] = False   # Theo's kickoff itself (see test_customer_delegate.py for the intake before it)
        self.office.project['kickoff_run_id'] = 'old'
        self.office.runs['old'] = dict(id='old', status='failed', cancel=False)
        self.office.project['orchestration_recovery'] = dict(status='held', reason='kickoff',
            kickoff_run_id='old', attempts=1, error='Old connection failure')
        def start(*args, **kwargs):
            self.office.runs['fresh'] = dict(id='fresh', status='completed', cancel=False)
            return 'fresh'
        self.office.start_chat = start
        self.assertEqual(self.office.kickoff(), 'fresh')
        recovery = self.office.project.get('orchestration_recovery') or {}
        still_current_failure = recovery.get('status') in ('held', 'failed') and recovery.get('kickoff_run_id') in (None, 'fresh')
        self.assertFalse(still_current_failure, 'A previous startup failure cannot remain authoritative after retry')
