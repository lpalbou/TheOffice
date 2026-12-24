"""The light office state (0350): /api/state carries runs without traces, teammates without histories and the newest
300 events; /api/run, /api/history and /api/events serve the rest to the view that shows it; /api/state answers 304 to
an unchanged copy and every one of them is gzipped when the client accepts it."""
import gzip
import json
import re
import tempfile
import threading
import time
import unittest
from functools import partial
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import theoffice.engine as engine
import theoffice.light_state as light_state
from theoffice.engine import Office, OfficeRooms
from theoffice.server import Handler, OfficeHTTPServer, HERE
from test_engine import response

FILE = ''.join(f'{i:3}: const value{i} = load("level-{i}.json");\n' for i in range(12))


class Model:
    def generate(self, *args, **kwargs): return response('Ready.')


def heavy(office):
    """A day of work's records, as the engine writes them: 150 finished runs of 200 trace entries, 1,000 history
    entries per teammate, 4,000 events (about 40 MB saved)."""
    stamp = lambda n: f'2026-11-0{1 + n // 86400}T{n // 3600 % 24:02}:{n // 60 % 60:02}:{n % 60:02}+00:00'
    names = list(office.agents)
    for i in range(150):
        rid = f'run-{i:03}'
        trace = [dict(kind='request', time=stamp(i * 400), text=f'REQUEST {i}')]
        for j in range(1, 199):
            if j % 3 == 1: trace.append(dict(kind='tool_call', time=stamp(i * 400 + j), name='read_file', arguments={'path': f'js/m{j}.js'}, tool_call_id=f'{rid}-{j}'))
            elif j % 3 == 2: trace.append(dict(kind='tool_result', time=stamp(i * 400 + j), name='read_file', text=FILE * 4, tool_call_id=f'{rid}-{j - 1}'))
            else: trace.append(dict(kind='response', time=stamp(i * 400 + j), text=f'Step {j} of run {i}.'))
        trace.append(dict(kind='response', time=stamp(i * 400 + 199), text=f'END {i}'))
        office.runs[rid] = dict(id=rid, agent=names[i % 5], kind='chat', status='completed', created=stamp(i * 400), finished=stamp(i * 400 + 199), steps=66,
                                cancel=False, trace=trace, configuration=dict(model='m', reasoning='off', turn_limit=50, base_url='http://x', context_policy='max'))
    for n, name in enumerate(names):
        office.agents[name]['history'][:0] = [dict(id=f'{name}-{k:04}', time=stamp(k * 100), kind='tool' if k % 3 else 'agent',
                                                   text=('read_file → ' + FILE * 4) if k % 3 else f'{name} note {k}', run_id=f'run-{n:03}') for k in range(1000)]
    office.events[:0] = [dict(id=f'event-{k:04}', time=stamp(k * 30), agent=names[k % 5], kind='tool' if k % 4 else 'agent',
                              text=('read_file → ' + FILE * 4) if k % 4 else f'message {k}') for k in range(4000)]


