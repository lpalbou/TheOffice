"""Reception investigates actual rooms without opening them or acquiring write tools."""
import copy
import json
import tempfile
import threading
import time
import unittest
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request, urlopen

from theoffice.engine import OfficeRooms
from theoffice.server import Handler, HERE, OfficeHTTPServer


def response(text='', calls=None):
    return SimpleNamespace(content=text, tool_calls=calls or [], finish_reason='stop')


def call(name, **args):
    return dict(name=name, arguments=args, call_id=name)


class ScriptedModel:
    def __init__(self):
        self.requests = []

    def generate(self, *args, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        history = kwargs['messages']
        results = [m for m in history if m['role'] == 'tool']
        if not results:
            return response(calls=[call('search_projects', query='orbital')])
        if len(results) == 1:
            pid = json.loads(results[0]['content'])['items'][0]['id']
            return response(calls=[call('inspect_room', project_id=pid, section='tasks'),
                                   call('inspect_room', project_id=pid, section='questions'),
                                   call('read_project_file', project_id=pid, path='docs/lessons.md')])
        if len(results) == 4:
            return response(calls=[call('write_file', path='README.md', content='MUST NOT WRITE'),
                                   call('create_task', title='MUST NOT CREATE')])
        assert all('read-only' in m['content'] for m in results[-2:])
        return response('Orbital archive is closed. Mara recorded a navigation blocker; the customer chose blue. The lesson is to check navigation first. Reception has read-only access.')


class ConciergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.model = ScriptedModel()
        self.manager = OfficeRooms(self.tmp.name, llm=self.model)
        self.first = self.manager.create('Orbital archive', 'An orbital navigation project.')['id']
        room = self.manager.room(self.first)
        room.create_task('Navigation', owner='Mara', state='backlog')['error'] = 'Navigation blocked'
        room.project['customer_questions'] = [dict(id='q1', question='Which colour?', answer='Blue')]
        (room.workspace / 'docs').mkdir(exist_ok=True)
        (room.workspace / 'docs/lessons.md').write_text('Check navigation first.')
        room.close_project()
        self.second = self.manager.create('Current room', 'Keep this room selected.')['id']
        self.concierge = self.manager.base.concierge

    def tearDown(self):
        self.manager.shutdown()
        self.tmp.cleanup()

    def wait(self, sid):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            s = self.concierge.snapshot(sid)
            if s['status'] not in ('running', 'queued'):
                return s
            time.sleep(.01)
        self.fail('Concierge did not finish')

    def files(self):
        return {str(p.relative_to(self.manager.root)): p.read_bytes() for p in self.manager.root.rglob('*')
                if p.is_file() and p.name != '.concierge.json'}

    def test_autonomous_lookups_followups_persistence_and_no_project_writes(self):
        before = self.files()
        # Simulate a closed room that has not been loaded since restart.
        self.manager.rooms.pop(self.first)
        loaded = set(self.manager.rooms)
        session = self.concierge.start('What happened to the orbital project?')
        sid = session['id']
        result = self.wait(sid)
        self.assertEqual(result['status'], 'completed', result.get('error'))
        self.assertIn('navigation blocker', result['messages'][-1]['content'])
        self.assertEqual(result['sources'][0]['id'], self.first)
        self.assertIsNone(result['sources'][0]['room_number'])
        self.assertEqual(result['sources'][0]['former_room_number'], '101')
        self.assertEqual(result['sources'][0]['status'], 'closed')
        self.assertEqual(set(self.manager.rooms), loaded)
        self.assertEqual(self.manager.selected, self.second)
        self.assertEqual(self.files(), before)
        self.assertEqual({t.__name__ for t in self.model.requests[0]['tools']},
                         {'search_projects', 'inspect_room', 'read_project_file'})
        self.assertFalse(self.model.requests[0]['execute_tools'])
        self.assertTrue(all('max_tokens' not in r for r in self.model.requests))
        self.concierge.start('And what was the lesson?', sid)
        self.assertEqual(self.wait(sid)['status'], 'completed')
        history = self.model.requests[-1]['messages']
        self.assertTrue(any(m['role'] == 'assistant' and 'navigation blocker' in m['content'] for m in history))
        from theoffice.concierge import Concierge
        restored = Concierge(self.manager.base)
        try:
            self.assertEqual(restored.snapshot(sid)['messages'], self.concierge.snapshot(sid)['messages'])
        finally:
            restored.shutdown()
        self.manager.base.drain['since'] = 'stopping'
        with self.assertRaisesRegex(ValueError, 'stopping'):
            self.concierge.start('No new questions during shutdown')

    def test_paging_path_boundaries_and_no_credentials_in_records(self):
        self.concierge.sessions['test'] = dict(sources=[])
        tools = self.concierge.tools_for('test')
        page = json.loads(tools['search_projects'](limit=1))
        self.assertEqual(page['total'], 2)
        self.assertEqual(page['next_offset'], 1)
        self.assertEqual(json.loads(tools['search_projects'](query='101',status='closed'))['items'][0]['id'], self.first)
        self.assertNotIn('model_config', tools['inspect_room'](self.first))
        task = self.manager.room(self.first).tasks[0]
        task['context'] = 'Full brief. ' * 200
        summaries = json.loads(tools['inspect_room'](self.first, section='tasks'))
        summary = summaries['items'][0]
        self.assertEqual(len(summary['context_excerpt']), 600)
        self.assertEqual(summary['context_characters'], len(task['context']))
        detail = json.loads(tools['inspect_room'](self.first, section='tasks', task_id=task['id']))
        self.assertEqual(detail['items'][0]['context'], task['context'])
        root = self.manager.root / self.first
        (root / 'visible-link.txt').symlink_to(root / '.office.json')
        (root / 'outside.txt').symlink_to(self.manager.root / '.settings.json')
        for path in ('.office.json', '../.settings.json', '/etc/passwd', 'visible-link.txt', 'outside.txt', 'docs/../.office.json'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                tools['read_project_file'](self.first, path)
        for offset, limit in ((-1, 1), (0, 0), (0, 31), (True, 1)):
            with self.assertRaises(ValueError):
                tools['search_projects'](offset=offset, limit=limit)

    def test_api_runs_outside_room_lock_and_duplicate_submit_is_rejected(self):
        entered, release = threading.Event(), threading.Event()
        class Slow:
            def generate(self, *a, **kw):
                entered.set()
                release.wait(5)
                return response('I can help you find a room.')
        self.manager.base.injected_llm = Slow()
        previous = Handler.manager
        Handler.manager = self.manager
        server = OfficeHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(HERE)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            req = Request(base + '/api/concierge', data=json.dumps(dict(message='Find a room', project_id='does-not-exist')).encode(), headers={'Content-Type': 'application/json'})
            with urlopen(req, timeout=2) as r:
                session = json.load(r)['result']
            self.assertTrue(entered.wait(2))
            with self.assertRaises(ValueError):
                self.concierge.start('Duplicate', session['id'])
            with urlopen(base + '/api/state', timeout=2) as r:
                self.assertEqual(json.load(r)['project']['id'], self.second)
            with urlopen(base + '/api/concierge?session_id=' + session['id'], timeout=2) as r:
                self.assertEqual(json.load(r)['status'], 'running')
            release.set()
            self.assertEqual(self.wait(session['id'])['status'], 'completed')
        finally:
            release.set()
            server.shutdown()
            server.server_close()
            Handler.manager = previous

    def test_provider_failure_keeps_question_and_can_retry(self):
        class Broken:
            def generate(self, *args, **kwargs):
                raise RuntimeError('Connection unavailable')
        self.manager.base.injected_llm = Broken()
        sid = self.concierge.start('Where is Orbital?')['id']
        result = self.wait(sid)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('Connection unavailable', result['error'])
        self.assertTrue(result['messages'][0]['failed'])
        self.manager.base.injected_llm = self.model
        self.concierge.start('Try Orbital again', sid)
        self.assertEqual(self.wait(sid)['status'], 'completed')
        self.assertEqual(self.model.requests[0]['messages'], [dict(role='user', content='Try Orbital again')])

    def test_large_parallel_lookup_and_more_than_twelve_turns(self):
        class ManyLookups:
            def __init__(self): self.requests = []
            def generate(self, *args, **kwargs):
                self.requests.append(copy.deepcopy(kwargs['messages']))
                n = len(self.requests)
                if n == 1:
                    return response(calls=[dict(name='search_projects', arguments={'query': 'orbital'}, call_id=f'lookup-{i}') for i in range(12)])
                if n <= 14:
                    return response(calls=[dict(name='search_projects', arguments={'query': 'orbital'}, call_id=f'turn-{n}')])
                return response('All lookups completed.')
        model = ManyLookups()
        self.manager.base.injected_llm = model
        self.manager.base.config['turn_limit'] = 16
        before = self.files()
        sid = self.concierge.start('Inspect the entire office')['id']
        result = self.wait(sid)
        self.assertEqual(result['status'], 'completed', result.get('error'))
        self.assertEqual(result['steps'], 15)
        self.assertEqual(result['turn_limit'], 16)
        self.assertEqual(len(result['tools']), 25)
        self.assertEqual(len([m for m in model.requests[1] if m['role'] == 'tool']), 12)
        self.assertEqual(self.files(), before)

    def test_configured_turn_limit_is_the_actual_limit(self):
        class NeverDone:
            def __init__(self): self.count = 0
            def generate(self, *args, **kwargs):
                self.count += 1
                return response(calls=[dict(name='search_projects', arguments={}, call_id=f'call-{self.count}')])
        model = NeverDone()
        self.manager.base.injected_llm = model
        self.manager.base.config['turn_limit'] = 3
        sid = self.concierge.start('Keep looking')['id']
        result = self.wait(sid)
        self.assertEqual(model.count, 3)
        self.assertEqual(result['steps'], 3)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('3-turn budget reached', result['error'])

    def test_profile_is_persistent_and_cannot_change_tools(self):
        profile = self.concierge.set_profile({'role': 'Building guide', 'personality': 'Keep answers concise.', 'turn_limit': 17})
        self.assertEqual(profile['turn_limit'], 17)
        self.assertEqual(profile['defaults']['turn_limit'], self.manager.base.config['turn_limit'])
        with self.assertRaises(ValueError):
            self.concierge.set_profile({'tools': ['write_file']})
        with self.assertRaises(ValueError):
            self.concierge.set_profile({'turn_limit': 0})
        self.assertEqual(self.concierge.get_profile()['turn_limit'], 17)
        from theoffice.concierge import Concierge
        restored = Concierge(self.manager.base)
        try:
            self.assertEqual(restored.get_profile()['role'], 'Building guide')
            self.assertEqual(restored.get_profile()['turn_limit'], 17)
        finally:
            restored.shutdown()

    def test_profile_can_override_default_model_assignment(self):
        endpoint = copy.deepcopy(self.manager.base.config['endpoints'][0])
        endpoint.update(id='alternate', base_url='http://127.0.0.1:12345/v1', models=['test-model'])
        self.manager.base.config['endpoints'].append(endpoint)
        self.concierge.set_profile({'endpoint_id': 'alternate', 'model': 'test-model', 'reasoning': 'off', 'turn_limit': 9})
        captured = []
        self.manager.base.client = lambda cfg: captured.append(cfg.copy()) or self.model
        sid = self.concierge.start('Find the orbital project')['id']
        result = self.wait(sid)
        self.assertEqual(result['status'], 'completed', result.get('error'))
        self.assertEqual((captured[0]['endpoint_id'], captured[0]['model'], captured[0]['reasoning'], captured[0]['turn_limit']),
                         ('alternate', 'test-model', 'off', 9))

    def test_question_uses_the_visitors_current_floor(self):
        self.manager.base.office_layout.update({'action': 'add-floor', 'name': 'Research floor'}, self.manager.base.projects())
        sid = self.concierge.start('What is on this floor?', floor_id='floor-1')['id']
        self.assertEqual(self.wait(sid)['status'], 'completed')
        self.assertIn('"id": "floor-1"', self.model.requests[0]['system_prompt'])
        first_count = len(self.model.requests)
        self.concierge.start('And this floor?', sid, floor_id='floor-2')
        self.assertEqual(self.wait(sid)['status'], 'completed')
        self.assertIn('"name": "Research floor"', self.model.requests[first_count]['system_prompt'])
        self.assertEqual(self.concierge.snapshot(sid)['visitor_floor']['id'], 'floor-2')
        with self.assertRaises(ValueError):
            self.concierge.start('This floor?', floor_id='floor-missing')

    def test_changed_agent_turn_limit_applies_at_next_turn(self):
        entered, release = threading.Event(), threading.Event()
        class PausedModel:
            def __init__(self): self.calls = 0
            def generate(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    entered.set()
                    release.wait(5)
                    return response(calls=[dict(name='search_projects', arguments={}, call_id='lookup')])
                return response('Finished in the second turn.')
        model = PausedModel()
        self.manager.base.injected_llm = model
        self.concierge.set_profile({'turn_limit': 1})
        sid = self.concierge.start('Find my projects')['id']
        try:
            self.assertTrue(entered.wait(2))
            self.concierge.set_profile({'turn_limit': 2})
        finally:
            release.set()
        result = self.wait(sid)
        self.assertEqual(result['status'], 'completed', result.get('error'))
        self.assertEqual(result['steps'], 2)
        self.assertEqual(result['turn_limit'], 2)

    def test_changed_agent_model_applies_at_next_turn(self):
        entered, release = threading.Event(), threading.Event()
        class PausedModel:
            def __init__(self): self.calls = 0
            def generate(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    entered.set()
                    release.wait(5)
                    return response(calls=[dict(name='search_projects', arguments={}, call_id='lookup')])
                return response('Continued on the new model.')
        model = PausedModel()
        self.manager.base.injected_llm = model
        endpoint = copy.deepcopy(self.manager.base.config['endpoints'][0])
        endpoint.update(id='alternate', base_url='http://127.0.0.1:12345/v1', models=['test-model'])
        self.manager.base.config['endpoints'].append(endpoint)
        original = self.manager.base.client
        assignments = []
        def client(cfg):
            assignments.append((cfg['endpoint_id'], cfg['model']))
            return original(cfg)
        self.manager.base.client = client
        sid = self.concierge.start('Find my projects')['id']
        try:
            self.assertTrue(entered.wait(2))
            self.concierge.set_profile({'endpoint_id': 'alternate', 'model': 'test-model', 'reasoning': 'off'})
        finally:
            release.set()
        result = self.wait(sid)
        self.assertEqual(result['status'], 'completed', result.get('error'))
        self.assertEqual(assignments[-1], ('alternate', 'test-model'))
        self.assertEqual(result['model'], 'test-model')

    def test_visitors_queue_through_the_shared_agent_pool(self):
        entered, release = threading.Event(), threading.Event()
        class Slow:
            def generate(self, *args, **kwargs):
                entered.set()
                release.wait(5)
                return response('Ready to help.')
        self.manager.base.injected_llm = Slow()
        self.assertIs(self.concierge.pool, self.manager.base.pool)
        try:
            sessions = [self.concierge.start('Visitor one')['id']]
            self.assertTrue(entered.wait(2))
            sessions += [self.concierge.start('Visitor two')['id'], self.concierge.start('Visitor three')['id']]
            self.assertEqual(len(set(sessions)), 3)
        finally:
            release.set()
        for sid in sessions:
            self.assertEqual(self.wait(sid)['status'], 'completed')

    def test_stop_waits_for_model_then_discards_unexecuted_calls(self):
        entered, release = threading.Event(), threading.Event()
        class Delayed:
            def generate(self, *args, **kwargs):
                entered.set()
                release.wait(5)
                return response(calls=[dict(name='search_projects', arguments={}, call_id='lookup')])
        self.manager.base.injected_llm = Delayed()
        sid = self.concierge.start('Find projects')['id']
        try:
            self.assertTrue(entered.wait(2))
            self.assertTrue(self.concierge.stop(sid)['cancel'])
        finally:
            release.set()
        result = self.wait(sid)
        self.assertEqual(result['status'], 'stopped')
        self.assertEqual(result['steps'], 1)
        self.assertEqual(result['tools'], [])
        self.assertTrue(result['messages'][-1]['failed'])

    def test_installation_model_and_interrupted_conversation(self):
        self.manager.room(self.second).project['model_config']['model'] = 'a-different-room-model'
        captured = []
        original_client = self.manager.base.client
        def capture(cfg):
            captured.append(cfg.copy())
            return original_client(cfg)
        self.manager.base.client = capture
        sid = self.concierge.start('Find Orbital')['id']
        self.assertEqual(self.wait(sid)['model'], self.manager.base.config['model'])
        self.assertEqual(captured[0]['endpoint_id'], self.manager.base.config['endpoint_id'])
        self.assertEqual(captured[0]['model'], self.manager.base.config['model'])
        with self.concierge.lock:
            self.concierge.sessions[sid]['status'] = 'running'
            self.concierge.sessions[sid]['messages'].append(dict(role='user', content='Interrupted question'))
            self.concierge._save()
        from theoffice.concierge import Concierge
        restored = Concierge(self.manager.base)
        try:
            session = restored.snapshot(sid)
            self.assertEqual(session['status'], 'failed')
            self.assertTrue(session['messages'][-1]['failed'])
        finally:
            restored.shutdown()


if __name__ == '__main__':
    unittest.main()
