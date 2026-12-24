"""Usage statistics per room and per teammate (0300): tokens summed over every model turn, tasks created and solved by
name, and the room's elapsed time without its pauses (and its closed spans)."""
import json
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch

import theoffice.usage_stats as usage_stats
from theoffice.engine import Office
from test_engine import response, call


class Usage:
    """A provider usage object (attributes and model_dump, as AbstractCore's providers may return)."""
    def __init__(self, **fields): self.__dict__.update(fields)
    def model_dump(self): return dict(self.__dict__)


def turn(text='', calls=None, usage=None):
    reply = response(text, calls)
    if usage is not None: reply.usage = usage
    return reply


class Script:
    """A model that answers each agent from its own script; a run asking past its script gets a plain final answer."""
    def __init__(self, **scripts): self.scripts = {k: list(v) for k, v in scripts.items()}; self.lock = threading.Lock()
    def generate(self, *args, **kwargs):
        name = str(kwargs.get('system_prompt', '')).split(',')[0].removeprefix('You are ').strip()
        with self.lock: queue = self.scripts.get(name) or []
        return queue.pop(0) if queue else turn('Done.')


def settle(office, rid, limit=15):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        run = office.runs[rid]
        if run['status'] not in ('queued', 'running') and not office.agents[run['agent']]['busy']: return run
        time.sleep(.01)
    raise AssertionError('run did not settle: ' + json.dumps(office.runs[rid].get('error')))


def test_tokens_sum_over_every_turn_of_a_run_and_into_the_room(tmp_path):
    # Three turns: a dict with prompt/completion names, an object with input/output names, and a turn without usage.
    model = Script(Theo=[turn(calls=[call('project_info')], usage={'prompt_tokens': 1200, 'completion_tokens': 80, 'total_tokens': 1280}),
                         turn(calls=[call('project_info')], usage=Usage(input_tokens=1500, output_tokens=40)),
                         turn('All set.')])
    office = Office(tmp_path, llm=model); office.new_project('Tokens')
    run = settle(office, office.start_chat('Theo', 'Look at the board.'))
    assert run['status'] == 'completed', run.get('error')
    assert run['usage'] == {'input_tokens': 2700, 'output_tokens': 120, 'turns': 3}
    assert run['provider_usage'] == {'input_tokens': 1500, 'output_tokens': 40}   # still the last turn that reported usage
    usage = office.project['usage']
    assert (usage['input_tokens'], usage['output_tokens'], usage['turns']) == (2700, 120, 3)
    assert usage['agents']['Theo'] == {'input_tokens': 2700, 'output_tokens': 120, 'turns': 3, 'runs': 1}
    # A second run adds to the running totals instead of replacing them.
    model.scripts['Theo'] = [turn('Nothing new.', usage={'input_tokens': 300, 'output_tokens': 7})]
    second = settle(office, office.start_chat('Theo', 'Anything else?'))
    assert second['usage'] == {'input_tokens': 300, 'output_tokens': 7, 'turns': 1}
    assert office.project['usage']['agents']['Theo'] == {'input_tokens': 3000, 'output_tokens': 127, 'turns': 4, 'runs': 2}
    saved = json.loads((office.workspace / '.office.json').read_text())
    assert saved['project']['usage']['input_tokens'] == 3000 and saved['usage_version'] == 1
    office.pool.shutdown()


def test_each_teammate_has_their_own_tokens_and_the_state_shows_them(tmp_path):
    model = Script(Theo=[turn('Planned.', usage={'prompt_tokens': 900, 'completion_tokens': 60})],
                   Ada=[turn(calls=[call('project_info')], usage={'input_tokens': 400, 'output_tokens': 25}), turn('Sketched.', usage={'input_tokens': 500, 'output_tokens': 35})])
    office = Office(tmp_path, llm=model); office.new_project('Team')
    settle(office, office.start_chat('Theo', 'Plan.')); settle(office, office.start_chat('Ada', 'Sketch.'))
    state = office.snapshot()
    agents = {a['name']: a['usage'] for a in state['agents']}
    assert (agents['Theo']['input_tokens'], agents['Theo']['output_tokens'], agents['Theo']['runs']) == (900, 60, 1)
    assert (agents['Ada']['input_tokens'], agents['Ada']['output_tokens'], agents['Ada']['turns'], agents['Ada']['runs']) == (900, 60, 2, 1)
    assert agents['Linus'] == {'input_tokens': 0, 'output_tokens': 0, 'turns': 0, 'runs': 0, 'tasks_created': 0, 'tasks_solved': 0}
    assert (state['project']['usage']['input_tokens'], state['project']['usage']['output_tokens']) == (1800, 120)
    listed = next(p for p in state['projects'] if p['id'] == office.project['id'])
    assert listed['usage']['agents']['Ada']['input_tokens'] == 900 and listed['usage']['input_tokens'] == 1800
    assert isinstance(state['project']['elapsed_seconds'], int) and isinstance(listed['elapsed_seconds'], int)
    office.pool.shutdown()


