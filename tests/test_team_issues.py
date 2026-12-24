"""Technical problems stay inside the team; the customer is told what happened, never asked to fix it."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import failure_kind, customer_issue, TECHNICAL_RECOVERY_ATTEMPTS
from theoffice.context_packets import check_context

CAPACITY = ('Context capacity check: estimated input 102108 exceeds the 101632-token input budget for this endpoint/model. '
            'Output reserve: 16384 tokens. No content was truncated.')


class Classification(unittest.TestCase):
    def test_real_failure_messages(self):
        cases = {
            CAPACITY: 'context',
            'OpenAI-compatible server API error (400): {"error": "Context size has been exceeded."}': 'context',
            '#TRUNCATION: provider reported finish_reason=length; incomplete tool calls were not executed.': 'output',
            'Incomplete model turn; its tools were not executed.': 'output',
            'Provider timed out': 'provider',
            'HTTP Error 429: Too Many Requests': 'provider',
            'Stopped by user. Completed tool actions remain saved.': None,
            'Tool is not authorized in this work phase: write_file': None,
        }
        for message, kind in cases.items():
            with self.subTest(message=message[:40]):
                self.assertEqual(failure_kind(message), kind)

    def test_capacity_errors_speak_to_the_team_not_the_customers_settings(self):
        with self.assertRaises(ValueError) as err:
            check_context(dict(estimated_input_tokens=200, input_context_tokens=100, context_tokens=1000, response_headroom_tokens=10))
        self.assertNotIn('Connections', str(err.exception))
        with self.assertRaises(ValueError) as err:
            check_context(dict(estimated_input_tokens=995, context_tokens=1000, response_headroom_tokens=10))
        self.assertNotIn('Connections', str(err.exception))


class InternalRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Room')
        self.t = self.o.create_task('Build the game', owner='Linus', state='backlog')
        self.calls = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None: self.calls.append((prompt, kind, task_id))

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def failed_retry(self, error, attempts):
        v = self.t['version']
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=self.t['id'], task_version=v, status='failed', error=error)
        self.o.runs['manager'] = dict(id='manager', agent='Theo', kind='orchestration', task_id=self.t['id'], task_version=v, status='completed', cancel=False)
        self.t['orchestration_recovery'] = dict(status='failed', reason='owner', task_version=v, attempts=attempts, decision='retry', error=error, run_id='owner')

    def test_technical_failure_of_dispatched_work_is_recovered_inside_the_team(self):
        self.failed_retry(CAPACITY, 1)
        self.o.recover_orchestration()
        self.assertEqual(len(self.calls), 1)
        prompt, kind, task_id = self.calls[0]
        self.assertEqual((kind, task_id), ('orchestration', self.t['id']))
        self.assertIn('TECHNICAL FAILURE', prompt); self.assertIn('never ask the customer', prompt)
        self.assertIn('module-scoped steps', prompt); self.assertIn('consult Mara', prompt)
        self.assertEqual(self.t['orchestration_recovery']['attempts'], 2)

    def test_internal_recovery_is_bounded(self):
        self.failed_retry(CAPACITY, TECHNICAL_RECOVERY_ATTEMPTS)
        self.o.recover_orchestration()
        self.assertEqual(self.calls, [])
        issue = customer_issue(self.t)
        self.assertIn('paused', issue['doing']); self.assertIn('saved', issue['doing'])

    def test_non_technical_failures_keep_their_existing_rule(self):
        self.failed_retry('Tool is not authorized in this work phase: write_file', 1)
        self.o.recover_orchestration()
        self.assertEqual(self.calls, [])

    def test_dispatched_work_that_ran_out_of_context_stays_on_the_bounded_path(self):
        # The office's own capacity check and the provider's wording are both context failures. Dispatched
        # work never takes the manager-resume path: each failure costs one of the bounded attempts.
        for error in (CAPACITY, 'OpenAI-compatible server API error (400): {"error": "Context size has been exceeded."}'):
            with self.subTest(error=error[:30]):
                self.calls.clear(); self.t.pop('orchestration_recovery_history', None); self.failed_retry(error, 1)
                for attempt in range(2, TECHNICAL_RECOVERY_ATTEMPTS + 1):
                    self.o.recover_orchestration()
                    rec = self.t['orchestration_recovery']
                    self.assertEqual((len(self.calls), rec['attempts']), (attempt - 1, attempt))
                    self.assertIn('TECHNICAL FAILURE', self.calls[-1][0]); self.assertNotEqual(rec.get('context_recovery_version'), 2)
                    rec.update(status='failed', decision='retry', error=error)   # the retried work fails the same way
                self.o.recover_orchestration()
                self.assertEqual(len(self.calls), TECHNICAL_RECOVERY_ATTEMPTS - 1)
                self.assertNotIn('orchestration_recovery_history', self.t)

    def test_a_manager_diagnosis_that_ran_out_of_context_resumes_once(self):
        v = self.t['version']
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=self.t['id'], task_version=v, status='failed', error='Provider timed out')
        self.o.runs['manager'] = dict(id='manager', agent='Theo', kind='orchestration', task_id=self.t['id'], task_version=v, status='failed', cancel=False, error=CAPACITY)
        self.t['orchestration_recovery'] = dict(status='failed', reason='owner', task_version=v, attempts=1, error=CAPACITY)
        self.o.recover_orchestration()
        self.assertEqual(len(self.calls), 1)
        rec = self.t['orchestration_recovery']
        self.assertEqual(rec['context_recovery_version'], 2); self.assertEqual(len(self.t['orchestration_recovery_history']), 1)
        rec.update(status='failed', error=CAPACITY)   # the resumed diagnosis runs out of context again
        self.o.recover_orchestration()
        self.assertEqual(len(self.calls), 1)

    def test_a_stopped_manager_is_not_overridden(self):
        self.failed_retry(CAPACITY, 1); self.o.runs['manager']['cancel'] = True
        self.o.recover_orchestration()
        self.assertEqual(self.calls, [])


class CustomerExplanation(unittest.TestCase):
    def test_explanations_never_hand_the_problem_to_the_customer(self):
        title = 'Build the game'
        records = [
            dict(status='failed', reason='owner', decision='retry', attempts=1, error=CAPACITY),
            dict(status='failed', reason='owner', decision='retry', attempts=3, error=CAPACITY),
            dict(status='running', reason='qa', attempts=1, error='#TRUNCATION: finish_reason=length'),
            dict(status='held', reason='dependency', attempts=1, error=''),
            dict(status='dispatched', reason='owner', decision='retry', attempts=2, error='Provider timed out'),
        ]
        for rec in records:
            issue = customer_issue(dict(title=title, orchestration_recovery=rec))
            text = issue['what'] + ' ' + issue['doing']
            with self.subTest(rec=rec['status']):
                self.assertIn(title, issue['what'])
                for leak in ('Connections', 'context preset', 'token', 'budget', 'you need', 'please', 'Please'):
                    self.assertNotIn(leak, text)
        self.assertIn('working memory', customer_issue(dict(title=title, orchestration_recovery=records[0]))['what'])
        self.assertIn('attempt 2 of 3', customer_issue(dict(title=title, orchestration_recovery=records[0]))['doing'])

    def test_snapshot_explains_each_stalled_task(self):
        with tempfile.TemporaryDirectory() as root:
            o = Office(root, llm=object()); o.new_project('Room')
            t = o.create_task('Build the game', owner='Linus', state='backlog'); t['error'] = CAPACITY
            done = o.create_task('Shipped', state='backlog'); done['state'] = 'done'; done['error'] = CAPACITY
            tasks = {x['id']: x for x in o.snapshot()['tasks']}
            self.assertIn('working memory', tasks[t['id']]['issue']['what'])
            self.assertNotIn('issue', tasks[done['id']])
            o.pool.shutdown(wait=True); o.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
