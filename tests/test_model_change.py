"""The customer changes a teammate's model, or the room's, whenever they like: the office accepts it at once, and a
run under way continues on the new assignment from its next model turn."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office


class TwoTurns:
    """First turn: waits until the test has changed the model, then calls a tool so the run takes a second turn."""
    def __init__(self):
        self.entered, self.release, self.calls = threading.Event(), threading.Event(), []

    def generate(self, *args, **kwargs):
        self.calls.append(kwargs.get('thinking', kwargs.get('reasoning_effort')))   # 'model-a' names no known family: effort travels as reasoning_effort
        if len(self.calls) == 1:
            self.entered.set(); self.release.wait(5)
            return SimpleNamespace(content='', tool_calls=[dict(name='list_files', arguments={}, call_id='c1')], finish_reason='tool_calls', metadata={})
        return SimpleNamespace(content='Done.', tool_calls=[], finish_reason='stop', metadata={})


class ModelChange(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.model = TwoTurns()
        self.o = Office(self.tmp.name, llm=self.model); self.o.new_project('Game')
        self.o.configure({'model': 'model-a', 'reasoning': 'low'})

    def tearDown(self):
        self.model.release.set(); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def finish(self, run_id):
        run = self.o.runs[run_id]; deadline = time.monotonic() + 5
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)
        return run

    def test_a_teammate_switches_model_at_the_next_turn_without_being_refused(self):
        run_id = self.o.start_chat('Linus', 'Look at the files.')
        self.assertTrue(self.model.entered.wait(5)); self.assertTrue(self.o.agents['Linus']['busy'])
        self.o.set_agent('Linus', model='model-b', reasoning='high')                         # accepted while the run works
        self.model.release.set(); run = self.finish(run_id)
        self.assertEqual(run['status'], 'completed')
        self.assertEqual(self.model.calls, ['low', 'high'])                                  # the second turn used the new assignment
        self.assertEqual((run['configuration']['model'], run['configuration']['reasoning']), ('model-b', 'high'))
        [change] = [e for e in run['trace'] if e['kind'] == 'model_change']
        self.assertEqual((change['before']['model'], change['after']['model']), ('model-a', 'model-b'))
        self.assertTrue(any('Linus continues on model-b' in e['text'] for e in self.o.events))

    def test_the_room_defaults_change_while_the_team_works_and_reach_the_run(self):
        run_id = self.o.start_chat('Mara', 'Look at the files.')
        self.assertTrue(self.model.entered.wait(5))
        self.o.configure({'model': 'model-c', 'reasoning': 'medium'})                        # accepted while a run works
        self.model.release.set(); run = self.finish(run_id)
        self.assertEqual((self.model.calls, run['configuration']['model']), (['low', 'medium'], 'model-c'))

    def test_an_assignment_the_run_cannot_use_is_reported_once_and_the_run_carries_on(self):
        run_id = self.o.start_chat('Linus', 'Look at the files.')
        self.assertTrue(self.model.entered.wait(5))
        with self.o.lock: self.o.agents['Linus']['endpoint_id'] = 'missing'                  # e.g. an endpoint removed meanwhile
        self.model.release.set(); run = self.finish(run_id)
        self.assertEqual((run['status'], run['configuration']['model']), ('completed', 'model-a'))
        self.assertEqual(len([e for e in run['trace'] if e['kind'] == 'model_change' and e.get('error')]), 1)


if __name__ == '__main__':
    unittest.main()
