"""Exercise writes after navigation with truly overlapping project workers."""
import tempfile
import threading
import time
import unittest
import io
import json
import zipfile
from functools import partial
from urllib.request import Request, urlopen

from theoffice.engine import OfficeRooms
from test_engine import call, response
from theoffice.server import Handler, OfficeHTTPServer, HERE


class DelayedRoomModel:
    def __init__(self):
        self.started = {name: threading.Event() for name in ('A', 'B')}
        self.release = {name: threading.Event() for name in ('A', 'B')}

    def generate(self, *args, **kwargs):
        messages = kwargs.get('messages', [])
        last = messages[-1]
        if last.get('role') == 'user' and last.get('content') in ('RUN A', 'RUN B'):
            name = last['content'][-1]
            self.started[name].set()
            if not self.release[name].wait(5):
                raise RuntimeError('Test did not release room worker')
            return response(calls=[call('write_file', path='marker.txt', content=name)])
        return response('Finished in the original room.')


class ParallelRoomsAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.model = DelayedRoomModel()
        self.manager = OfficeRooms(self.tmp.name, llm=self.model)
        self.manager.base.config['endpoints'][0]['max_concurrent_requests']=4  # fixture explicitly supports overlapping generations
        self.servers = []

    def tearDown(self):
        for server in self.servers:
            server.shutdown()
            server.server_close()
        for event in self.model.release.values():
            event.set()
        self.manager.shutdown()
        for room in {self.manager.base, *self.manager.rooms.values()}:
            room.pool.shutdown(wait=True)
        self.tmp.cleanup()

    def serve(self, handler, directory):
        server = OfficeHTTPServer(('127.0.0.1', 0), partial(handler, directory=str(directory)))
        self.servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f'http://127.0.0.1:{server.server_port}'

    def api(self):
        handler = type('IsolatedRoomHandler', (Handler,), {'manager': self.manager})
        return self.serve(handler, HERE)

    @staticmethod
    def post(base, route, payload):
        request = Request(base + '/api/' + route, data=json.dumps(payload).encode(),
                          headers={'Content-Type': 'application/json'})
        with urlopen(request, timeout=3) as result:
            return json.load(result)

    def wait_run(self, room, run_id):
        until = time.monotonic() + 5
        while time.monotonic() < until:
            if room.runs[run_id]['status'] not in ('queued', 'running') and not room.agents['Linus']['busy']:
                return room.runs[run_id]
            time.sleep(.01)
        self.fail('Worker did not settle')

    def test_create_and_switch_keep_concurrent_writes_models_and_histories_isolated(self):
        project_a = self.manager.create('Room A')
        room_a = self.manager.room(project_a['id'])
        room_a.configure({'model': 'model-a'})
        task_a = room_a.create_task('Only A', state='backlog')
        run_a = room_a.start_chat('Linus', 'RUN A')
        self.assertTrue(self.model.started['A'].wait(3))

        project_b = self.manager.create('Room B')
        room_b = self.manager.room(project_b['id'])
        room_b.configure({'model': 'model-b'})
        room_b.create_task('Only B', state='backlog')
        run_b = room_b.start_chat('Linus', 'RUN B')
        self.assertTrue(self.model.started['B'].wait(3))
        self.assertTrue(room_a.agents['Linus']['busy'])
        self.assertIsNot(room_a, room_b)
        self.assertIs(room_a.lock, room_b.lock)
        self.assertIs(room_a.config, room_b.config)
        self.assertIs(room_a.endpoint_keys, room_b.endpoint_keys)

        self.model.release['A'].set()
        self.assertEqual(self.wait_run(room_a, run_a)['status'], 'completed')
        self.assertEqual(room_a.path('marker.txt').read_text(), 'A')
        self.assertFalse(room_b.path('marker.txt').exists())
        self.manager.select(project_a['id'])
        self.model.release['B'].set()
        self.assertEqual(self.wait_run(room_b, run_b)['status'], 'completed')
        self.assertEqual(room_b.path('marker.txt').read_text(), 'B')
        self.assertEqual(room_a.runs[run_a]['configuration']['model'], 'model-a')
        self.assertEqual(room_b.runs[run_b]['configuration']['model'], 'model-b')
        self.assertNotIn(run_a, room_b.runs)
        self.assertNotIn(run_b, room_a.runs)
        self.assertFalse(any(h['text'] == 'RUN B' for h in room_a.agents['Linus']['history']))
        snapshot = self.manager.snapshot()
        snapshot['tasks'][0]['title'] = 'Do not mutate live state'
        self.assertEqual(task_a['title'], 'Only A')

    def test_one_room_tick_failure_does_not_stop_other_room(self):
        a = self.manager.room(self.manager.create('Faulting room')['id'])
        b = self.manager.room(self.manager.create('Healthy room')['id'])
        observed = []
        def fail(dt):
            raise RuntimeError('Isolated test failure')
        a.tick = fail
        b.tick = lambda dt: observed.append(dt)
        self.manager.tick(.25)
        self.assertEqual(observed, [.25])
        self.assertTrue(any('Isolated test failure' in e.get('text', '') for e in a.events))

    def test_scoped_artifact_archive_and_preview_ignore_selected_room(self):
        a = self.manager.room(self.manager.create('Asset A')['id'])
        b = self.manager.room(self.manager.create('Asset B')['id'])
        a.path('marker.txt').write_text('Original A')
        b.path('marker.txt').write_text('Original B')
        base = self.api()
        with urlopen(base + '/api/artifact-text?project_id=' + a.project['id'] + '&path=marker.txt') as result:
            self.assertEqual(result.read(), b'Original A')
        with urlopen(base + '/api/archive?project_id=' + a.project['id']) as result:
            archive = zipfile.ZipFile(io.BytesIO(result.read()))
            self.assertEqual(archive.read(a.project['id'] + '/marker.txt'), b'Original A')
        with urlopen(a.preview_url('marker.txt')) as result:
            self.assertEqual(result.read(), b'Original A')
        self.assertEqual(self.manager.selected, b.project['id'])

    def test_slow_connection_test_does_not_hold_room_navigation_lock(self):
        a = self.manager.room(self.manager.create('Checking connection')['id'])
        b = self.manager.room(self.manager.create('Visit freely')['id'])
        entered, release = threading.Event(), threading.Event()
        def check():
            entered.set()
            release.wait(5)
            return 'Connected'
        a.check_connection = check
        base = self.api()
        result = []
        thread = threading.Thread(target=lambda: result.append(self.post(base, 'test', {'project_id': a.project['id']})))
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            self.post(base, 'project', {'id': b.project['id']})
            with urlopen(base + '/api/state', timeout=2) as response:
                self.assertEqual(json.load(response)['project']['id'], b.project['id'])
        finally:
            release.set()
            thread.join(3)
        self.assertEqual(result[0]['result'], 'Connected')

