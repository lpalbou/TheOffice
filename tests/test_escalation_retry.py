"""An escalation that stopped on the provider is tried again after a cooldown, bounded; one of Mara's own stops gets one more try."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import TECHNICAL_RECOVERY_ATTEMPTS, DIAGNOSIS_RETRY_AFTER


class Model:
    def generate(self, *a, **k): return SimpleNamespace(content='x', tool_calls=[], finish_reason='stop', metadata={})


class EscalationRetry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Model()); self.o.new_project('Game')
        self.parent = self.o.create_task('Build it', owner='Linus', state='backlog'); self.parent.update(state='review', review={'status': 'blocked'})
        self.esc = self.o.create_task('Resolve verification approach for #1', owner='Mara', state='backlog', deliverable_type='document', audience='internal')
        self.esc.update(escalation_for=self.parent['id'], escalation_version=self.parent['version'], peer_review=True)
        self.o._start = lambda *a, **k: dict(id='x', status='queued')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def failed(self, error, seconds_ago=DIAGNOSIS_RETRY_AFTER + 1):
        self.esc['state'] = 'backlog'
        finished = (datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).isoformat(timespec='seconds')
        self.o.runs[f'r{len(self.o.runs)}'] = dict(id=f'r{len(self.o.runs)}', agent='Mara', kind='peer_review', task_id=self.esc['id'], task_version=self.esc['version'], status='failed', error=error, cancel=False, finished=finished)

    def test_provider_stops_are_retried_after_a_cooldown_up_to_the_bound(self):
        self.failed('OpenAI-compatible server API error (401): Missing or invalid AIRelays bearer token.', seconds_ago=5)
        self.o.recover_reviews(); self.assertEqual(self.esc['state'], 'backlog')       # too soon
        for n in range(1, TECHNICAL_RECOVERY_ATTEMPTS + 1):
            self.failed('OpenAI-compatible server API error (502): Claude called a tool AIRelays did not define (`read_file`)')
            self.o.recover_reviews()
            self.assertEqual((self.esc['state'], self.esc['escalation_retries']), ('todo', n) if n <= TECHNICAL_RECOVERY_ATTEMPTS else ('backlog', n - 1))
            if n == TECHNICAL_RECOVERY_ATTEMPTS: break
        self.failed('OpenAI-compatible server API error (502): again'); self.o.recover_reviews()
        self.assertEqual(self.esc['state'], 'backlog')                                   # the bound
        self.assertTrue(any('takes it up again' in e['text'] for e in self.o.events))

    def test_a_stop_of_her_own_gets_exactly_one_more_try(self):
        self.failed('Stopped after repeated check-ins without progress: 2 directions were given.')
        self.o.recover_reviews(); self.assertEqual(self.esc['state'], 'todo')
        self.failed('Stopped after repeated check-ins without progress: 2 directions were given.')
        self.o.recover_reviews(); self.assertEqual(self.esc['state'], 'backlog')
