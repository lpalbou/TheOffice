"""Theo's board review that does not finish (a failed model call, an office restart) leaves the board unreviewed: the
next pass reviews it again, a bounded number of times, instead of the room waiting forever on a review that never
happened (a Snake room sat idle for hours after Theo's review timed out)."""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import AUDIT_RETRIES, AUDIT_RETRY_DELAY

FAILURE = 'OpenAI-compatible server API error (400): the request was refused'


class Model:
    def __init__(self, fail=0):
        self.fail = fail; self.calls = 0
    def generate(self, *args, **kwargs):
        self.calls += 1
        if self.fail: self.fail -= 1; raise RuntimeError(FAILURE)
        return SimpleNamespace(content='Board in order.', tool_calls=[], finish_reason='stop', metadata={})


class AuditRetry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def office(self, model):
        self.o = Office(self.tmp.name, llm=model); self.o.new_project('Game')
        self.outcome('Build the loader')
        return self.o

    def outcome(self, title):
        """A task whose run stopped with a checkpoint for Theo to schedule: an outcome his review decides on."""
        t = self.o.create_task(title, owner='Linus', state='todo'); t.update(state='backlog', error='Checkpoint saved for Theo to schedule.')
        return t

    def audits(self):
        return sorted((r for r in self.o.runs.values() if r['kind'] == 'audit'), key=lambda r: r['created'])

    def settle(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (any(r['status'] in ('queued', 'running') for r in self.o.runs.values()) or self.o.agents['Theo']['busy']): time.sleep(.005)

    def review(self):
        """One audit pass, as the office's loop runs it, then wait for Theo's review to end."""
        before = len(self.audits()); self.o.audit_board(); self.settle()
        return self.audits()[before:]

    def test_a_failed_review_is_retried_after_the_delay_then_succeeds(self):
        self.office(Model(fail=1))
        first = self.review(); self.assertEqual([r['status'] for r in first], ['failed'])
        self.assertNotIn('delivery_audit_signature', self.o.project)   # the board is not reviewed
        self.assertEqual(self.review(), [])                              # not again at once
        self.o.project['audit_failure']['at'] -= AUDIT_RETRY_DELAY + 1
        self.assertEqual([r['status'] for r in self.review()], ['completed'])
        self.assertIn('delivery_audit_signature', self.o.project); self.assertNotIn('audit_failure', self.o.project)
        self.assertEqual(self.review(), [])                              # reviewed: nothing to do until the board changes

    def test_a_review_that_keeps_failing_stops_until_the_board_changes(self):
        self.office(Model(fail=10))
        statuses = []
        for _ in range(AUDIT_RETRIES + 2):
            statuses += [r['status'] for r in self.review()]
            if 'audit_failure' in self.o.project: self.o.project['audit_failure']['at'] -= AUDIT_RETRY_DELAY + 1
        self.assertEqual(statuses, ['failed'] * (AUDIT_RETRIES + 1))
        self.assertEqual(self.o.project['audit_failure']['count'], AUDIT_RETRIES + 1)
        self.outcome('Add sound effects')   # the board changes
        self.assertEqual([r['status'] for r in self.review()], ['failed'])

    def test_a_room_loaded_after_an_unfinished_review_reviews_again(self):
        self.office(Model())
        self.assertEqual([r['status'] for r in self.review()], ['completed'])
        self.outcome('Add sound effects')
        run = self.review()[0]; self.assertEqual(run['status'], 'completed')
        run.update(status='failed', error='openai-compatible API error: timed out')   # as saved before this fix
        self.o.project.pop('audit_failure', None); pid = self.o.project['id']; self.o._save()
        self.o.open_project(pid)
        self.assertNotIn('delivery_audit_signature', self.o.project)
        self.assertEqual(self.o.project['audit_failure']['run_id'], run['id'])
        self.o.project['audit_failure']['at'] -= AUDIT_RETRY_DELAY + 1
        self.assertEqual([r['status'] for r in self.review()], ['completed'])


if __name__ == '__main__':
    unittest.main()