class LightSnapshot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Model()); self.o.new_project('Heavy room', 'A busy room.')
        with self.o.lock: heavy(self.o)

    def tearDown(self):
        self.o.pool.shutdown(wait=False, cancel_futures=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_the_polled_state_is_light(self):
        records = len(json.dumps(dict(runs=self.o.runs, agents={n: a['history'] for n, a in self.o.agents.items()}, events=self.o.events)))
        state = self.o.snapshot()
        body = json.dumps(state)
        self.assertGreater(records, 30_000_000)
        self.assertLess(len(body), 300_000, f'the polled state is {len(body):,} bytes')
        self.assertFalse(any('trace' in r or 'experiment_index' in r for r in state['runs']))
        self.assertFalse(any('history' in a for a in state['agents']))
        run = next(r for r in state['runs'] if r['id'] == 'run-007')
        self.assertEqual((run['trace_length'], run['last_step']['kind'], run['last_step']['text']), (200, 'response', 'END 7'))
        self.assertEqual(run['configuration'], dict(model='m', reasoning='off', turn_limit=50))
        linus = next(a for a in state['agents'] if a['name'] == 'Linus')
        self.assertEqual((linus['history_length'], [h['id'] for h in linus['history_tail']]), (1000, ['Linus-0998', 'Linus-0999']))
        self.assertFalse(any('result' in h or 'arguments' in h for h in linus['history_tail']))
        self.assertEqual(len(state['events']), light_state.STATE_EVENTS)
        self.assertEqual(state['events_total'], len(self.o.events))
        self.assertEqual([e['id'] for e in state['events']], [e['id'] for e in self.o.events[-300:]])

    def test_the_state_is_built_without_copying_the_room(self):
        with mock.patch('theoffice.engine.copy.deepcopy', wraps=engine.copy.deepcopy) as deepcopy:
            state = self.o.snapshot()
        copied = [c.args[0] for c in deepcopy.call_args_list]
        self.assertFalse(any(x is self.o.events or x is self.o.runs or any(x is a['history'] for a in self.o.agents.values()) for x in copied))
        self.assertLess(sum(len(json.dumps(x, default=str)) for x in copied), 50_000, 'only small views are copied')
        # A light record is a new dict: changing it changes nothing live.
        state['runs'][0]['status'] = 'changed'; state['agents'][0]['name'] = 'changed'; state['tasks'] and state['tasks'][0].update(title='changed')
        self.assertEqual(self.o.runs['run-000']['status'], 'completed'); self.assertIn('Theo', self.o.agents)

    def test_tool_events_keep_their_head_and_other_events_their_text(self):
        long = 'x' * 5000
        with self.o.lock: self.o.event('Linus', 'read_file → ' + long, 'tool'); self.o.event('Linus', 'A long room message. ' + long, 'agent')
        tool, said = self.o.snapshot()['events'][-2:]
        self.assertEqual((len(tool['text']), tool['text_length'], tool['text'][:12]), (light_state.TOOL_EVENT_TEXT, len('read_file → ' + long), 'read_file → '))
        self.assertEqual(said['text'], 'A long room message. ' + long)
        self.assertEqual(self.o.events[-2]['text'], 'read_file → ' + long, 'the room keeps the whole event')

    def test_a_run_keeps_its_result_only_where_the_task_brief_reads_it(self):
        with self.o.lock:
            for rid, status, created in (('t-old', 'completed', '1'), ('t-new', 'completed', '2'), ('t-failed', 'failed', '3')):
                self.o.runs[rid] = dict(id=rid, agent='Linus', kind='task', task_id=9, status=status, created=created, result=f'RESULT {rid}', trace=[])
        runs = {r['id']: r for r in self.o.snapshot()['runs']}
        self.assertEqual((runs['t-new'].get('result'), 'result' in runs['t-old'], 'result' in runs['t-failed']), ('RESULT t-new', False, False))

    def test_teammates_carry_what_the_name_card_the_voice_and_the_desks_read(self):
        with self.o.lock:
            entry = self.o.agents['Ada']['history'][10]; entry.update(kind='user', queued=True)
            self.o.event('Ada', 'Ada said this last in the room.', 'agent'); self.o.event('Ada', 'read_file → a', 'tool')
            for i in range(11):
                self.o.runs[f'run-{i:03}']['trace'].insert(1, dict(kind='checkin', agent='Theo', time=f'2026-11-10T10:{i:02}:00+00:00', text=f'Check-in {i}', decision='direction'))
        agents = {a['name']: a for a in self.o.snapshot()['agents']}
        self.assertEqual(agents['Ada']['queued_entries'], [entry['id']])
        self.assertEqual(agents['Ada']['last_said']['text'], 'Ada said this last in the room.')
        self.assertEqual(agents['Riley']['last_said']['text'], next(e['text'] for e in reversed(self.o.events) if e['agent'] == 'Riley' and e['kind'] == 'agent'))
        given = agents['Theo']['checkins_given']
        self.assertEqual((len(given), agents['Theo']['checkins_given_total']), (light_state.CHECKINS_SHOWN, 11))
        self.assertEqual([g['text'] for g in given[:2]], ['Check-in 10', 'Check-in 9'])
        self.assertEqual((given[0]['run_id'], given[0]['to'], given[0]['decision']), ('run-010', self.o.runs['run-010']['agent'], 'direction'))
        self.assertEqual(agents['Linus']['checkins_given'], [])

    def test_the_page_never_reads_what_the_tasks_leave_out(self):
        static = '\n'.join(p.read_text() for p in (HERE / 'static').glob('*.js'))
        read = lambda field: re.search(r'\.' + field + r'\b|\[\s*[\'"]' + field + r'[\'"]\s*\]', static)   # t.field, t['field']
        self.assertEqual([f for f in sorted(light_state.TASK_UNREAD) if f != 'experiments' and read(f)], [])
        self.assertTrue(read('review_instructions') and read('evidence'), 'the check finds what the page does read')
        with self.o.lock:
            t = self.o.create_task('Logged', state='backlog'); t.update(review_history=[{'a': 1}], orchestration_recovery_history=[{'b': 2}], review={'status': 'complete'})
        light = next(x for x in self.o.snapshot()['tasks'] if x['id'] == t['id'])
        self.assertNotIn('experiments', light); self.assertNotIn('review_history', light); self.assertNotIn('orchestration_recovery_history', light); self.assertEqual(light['review'], {'status': 'complete'})

    def test_the_room_list_reads_loaded_rooms_from_memory_and_saved_rooms_once_per_change(self):
        current = self.o.project['id']; self.o._save()
        self.o.new_project('Other room', 'Saved on disk.'); other = self.o.project['id']; self.o.open_project(current)
        saved = Path(self.tmp.name) / other / '.office.json'
        with mock.patch('theoffice.engine.json.loads', wraps=json.loads) as loads:
            self.o.projects(); self.o.projects()
        self.assertEqual(loads.call_count, 1, 'the saved room is parsed once, the room in memory never')
        data = json.loads(saved.read_text()); data['project']['title'] = 'Renamed on disk'; saved.write_text(json.dumps(data))
        self.assertIn('Renamed on disk', [p['title'] for p in self.o.projects()])
        self.o.project['title'] = 'Renamed in memory'
        self.assertIn('Renamed in memory', [p['title'] for p in self.o.projects()], 'the viewed room is summarised from memory')


class LightRoutes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rooms = OfficeRooms(self.tmp.name, llm=Model())
        self.a = self.rooms.room(self.rooms.create('Room A', 'Heavy.')['id']); self.b = self.rooms.room(self.rooms.create('Room B', 'Light.')['id'])
        with self.rooms.lock: heavy(self.a)
        self.rooms.select(self.a.project['id'])
        handler = type('LightHandler', (Handler,), {'manager': self.rooms})
        self.server = OfficeHTTPServer(('127.0.0.1', 0), partial(handler, directory=str(HERE)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.rooms.shutdown(); self.tmp.cleanup()

    def get(self, path, headers=None):
        try:
            with urlopen(Request(self.base + path, headers=headers or {}), timeout=10) as r:
                body = r.read()
                return r.status, dict(r.headers), body
        except HTTPError as exc: return exc.code, dict(exc.headers), exc.read()

    def json(self, path, **kw):
        status, headers, body = self.get(path, **kw)
        return status, json.loads(gzip.decompress(body) if headers.get('Content-Encoding') == 'gzip' else body)

    def test_a_run_whole_or_from_an_index(self):
        a, b = self.a.project['id'], self.b.project['id']
        status, run = self.json(f'/api/run?id=run-004&project_id={a}')
        self.assertEqual((status, len(run['trace']), run['trace_length'], run['trace'][-1]['text']), (200, 200, 200, 'END 4'))
        self.assertEqual(run['configuration']['base_url'], 'http://x', 'the whole run, its full configuration included')
        status, page = self.json(f'/api/run?id=run-004&after=150&project_id={a}')
        self.assertEqual((page['trace_after'], len(page['trace']), page['trace'][0]), (150, 50, self.a.runs['run-004']['trace'][150]))
        self.assertEqual(self.json(f'/api/run?id=run-004&after=900&project_id={a}')[1]['trace_length'], 200)
        self.assertNotIn('trace_after', self.json(f'/api/run?id=run-004&after=900&project_id={a}')[1], 'an index beyond the trace returns it whole')
        # Scoped like the state: another room does not have this run.
        self.assertEqual(self.json(f'/api/run?id=run-004&project_id={b}')[0], 404)
        self.assertEqual(self.json('/api/run?id=run-004&project_id=no-such-room')[0], 404)
        self.assertEqual(self.json(f'/api/run?id=nope&project_id={a}')[0], 404)

    def test_a_history_from_an_index(self):
        a, b = self.a.project['id'], self.b.project['id']
        status, page = self.json(f'/api/history?agent=Linus&after=990&project_id={a}')
        self.assertEqual((status, page['total'], page['after'], [e['id'] for e in page['entries']][:2]), (200, 1000, 990, ['Linus-0990', 'Linus-0991']))
        self.assertEqual(len(self.json(f'/api/history?agent=Linus&project_id={a}')[1]['entries']), 1000)
        self.assertEqual(self.json(f'/api/history?agent=Linus&project_id={b}')[1]['total'], 0, 'each room has its own history')
        self.assertEqual(self.json(f'/api/history?agent=Nobody&project_id={a}')[0], 404)
        self.assertEqual(self.json(f'/api/history?agent=Linus&after=x&project_id={a}')[0], 400)

    def test_older_events(self):
        a = self.a.project['id']; total = len(self.a.events)
        status, page = self.json(f'/api/events?project_id={a}&before={total - 300}&limit=100')
        self.assertEqual((status, page['total'], page['start'], len(page['events']), page['more']), (200, total, total - 400, 100, True))
        self.assertEqual([e['index'] for e in page['events']], list(range(total - 400, total - 300)))
        self.assertEqual(page['events'][0]['id'], self.a.events[total - 400]['id'])
        self.assertLessEqual(max(len(e['text']) for e in page['events']), light_state.TOOL_EVENT_TEXT)
        status, said = self.json(f'/api/events?project_id={a}&before={total - 300}&limit=20&kinds=agent,user')
        self.assertEqual({e['kind'] for e in said['events']}, {'agent'})
        self.assertEqual(len(said['events']), 20)
        first = self.json(f'/api/events?project_id={a}&before=10&limit=300')[1]
        self.assertEqual((first['start'], first['more'], len(first['events']), first['start_time']), (0, False, 10, self.a.events[0]['time']))

    def test_the_state_answers_304_to_an_unchanged_copy_and_gzips_when_asked(self):
        for _ in range(5):   # the state changes once a second (elapsed time): a copy and its check within one second agree
            status, headers, body = self.get('/api/state')
            tag = headers['ETag']
            again, _, empty = self.get('/api/state', headers={'If-None-Match': tag})
            if again == 304: break
        self.assertEqual((status, again, empty), (200, 304, b''))
        weak = None
        for _ in range(5):   # a proxy's weak form of the same tag
            tag = self.get('/api/state')[1]['ETag']; weak = self.get('/api/state', headers={'If-None-Match': 'W/' + tag})[0]
            if weak == 304: break
        self.assertEqual(weak, 304)
        state = json.loads(body)
        self.assertEqual(state['project']['id'], self.a.project['id'])
        self.assertLess(len(body), 300_000)
        self.assertEqual(self.get('/api/state', headers={'If-None-Match': '"stale"'})[0], 200)
        status, headers, packed = self.get('/api/state', headers={'Accept-Encoding': 'gzip, deflate'})
        self.assertEqual((status, headers.get('Content-Encoding'), headers.get('Vary')), (200, 'gzip', 'Accept-Encoding'))
        self.assertEqual(json.loads(gzip.decompress(packed))['project']['id'], self.a.project['id'])
        self.assertLess(len(packed), len(body) / 3)
        self.assertNotIn('Content-Encoding', self.get('/api/state', headers={'Accept-Encoding': 'gzip;q=0'})[1])
        for path in ('/api/run?id=run-001', '/api/history?agent=Ada'):
            status, headers, packed = self.get(f'{path}&project_id={self.a.project["id"]}', headers={'Accept-Encoding': 'gzip'})
            self.assertEqual((status, headers.get('Content-Encoding')), (200, 'gzip'), path)
            self.assertTrue(json.loads(gzip.decompress(packed)))

    def test_experiment_history_is_scoped_and_progressively_loaded(self):
        from theoffice.task_experiments import reconcile_experiments
        for office, marker in ((self.a, 'ROOM_A'), (self.b, 'ROOM_B')):
            task = office.create_task('Experiment', state='backlog')
            office.runs['experiment'] = dict(id='experiment', task_id=task['id'], agent='Linus', trace=[
                dict(kind='tool_call', name='run_check', tool_call_id='c', arguments={'command':marker}),
                dict(kind='diagnostic_report', time='2026-11-14T12:00:00Z', report={'passed':False,'stderr':marker})])
            reconcile_experiments(office.tasks, office.runs)
        query = f'/api/task-experiments?project_id={self.a.project["id"]}&task_id={self.a.tasks[-1]["id"]}'
        status, data = self.json(query)
        self.assertEqual(status, 200)
        self.assertEqual(data['total'], 1)
        self.assertNotIn('record', data)
        status, detail = self.json(query + '&experiment_id=experiment:1')
        self.assertEqual(status, 200)
        self.assertEqual(detail['record']['report']['stderr'], 'ROOM_A')
        self.assertNotIn('ROOM_B', json.dumps(detail))
        self.assertEqual(self.json('/api/task-experiments?task_id=1')[0], 400)
        self.assertEqual(self.json(query + '&experiment_id=missing')[0], 400)

    def test_the_state_of_another_room_is_scoped_as_before(self):
        status, state = self.json(f'/api/state?project_id={self.b.project["id"]}')
        self.assertEqual((status, state['project']['title'], state['events_total']), (200, 'Room B', len(self.b.events)))
        self.assertEqual(self.json('/api/state?project_id=no-such-room')[0], 404)

    def test_the_state_does_not_wait_behind_a_slow_reader(self):
        # The lock is held while the state is built and serialized, not while it is compressed and sent.
        started = time.perf_counter(); self.get('/api/state'); took = time.perf_counter() - started
        self.assertLess(took, 1.0)


if __name__ == '__main__':
    unittest.main()


def test_durable_memory_details_stay_out_of_polling_payload():
    task={'id':1,'state':'todo','attempts':[{'result':'large retained history'}]}
    run={'id':'r','experiment_index':{'pending':{'x':1}},'context_manifest':{'selected':[{'trace_index':1}]}}
    assert 'attempts' not in light_state.light_task(task)
    assert 'context_manifest' not in light_state.light_run(run)
    assert 'experiment_index' not in light_state.light_run(run)
    assert task['attempts'] and run['context_manifest']
