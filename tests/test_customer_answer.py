"""The customer's answer is recorded at once, whatever Theo is doing; nothing without something to try is sent to the customer."""
import sys
import tempfile
import time
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import test_runner_only as runner_only


class Slow:
    def generate(self, *args, **kwargs):
        time.sleep(.3); return SimpleNamespace(content='Noted.', tool_calls=[], finish_reason='stop', metadata={})


class AnswerWhileTheoIsBusy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.o = Office(self.tmp.name, llm=Slow()); self.o.new_project('Game')
        self.o.project['customer_questions'] = [dict(id='q1', question='Original or exact?', choices=['Original', 'Exact'], created='now')]

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def settle(self, run):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)

    def test_the_answer_is_kept_and_theo_reads_it_when_his_run_ends(self):
        with self.o.lock: busy = self.o._start(self.o.agents['Theo'], 'TASK: plan', 'chat')
        result = self.o.answer_question('q1', 'Exact')
        q = self.o.project['customer_questions'][0]
        self.assertEqual((q['answer'], q['followup'], result['delivered']), ('Exact', 'pending', False))
        self.assertIn('when his current run ends', result['waiting'])
        self.assertEqual([r['kind'] for r in self.o.runs.values()], ['chat'])            # no second run while he is busy
        with self.assertRaisesRegex(ValueError, 'already been answered'): self.o.answer_question('q1', 'Original')
        self.settle(busy); self.o.tick(.1)
        chats = [r for r in self.o.runs.values() if r['kind'] == 'chat']
        self.assertEqual((len(chats), q['followup']), (2, 'delivered'))
        self.assertIn('Customer answer to: Original or exact?\nExact', chats[-1]['trace'][0]['text'])

    def test_a_free_theo_reads_it_at_once(self):
        result = self.o.answer_question('q1', 'Original')
        self.assertEqual((result['delivered'], result['waiting']), (True, None))
        self.assertEqual([r['agent'] for r in self.o.runs.values()], ['Theo'])
        with self.assertRaisesRegex(ValueError, 'no longer open'): self.o.answer_question('q2', 'x')
        self.o.project['customer_questions'].append(dict(id='q2', question='Next?', choices=[], created='now'))
        with self.assertRaisesRegex(ValueError, 'Enter an answer'): self.o.answer_question('q2', '  ')