def test_a_check_in_is_the_checkers_turn_not_the_runs(tmp_path):
    # Linus repeats the same analysis twice, so Theo checks in (0070); Theo's answer costs Theo's tokens.
    analysis = 'The collision check runs before the movement update, so the player passes through the wall when a frame is long.'
    read = lambda i: dict(name='read_file', arguments={'path': 'game.js'}, call_id=f'read{i}')
    owner = [turn(analysis, [read(1)], {'prompt_tokens': 100, 'completion_tokens': 10}), turn(analysis + ' Checking again.', [read(2)], {'prompt_tokens': 100, 'completion_tokens': 10}),
             turn(calls=[call('report_progress',status='ready',summary='Game task completed.',next_step='Review the task.')], usage={'prompt_tokens': 100, 'completion_tokens': 10})]
    class Model:
        def generate(self, *args, **kwargs):
            if 'checking in on' in kwargs.get('system_prompt', ''): return turn('continue', usage={'prompt_tokens': 40, 'completion_tokens': 2})
            return owner.pop(0) if owner else turn('Done.')
    office = Office(tmp_path, llm=Model()); office.new_project('Check-in')
    office.path('game.js').write_text('export function step() {}\n')
    task = office.create_task('Build the game', owner='Linus', state='backlog'); task['state'] = 'ongoing'
    run = settle(office, office._start(office.agents['Linus'], 'TASK: build it', 'task', task['id'])['id'])
    assert [e['agent'] for e in run['trace'] if e['kind'] == 'checkin'] == ['Theo']
    assert run['usage'] == {'input_tokens': 300, 'output_tokens': 30, 'turns': 3}
    usage = office.project['usage']
    assert usage['agents']['Theo'] == {'input_tokens': 40, 'output_tokens': 2, 'turns': 1, 'runs': 0}
    assert usage['agents']['Linus'] == {'input_tokens': 300, 'output_tokens': 30, 'turns': 3, 'runs': 1}
    assert (usage['input_tokens'], usage['output_tokens'], usage['turns']) == (340, 32, 4)
    office.pool.shutdown(); office.preview_sites.shutdown()


def test_tasks_created_and_solved_by_name(tmp_path):
    from theoffice.server import Handler, OfficeHTTPServer
    model = Script(Theo=[turn(calls=[call('create_task', title='Moor palette', owner='Ada', deliverable_type='design', context='Colours for the moor.')]),
                         turn(calls=[call('create_task', title='Research save formats', owner='Mara', deliverable_type='document', context='Compare three.')]),
                         turn('Planned.')])
    office = Office(tmp_path, llm=model); office.new_project('Board')
    settle(office, office.start_chat('Theo', 'Plan the first work.'))
    palette, research = (next(t for t in office.tasks if t['title'] == title) for title in ('Moor palette', 'Research save formats'))
    assert palette['created_by'] == research['created_by'] == 'Theo'
    # The + Task dialog: the customer.
    Handler.office = office
    server = OfficeHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(tmp_path)))
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        request = urllib.request.Request(f'http://127.0.0.1:{server.server_port}/api/task', data=json.dumps({'project_id': office.project['id'], 'title': 'Add a sound toggle', 'owner': 'Linus', 'state': 'backlog'}).encode(),
                                         headers={'Content-Type': 'application/json'})
        mine = json.load(urllib.request.urlopen(request))['result']
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert office.task(mine['id'])['created_by'] == 'customer'
    automatic = office.create_task('Follow-up', owner='Linus', state='backlog')
    assert automatic['created_by'] == 'office'
    # Ada's palette done (completed by the team), research cancelled, the customer's task done then reopened.
    palette.update(state='done', accepted_by='team'); research.update(state='cancelled'); office._save()
    assert palette['solved_by'] == 'Ada' and 'solved_by' not in research
    office.task(mine['id'])['state'] = 'done'; office._save(); assert office.task(mine['id'])['solved_by'] == 'Linus'
    office.task(mine['id'])['state'] = 'review'; office._save(); assert 'solved_by' not in office.task(mine['id'])
    state = office.snapshot(); usage = state['project']['usage']; agents = {a['name']: a['usage'] for a in state['agents']}
    assert (usage['tasks_created'], usage['tasks_solved'], usage['tasks_open'], usage['tasks_cancelled']) == (4, 1, 2, 1)
    assert usage['created_by'] == {'Theo': 2, 'customer': 1, 'office': 1}
    assert (agents['Theo']['tasks_created'], agents['Theo']['tasks_solved']) == (2, 0)
    assert (agents['Ada']['tasks_created'], agents['Ada']['tasks_solved']) == (0, 1)
    assert (agents['Linus']['tasks_created'], agents['Linus']['tasks_solved']) == (0, 0)
    listed = next(p for p in state['projects'] if p['id'] == office.project['id'])   # the office's list of rooms says the same
    assert (listed['usage']['tasks_created'], listed['usage']['tasks_solved'], listed['usage']['tasks_open']) == (4, 1, 2)
    assert (listed['usage']['agents']['Theo']['tasks_created'], listed['usage']['agents']['Ada']['tasks_solved']) == (2, 1)
    office.pool.shutdown()


class Clock:
    """Frozen time for the engine's stamps (engine.now) and the elapsed computation (usage_stats.datetime)."""
    def __init__(self): self.at = datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)
    def advance(self, **delta): self.at += timedelta(**delta)
    def __enter__(self):
        clock = self
        class Frozen(datetime):
            @classmethod
            def now(cls, tz=None): return clock.at
        self.patches = [patch('theoffice.engine.now', lambda: clock.at.isoformat(timespec='seconds')), patch('theoffice.usage_stats.datetime', Frozen)]
        for p in self.patches: p.start()
        return self
    def __exit__(self, *exc):
        for p in self.patches: p.stop()


def test_elapsed_time_excludes_pauses(tmp_path):
    with Clock() as clock:
        office = Office(tmp_path, llm=Script()); office.new_project('Clock')
        clock.advance(minutes=10); office.pause_project()
        assert office.project['pause_log'] == [{'from': '2026-11-10T09:10:00+00:00'}]   # open while paused
        clock.advance(minutes=30)
        assert office.snapshot()['project']['elapsed_seconds'] == 600   # frozen while paused
        office.resume_project(); clock.advance(minutes=5)
        state = office.snapshot()
        assert state['project']['elapsed_seconds'] == 900
        assert next(p for p in state['projects'] if p['id'] == office.project['id'])['elapsed_seconds'] == 900
        assert office.project['pause_log'] == [{'from': '2026-11-10T09:10:00+00:00', 'to': '2026-11-10T09:40:00+00:00'}]
        office.pause_project(); clock.advance(hours=2)
        assert office.snapshot()['project']['elapsed_seconds'] == 900   # an open pause runs to now
        office.pool.shutdown()


def test_a_closed_room_stops_its_clock(tmp_path):
    with Clock() as clock:
        office = Office(tmp_path, llm=Script()); office.new_project('Closing')
        clock.advance(minutes=20); office.close_project(); clock.advance(hours=3)
        assert office.snapshot()['project']['elapsed_seconds'] == 1200
        listed = next(p for p in office.projects() if p['id'] == office.project['id'])
        assert listed['elapsed_seconds'] == 1200 and listed['status'] == 'closed'
        office.reopen_project(); clock.advance(minutes=5)
        assert office.snapshot()['project']['elapsed_seconds'] == 1500   # the closed hours never count
        assert office.project['pause_log'][-1] == {'from': '2026-11-10T09:20:00+00:00', 'to': '2026-11-10T12:20:00+00:00', 'kind': 'closed'}
        office.pool.shutdown()