class TheTeamWaitsForTheCustomer(unittest.TestCase):
    """An open question to the customer holds the room: nothing new starts until the answer; work under way finishes."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.o = Office(self.tmp.name, llm=Slow()); self.o.new_project('Game')
        self.task = self.o.create_task('Build the loader', owner='Linus', state='todo')
        run = dict(id='r', kind='chat', agent='Theo', cancel=False, trace=[])
        self.ask = self.o.tools_for(self.o.agents['Theo'], run)['ask_customer']

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_nothing_starts_until_the_answer_then_the_team_resumes(self):
        told = self.ask('Original or exact?', ['Original', 'Exact'])
        self.assertIn('waits for the answer', told); self.assertIn('nothing new starts', told)
        self.assertTrue(self.o.waiting_for_customer())
        for _ in range(5): self.o.tick(.1)
        self.assertEqual((self.task['state'], list(self.o.runs)), ('todo', []))          # the task is not dispatched
        linus, mara = self.o.agents['Linus'], self.o.agents['Mara']
        dm = dict(id='dm1', sender='Mara', recipient='Linus', text='Ready?', status='queued', time='now')
        self.o.dms.append(dm); mara['visit'] = 'dm1'; linus['target'] = [linus['x'], linus['z']]; linus['after'] = {'kind': 'dm', 'dm': 'dm1'}
        self.o.tick(.1)
        self.assertEqual((dm['status'], list(self.o.runs)), ('queued', []))              # the conversation waits too
        self.o.answer_question(self.o.project['customer_questions'][0]['id'], 'Original')
        self.assertFalse(self.o.waiting_for_customer())
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and self.task['state'] == 'todo': self.o.tick(.3); time.sleep(.005)   # Linus first walks back from the DM
        self.assertEqual(self.task['state'], 'ongoing')                                   # the team picks the work up
        self.assertIn('chat', [r['kind'] for r in self.o.runs.values()])                  # and Theo reads the answer

    def test_the_overview_says_the_room_waits_for_the_customer(self):
        self.ask('Which colour?', ['Red', 'Blue'])
        self.assertEqual(self.o.projects()[0]['status'], 'waiting for customer')


class QueuedChat(unittest.TestCase):
    """A message to a busy teammate is queued, shown at once, and read when they are free."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.o = Office(self.tmp.name, llm=Slow()); self.o.new_project('Game')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def settle(self, run):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)

    def test_queued_then_read_in_order(self):
        gate=threading.Event();original=self.o.injected_llm
        class Held:
            def generate(self,*args,**kwargs):
                if not gate.wait(10):raise RuntimeError('Fixture did not release the interrupted call')
                return original.generate(*args,**kwargs)
        self.o.injected_llm=Held()
        theo = self.o.agents['Theo']
        with self.o.lock: busy = self.o._start(theo, 'TASK: plan', 'chat')
        self.assertIsNone(self.o.start_chat('Theo', 'Ada must redo the visuals.'))
        self.assertIsNone(self.o.start_chat('Theo', 'And keep the music.'))
        queued = [e for e in theo['history'] if e.get('queued')]
        self.assertEqual([e['text'] for e in queued], ['Ada must redo the visuals.', 'And keep the music.'])
        self.assertEqual(len(self.o.runs), 1)
        try:
            again = Office(self.tmp.name, llm=Slow()); again.open_project(self.o.project['id'])
            # survives a restart; the chat the restart cut off before it answered is read again first (0340)
            self.assertEqual([m['prompt'] for m in again.agents['Theo']['queued_messages']], ['TASK: plan', 'Ada must redo the visuals.', 'And keep the music.']); again.pool.shutdown(wait=True); again.preview_sites.shutdown()
        finally:gate.set();self.o.injected_llm=original
        self.settle(busy); self.o.tick(.1)
        runs = list(self.o.runs.values())
        self.assertEqual((len(runs), runs[-1]['trace'][0]['text']), (2, 'Ada must redo the visuals.'))
        self.assertFalse(any(e.get('queued') for e in theo['history'] if e['text'].startswith('Ada')))
        self.assertTrue(next(e for e in theo['history'] if e['text'].startswith('And')).get('queued'))
        self.settle(runs[-1]); self.o.tick(.1)
        self.assertEqual(list(self.o.runs.values())[-1]['trace'][0]['text'], 'And keep the music.')
        self.assertEqual(theo['queued_messages'], [])

    def test_a_free_teammate_reads_it_at_once(self):
        self.assertIsNotNone(self.o.start_chat('Theo', 'Hello'))
        self.assertFalse(any(e.get('queued') for e in self.o.agents['Theo']['history']))


class NothingToTry(unittest.TestCase):
    def test_what_counts_as_a_test_runner_only(self):
        for task, only in ((dict(preview='index.html'), False), (dict(program=dict(command='node src/physics/test.js')), True),
                           (dict(program=dict(command='python game.py')), False), (dict(program=dict(command='npm test')), True),
                           (dict(program=dict(command='pytest tests/')), True), (dict(program=dict(command='node tests/run.mjs')), True), (dict(), False),
                           (dict(preview='index.html', program=dict(command='npm test')), False)):
            with self.subTest(task=task): self.assertEqual(runner_only(task), only)

    def test_a_module_whose_only_runnable_is_its_test_runner_is_accepted_inside_the_team(self):
        with tempfile.TemporaryDirectory() as root:
            o = Office(root, llm=Slow()); o.new_project('Game')
            t = o.create_task('Physics module', owner='Linus', state='backlog', deliverable_type='application')
            self.assertEqual(t['audience'], 'customer')
            t.update(state='review', program=dict(command='node src/physics/test.js', build_command='', instructions='Runs the checks.'), review=dict(status='complete', verdict='pass', source_files=o.source_manifest()))
            o._save()
            again = Office(root, llm=Slow()); again.open_project(o.project['id'])
            saved = again.task(t['id'])
            self.assertEqual((saved['state'], saved['accepted_by'], saved['audience']), ('done', 'team', 'internal'))
            self.assertTrue(any('test runner' in e['text'] and 'inside the team' in e['text'] for e in again.events))
            o.pool.shutdown(wait=True); o.preview_sites.shutdown(); again.pool.shutdown(wait=True); again.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