def test_a_room_saved_before_usage_stats_is_rebuilt_once_on_load(tmp_path):
    office = Office(tmp_path, llm=Script()); office.new_project('Old room'); pid = office.project['id']
    office.pool.shutdown()
    path = tmp_path / pid / '.office.json'; data = json.loads(path.read_text())
    data.pop('usage_version'); data['project'].pop('usage'); data['project'].pop('pause_log')
    data['project'].update(paused_at='2026-11-10T08:00:00+00:00')
    base = dict(status='completed', cancel=False, error='', trace=[], kind='chat')
    data['runs'] = {
        # An older run kept only its last turn's usage: a lower bound over its three steps.
        'r1': dict(base, id='r1', agent='Linus', created='2026-11-10T07:00:00+00:00', finished='2026-11-10T07:10:00+00:00', steps=3, provider_usage={'prompt_tokens': 4000, 'completion_tokens': 300}),
        # Theo's planning run, which recorded the tasks it created.
        'r2': dict(base, id='r2', agent='Theo', created='2026-11-10T07:20:00+00:00', finished='2026-11-10T07:25:00+00:00', steps=1, provider_usage={'input_tokens': 2000, 'output_tokens': 100}, created_task_ids=[1]),
        # Riley answering a question meanwhile: a conversation cannot create tasks, so it never makes her a creator.
        'r3': dict(base, id='r3', agent='Riley', kind='dm', created='2026-11-10T07:01:00+00:00', finished='2026-11-10T07:30:00+00:00', steps=0),
    }
    task = lambda tid, **fields: dict(dict(id=tid, title=f'Task {tid}', owner='Linus', state='todo', created='2026-11-10T06:00:00+00:00', modified='2026-11-10T06:00:00+00:00', parent=None, dependencies=[], version=0), **fields)
    data['tasks'] = [task(1, owner='Ada', state='done', modified='2026-11-10T07:40:00+00:00'),
                     task(2, title='Respond to customer feedback: Game', owner='Theo', feedback_for=1),
                     task(3, owner='Mara', escalation_for=1, peer_review=True),
                     task(4, parent=1),
                     task(5, created='2026-11-10T07:05:00+00:00'),   # while only Linus's r1 was under way
                     task(6, state='cancelled')]                      # while nobody worked: the + Task dialog
    path.write_text(json.dumps(data))
    loaded = Office(tmp_path, llm=Script()); loaded.open_project(pid)
    usage = loaded.project['usage']
    assert (usage['input_tokens'], usage['output_tokens'], usage['turns']) == (6000, 400, 4)
    assert usage['approximate'] is True and usage['rebuilt'] == {'runs': 2, 'approximate_runs': 1}
    assert usage['agents']['Linus'] == {'input_tokens': 4000, 'output_tokens': 300, 'turns': 3, 'runs': 1, 'approximate': True}
    assert usage['agents']['Theo'] == {'input_tokens': 2000, 'output_tokens': 100, 'turns': 1, 'runs': 1}
    creators = {t['id']: t['created_by'] for t in loaded.tasks}
    assert creators == {1: 'Theo', 2: 'customer', 3: 'office', 4: 'Ada', 5: 'Linus', 6: 'customer'}
    assert all(t['created_by_inferred'] for t in loaded.tasks)
    done = loaded.task(1); assert (done['solved_by'], done['solved_at']) == ('Ada', '2026-11-10T07:40:00+00:00')
    assert loaded.project['pause_log'] == [{'from': '2026-11-10T08:00:00+00:00'}]
    state = loaded.snapshot()
    assert state['project']['usage']['approximate'] is True
    assert {a['name']: a['usage']['tasks_created'] for a in state['agents']} == {'Theo': 1, 'Ada': 1, 'Linus': 1, 'Mara': 0, 'Riley': 0, 'Cleo': 0}
    loaded.pool.shutdown()
    # Once: the rebuilt totals are the room's records now, and a later load keeps them as they are.
    saved = json.loads(path.read_text()); assert saved['usage_version'] == 1
    saved['project']['usage']['input_tokens'] = 6001; path.write_text(json.dumps(saved))
    again = Office(tmp_path, llm=Script()); again.open_project(pid)
    assert again.project['usage']['input_tokens'] == 6001
    again.pool.shutdown()


def test_turn_tokens_reads_both_names_and_ignores_the_rest():
    assert usage_stats.turn_tokens({'prompt_tokens': 10, 'completion_tokens': 2}) == (10, 2)
    assert usage_stats.turn_tokens(SimpleNamespace(input_tokens=7, output_tokens=3)) == (7, 3)
    assert usage_stats.turn_tokens({'input_tokens': 0, 'prompt_tokens': 9}) == (9, 0)
    assert usage_stats.turn_tokens(None) == (0, 0)
    assert usage_stats.turn_tokens({'prompt_tokens': True, 'completion_tokens': '5'}) == (0, 0)
    assert usage_stats.turn_tokens('namespace(prompt_tokens=4)') == (0, 0)


def test_a_paused_rooms_elapsed_time_never_loses_a_second_to_rounding():
    # Stamps are whole seconds and now() is not: 7.xxx s since creation minus 4.xxx s of pause must stay 3 s, at every
    # microsecond (a float difference gave 2 for some, and the paused clock jumped back a second).
    project = {'created': '2026-11-10T23:09:49+00:00', 'paused_at': '2026-11-10T23:09:52+00:00', 'pause_log': [{'from': '2026-11-10T23:09:52+00:00'}]}
    ends = [datetime(2026, 11, 10, 23, 9, 56, micro, tzinfo=timezone.utc) for micro in range(0, 1_000_000, 997)]
    assert {usage_stats.elapsed_seconds(project, end) for end in ends} == {3}
