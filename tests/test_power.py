"""No power: when the model service cannot be reached, the room goes dark and runs wait instead of failing.
Never on a slow request, a timeout, a rate limit or a rejected request."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.power import Power, is_outage_error

UNREACHABLE = 'API error: [Errno 51] Network is unreachable'


def response(content='Done.'):
    return SimpleNamespace(content=content, tool_calls=[], finish_reason='stop', metadata={})


class Model:
    """Raises the given exceptions in order, then answers."""
    def __init__(self, *errors):
        self.errors = list(errors); self.calls = 0
    def generate(self, *args, **kwargs):
        self.calls += 1
        if self.errors: raise self.errors.pop(0)
        if any('TASK:' in m.get('content','') for m in kwargs.get('messages',[]) if isinstance(m.get('content'),str)):
            return SimpleNamespace(content='', tool_calls=[dict(name='report_progress',arguments=dict(status='ready',summary='Task completed.',next_step='Review the task.'),call_id='ready')],finish_reason='stop',metadata={})
        return response()


class Classification(unittest.TestCase):
    def test_only_connection_failures_are_outages(self):
        for text in (UNREACHABLE, 'API error: [Errno 64] Host is down', 'Connection refused', '[Errno 61] Connection refused', 'Failed to establish a new connection', 'connect timeout'):
            with self.subTest(text=text): self.assertTrue(is_outage_error(text))
        for text in ('Provider timed out', 'timed out after 90.0s', 'HTTP Error 429: Too Many Requests', 'OpenAI-compatible server API error (400): context',
                     'server error 500', 'Claude called a tool AIRelays did not define', 'Stopped by user.'):
            with self.subTest(text=text): self.assertFalse(is_outage_error(text))


class Probing(unittest.TestCase):
    def test_host_down_waits_only_when_probe_confirms_it(self):
        for reachable in (True,False):
            power=Power(probe=lambda url,headers: reachable)
            self.assertEqual(power.report_failure('http://x/v1','X','API error: [Errno 64] Host is down'),not reachable)
            self.assertEqual(power.is_down('http://x/v1'),not reachable)

    def test_a_probe_confirms_an_outage_and_its_end(self):
        answers = [False, False, True]
        power = Power(probe=lambda url, headers: answers.pop(0), probe_every=.02)
        self.assertFalse(power.report_failure('http://x/v1', 'X', 'HTTP Error 429: Too Many Requests'))   # not even probed
        self.assertEqual(answers, [False, False, True])
        self.assertTrue(power.report_failure('http://x/v1', 'X', UNREACHABLE))
        self.assertTrue(power.is_down('http://x/v1'))
        status = power.status([('http://x/v1', 'X', ['Linus', 'Ada'])])
        self.assertEqual((status['dark'], status['affected'], status['endpoint']), (True, ['Ada', 'Linus'], dict(name='X', base_url='http://x/v1')))
        self.assertIn('cannot be reached: API error: [Errno 51]', status['reason'])
        waited = power.wait('http://x/v1', 'X')
        self.assertFalse(power.is_down('http://x/v1')); self.assertEqual(answers, []); self.assertGreater(waited, 0)
        self.assertFalse(power.status([('http://x/v1', 'X', ['Linus'])])['dark'])

    def test_a_server_that_answers_an_error_is_up(self):
        from urllib.error import HTTPError
        from theoffice.power import http_probe
        from unittest.mock import patch
        with patch('theoffice.power.urlopen', side_effect=HTTPError('u', 401, 'Unauthorized', {}, None)):
            self.assertTrue(http_probe('http://x/v1', {}))
        with patch('theoffice.power.urlopen', side_effect=OSError(51, 'Network is unreachable')):
            self.assertFalse(http_probe('http://x/v1', {}))

    def test_a_timeout_is_an_outage_only_when_the_server_no_longer_answers(self):
        from theoffice.power import is_timeout_error
        for text in ('openai-compatible API error: timed out', 'Provider timed out', 'ReadTimeout: read timeout=30'):
            with self.subTest(text=text): self.assertTrue(is_timeout_error(text))
        self.assertFalse(is_timeout_error('connect timeout'))   # already an outage error
        for reachable in (True, False):
            probes = []
            power = Power(probe=lambda url, headers: probes.append(url) or reachable)
            self.assertEqual(power.report_failure('http://x/v1', 'X', 'openai-compatible API error: timed out'), not reachable)
            self.assertEqual((power.is_down('http://x/v1'), probes), (not reachable, ['http://x/v1']))

    def test_a_stopped_run_stops_waiting(self):
        power = Power(probe=lambda url, headers: False, probe_every=.01)
        power.report_failure('http://x/v1', 'X', UNREACHABLE)
        with self.assertRaises(InterruptedError): power.wait('http://x/v1', 'X', should_stop=lambda: True)


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def office(self, model, probes):
        self.o = Office(self.tmp.name, llm=model); self.o.new_project('Game')
        self.o.power = Power(probe=lambda url, headers: probes.pop(0), probe_every=.02)
        self.t = self.o.create_task('Build it', owner='Linus', state='backlog'); self.t['state'] = 'ongoing'
        return self.o

    def owner_run(self, kind='task'):
        run = self.o._start(self.o.agents['Linus'], 'TASK: build it', kind, self.t['id'])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (run['status'] in ('queued', 'running') or self.o.agents['Linus']['busy']): time.sleep(.005)
        return run

    def test_an_outage_holds_the_run_and_the_room_goes_dark_until_power_returns(self):
        model = Model(ConnectionError(UNREACHABLE))
        probes = [False, False, True]
        self.office(model, probes); run = self.owner_run()
        self.assertEqual((run['status'], model.calls), ('completed', 2), run.get('error'))
        kinds = [e['kind'] for e in run['trace']]
        self.assertIn('outage_wait', kinds); self.assertIn('outage_end', kinds)
        power_events = [e for e in self.o.events if e['kind'] == 'power']
        self.assertEqual([e['text'][:9] for e in power_events], ['No power:', 'Power is '])
        self.assertNotIn('orchestration_recovery', self.t)   # no recovery attempt spent on the outage
        self.assertFalse(self.o.snapshot()['power']['dark'])

    def test_the_state_says_dark_with_the_reason_while_the_run_waits(self):
        model = Model(ConnectionError(UNREACHABLE))
        probes = [False] + [False] * 50 + [True]
        self.office(model, probes)
        run = self.o._start(self.o.agents['Linus'], 'TASK: build it', 'task', self.t['id'])
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not self.o.snapshot()['power']['dark']: time.sleep(.005)
        power = self.o.snapshot()['power']
        self.assertTrue(power['dark']); self.assertIn('cannot be reached', power['reason']); self.assertEqual(power['affected'], ['Ada', 'Cleo', 'Linus', 'Mara', 'Riley', 'Theo'])
        while time.monotonic() < deadline and run.get('activity') != 'Waiting for the model service (no power)': time.sleep(.005)
        self.assertEqual(run['activity'], 'Waiting for the model service (no power)')
        self.assertIsNone(self.o.audit_board())   # nothing to audit in the dark
        probes[:] = [True]
        self.assertFalse(self.o.probe_power()['dark'])   # the customer's Restart button
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.005)
        self.assertEqual(run['status'], 'completed', run.get('error'))

    def test_slow_or_rejected_requests_never_darken_the_room(self):
        # A timeout is probed (the server could have gone away mid-request); it answers, so the room stays lit.
        for error, answers in ((TimeoutError('Provider timed out'), [True] * 4), (RuntimeError('HTTP Error 429: Too Many Requests'), [])):
            with self.subTest(error=str(error)):
                probes = list(answers)
                model = Model(error, error)
                self.office(model, probes); run = self.owner_run()
                self.assertNotEqual(run['status'], 'completed') if '429' in str(error) else None
                self.assertFalse(self.o.snapshot()['power']['dark']); self.assertLess(len(probes), len(answers) or 1)
                self.assertFalse(any(e['kind'] == 'power' for e in self.o.events))
                self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
        self.o = Office(self.tmp.name, llm=Model()); self.o.new_project('X')   # for tearDown


if __name__ == '__main__':
    unittest.main()


class Watching(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Model()); self.o.new_project('Game')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_the_watcher_darkens_a_room_whose_endpoint_never_answered_and_relights_it(self):
        probes = [False]
        self.o.power = Power(probe=lambda url, headers: probes.pop(0), probe_every=.02)
        self.o.power_watch_once()
        self.assertTrue(self.o.snapshot()['power']['dark'])
        probes[:] = [True, True]; self.o.power_watch_once()
        self.assertFalse(self.o.snapshot()['power']['dark'])
        self.o.power_watch_once()   # up endpoints are not probed again
        self.assertEqual(probes, [True])

    def test_a_key_protected_endpoint_without_a_key_is_not_probed(self):
        probes = []
        self.o.power = Power(probe=lambda url, headers: probes.append(headers) or True, probe_every=.02)
        endpoint = next(e for e in self.o.config['endpoints'] if e['id'] == self.o.effective_config()['endpoint_id'])
        endpoint['auth_required'] = True
        self.o.power_watch_once(); self.assertEqual(probes, [])
        self.o.endpoint_keys[(endpoint['id'], endpoint['base_url'])] = 'secret'
        self.o.power_watch_once(); self.assertEqual(probes, [{'Authorization': 'Bearer secret'}])

    def test_a_recovery_that_stopped_in_an_outage_does_not_count(self):
        t = self.o.create_task('Build it', owner='Linus', state='backlog')
        self.o.runs['r'] = dict(id='r', agent='Linus', kind='task', task_id=t['id'], task_version=t['version'], status='failed', error=UNREACHABLE, cancel=False)
        t['orchestration_recovery'] = dict(status='failed', reason='owner', attempts=1, retryable=False, error=UNREACHABLE, task_version=t['version'])
        started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, **kw: started.append((a['name'], kind, task_id)) or dict(id='x', status='queued')
        self.o.recover_orchestration()
        self.assertNotIn('orchestration_recovery', t) if not started else None
        self.assertTrue(any(e['kind'] == 'power' and 'does not count' in e['text'] for e in self.o.events))
        self.assertEqual(t['orchestration_recovery_history'][-1]['error'], UNREACHABLE)
        self.assertEqual([x[:2] for x in started], [('Theo', 'orchestration')])


BROWNOUT = ('OpenAI-compatible server API error (400): {"error": "Engine protocol predict request returned 400: '
            '{\\"error\\":{\\"code\\":400,\\"message\\":\\"request (9237 tokens) exceeds the available context size (8192 tokens), try increasing it\\"}}"}')


class Brownout(unittest.TestCase):
    def test_a_too_small_context_window_is_low_power_not_an_outage_nor_a_normal_failure(self):
        from theoffice.power import is_brownout_error, is_power_error
        self.assertEqual(is_brownout_error(BROWNOUT), (9237, 8192)); self.assertTrue(is_power_error(BROWNOUT))
        self.assertIsNone(is_brownout_error('Context capacity check: estimated input 102108 exceeds the 101632-token input budget'))
        self.assertFalse(is_outage_error(BROWNOUT))

    def test_low_power_ends_when_the_loaded_window_covers_the_need_or_on_a_manual_probe(self):
        windows = [8192]
        power = Power(probe=lambda url, headers: True, probe_every=.02, capacity=lambda url, headers: windows[0])
        self.assertTrue(power.report_failure('http://x/v1', 'X', BROWNOUT))
        status = power.status([('http://x/v1', 'X', ['Linus'])])
        self.assertEqual((status['dark'], status['kind'], status['context_tokens'], status['needed_tokens']), (True, 'brownout', 8192, 9237))
        self.assertIn('loaded context window is 8,192 tokens', status['reason']); self.assertIn('need about 9,237', status['reason'])
        self.assertFalse(power.probe('http://x/v1', 'X'))            # still 8192: still low
        windows[0] = 118016
        self.assertTrue(power.probe('http://x/v1', 'X'))             # reloaded with a real window: up
        self.assertFalse(power.status([('http://x/v1', 'X', ['Linus'])])['dark'])
        other = Power(probe=lambda url, headers: True, probe_every=.02, capacity=lambda url, headers: None)   # not LM Studio
        other.report_failure('http://y/v1', 'Y', BROWNOUT)
        self.assertFalse(other.probe('http://y/v1', 'Y'))            # cannot see the window: waits for the customer
        self.assertTrue(other.probe('http://y/v1', 'Y', manual=True))


class DiagnosisRetry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Model()); self.o.new_project('Game')
        self.t = self.o.create_task('Build it', owner='Linus', state='backlog')
        self.started = []
        self.o._start = lambda a, prompt, kind, task_id=None, extra=None, **kw: self.started.append((a['name'], kind, task_id)) or dict(id='x', status='queued')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def manager_failed(self, seconds_ago, error='OpenAI-compatible server API error (400): server error'):
        from datetime import datetime, timedelta, timezone
        v = self.t['version']
        self.o.runs['owner'] = dict(id='owner', agent='Linus', kind='task', task_id=self.t['id'], task_version=v, status='failed', error='Provider timed out', cancel=False)
        finished = (datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).isoformat(timespec='seconds')
        self.o.runs['manager'] = dict(id='manager', agent='Theo', kind='orchestration', task_id=self.t['id'], task_version=v, status='failed', error=error, cancel=False, finished=finished)
        self.t['orchestration_recovery'] = dict(status='failed', reason='owner', task_version=v, attempts=1, error=error)

    def test_a_diagnosis_that_failed_on_the_provider_is_tried_again_after_the_cooldown(self):
        from theoffice.collaboration_policy import DIAGNOSIS_RETRY_AFTER
        self.manager_failed(10); self.o.recover_orchestration()
        self.assertEqual(self.started, [])                                   # too soon
        self.manager_failed(DIAGNOSIS_RETRY_AFTER + 1); self.o.recover_orchestration()
        self.assertEqual(self.started, [('Theo', 'orchestration', self.t['id'])])
        self.assertEqual(self.t['orchestration_recovery']['attempts'], 2)

    def test_a_diagnosis_that_failed_for_low_power_does_not_count(self):
        self.manager_failed(1, error=BROWNOUT); self.o.recover_orchestration()
        self.assertEqual(self.started, [('Theo', 'orchestration', self.t['id'])])
        self.assertEqual(self.t['orchestration_recovery']['attempts'], 1)   # the brownout record was forgiven first
        self.assertTrue(any(e['kind'] == 'power' and 'does not count' in e['text'] for e in self.o.events))


class SmallWindow(unittest.TestCase):
    """The office's own capacity check refuses everything when the model was loaded with a tiny window: that is low power too."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_a_tiny_window_holds_the_run_until_the_model_is_reloaded_then_the_budget_follows(self):
        from theoffice.power import is_small_window_error
        self.assertEqual(is_small_window_error('Context capacity check: estimated input 11627 exceeds the 0-token input budget for this endpoint/model.'), (11627, 0))
        self.assertIsNone(is_small_window_error('Context capacity check: estimated input 102108 exceeds the 101632-token input budget'))
        windows = [8192]
        self.o = Office(self.tmp.name, llm=Model()); self.o.new_project('Game')
        self.o.power = Power(probe=lambda url, headers: True, probe_every=.02, capacity=lambda url, headers: windows[0])
        cfg = self.o.effective_config(); endpoint = next(e for e in self.o.config['endpoints'] if e['id'] == cfg['endpoint_id'])
        endpoint['model_context_capacities'] = {cfg['model']: dict(tokens=8192, source='loaded instance')}
        self.o.discover_models = lambda eid: endpoint['model_context_capacities'].update({cfg['model']: dict(tokens=windows[0], source='loaded instance')})
        t = self.o.create_task('Build it', owner='Linus', state='backlog'); t['state'] = 'ongoing'
        with self.o.lock: run = self.o._start(self.o.agents['Linus'], 'TASK: build it', 'task', t['id'])
        self.assertEqual(run['configuration']['context_tokens'], 8192)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not self.o.snapshot()['power']['dark']: time.sleep(.005)
        power = self.o.snapshot()['power']
        self.assertEqual((power['kind'], power['context_tokens']), ('brownout', 8192)); self.assertIn('loaded context window is 8,192 tokens', power['reason'])
        windows[0] = 118016
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)
        self.assertEqual(run['status'], 'completed', run.get('error'))
        self.assertEqual(run['configuration']['context_tokens'], 118016)           # the budget followed the reload
        self.assertFalse(self.o.snapshot()['power']['dark']); self.assertNotIn('orchestration_recovery', t)


# A routing proxy in front of a stopped inferencer: the proxy answers (its listing and health check say OK) but every
# request to the model is refused. The room goes dark, runs wait, and only a request to the model ends the outage.
STRATA = ('OpenAI-compatible server API error (503): Another Strata Control model operation is in progress. '
          '[http://192.168.1.7:8086/v1/chat/completions]')


class Unavailable(unittest.TestCase):
    def test_a_server_that_says_it_cannot_serve_is_a_power_error(self):
        from theoffice.power import is_unavailable_error, is_power_error
        for text in (STRATA, 'HTTP Error 503: Service Unavailable', 'OpenAI-compatible server API error (503): loading model'):
            with self.subTest(text=text): self.assertTrue(is_unavailable_error(text)); self.assertTrue(is_power_error(text))
        # A gateway's 502 relays an upstream's ordinary refusal (here a tool it did not define): not an outage.
        for text in ('OpenAI-compatible server API error (502): Claude called a tool AIRelays did not define (`edit_file`)', '502 Bad Gateway',
                     'server error 500', 'OpenAI-compatible server API error (400): context', 'HTTP Error 429: Too Many Requests',
                     'timed out after 90.0s', 'retried 503 ms later', 'Stopped by user.'):
            with self.subTest(text=text): self.assertFalse(is_unavailable_error(text))
        self.assertFalse(is_outage_error(STRATA))   # the connection itself worked

    def test_the_room_goes_dark_at_once_and_only_a_served_request_relights_it(self):
        listing = []; served = [False, True]; models = []
        power = Power(probe=lambda url, headers: listing.append(url) or True, probe_every=.02,
                      serve=lambda url, headers, model: models.append(model) or served.pop(0))
        self.assertTrue(power.report_failure('http://x/v1', 'Forge', STRATA, model='qwen'))
        self.assertTrue(power.is_down('http://x/v1')); self.assertEqual(listing, [])   # no probe needed: the server said so
        status = power.status([('http://x/v1', 'Forge', ['Theo'])])
        self.assertEqual((status['dark'], status['kind']), (True, 'outage'))
        self.assertIn('answers but serves no model: OpenAI-compatible server API error (503)', status['reason'])
        power.wait('http://x/v1', 'Forge')
        self.assertFalse(power.is_down('http://x/v1')); self.assertEqual((models, listing, served), (['qwen', 'qwen'], [], []))
        self.assertNotIn('unavailable', power.record('http://x/v1'))
        self.assertFalse(power.status([('http://x/v1', 'Forge', ['Theo'])])['dark'])

    def test_waiting_runs_share_one_model_probe_per_interval(self):
        calls = []
        power = Power(probe=lambda url, headers: True, probe_every=60, serve=lambda url, headers, model: calls.append(model) or False)
        power.report_failure('http://x/v1', 'Forge', STRATA, model='qwen')
        for _ in range(5): self.assertFalse(power.probe('http://x/v1', 'Forge'))
        self.assertEqual(calls, [])   # the failure itself was the last look at the model
        power.probe('http://x/v1', 'Forge', manual=True); self.assertEqual(calls, ['qwen'])   # the customer's Restart button always asks

    def test_the_model_probe_is_a_one_token_request_to_that_model(self):
        import json
        from urllib.error import HTTPError
        from unittest.mock import patch, MagicMock
        from theoffice.power import serve_probe
        sent = []
        def answer(code):
            def urlopen(request, timeout):
                sent.append((request.full_url, json.loads(request.data)))
                if code: raise HTTPError(request.full_url, code, 'x', {}, None)
                return MagicMock()
            return urlopen
        for code, up in ((None, True), (503, False), (502, True), (400, True), (401, True)):
            with self.subTest(code=code), patch('theoffice.power.urlopen', side_effect=answer(code)):
                self.assertEqual(serve_probe('http://x/v1/', {}, 'qwen'), up)
        self.assertEqual(sent[0], ('http://x/v1/chat/completions', dict(model='qwen', messages=[dict(role='user', content='ping')], max_tokens=1, stream=False)))
        with patch('theoffice.power.urlopen', side_effect=OSError(61, 'Connection refused')): self.assertFalse(serve_probe('http://x/v1', {}, 'qwen'))


class UnavailableRoom(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_a_503_holds_the_run_in_the_dark_instead_of_failing_it(self):
        model = Model(RuntimeError(STRATA))
        self.o = Office(self.tmp.name, llm=model); self.o.new_project('Game')
        served = [False, False, True]; models = []
        self.o.power = Power(probe=lambda url, headers: True, probe_every=.02, serve=lambda url, headers, m: models.append(m) or served.pop(0))
        t = self.o.create_task('Build it', owner='Linus', state='backlog'); t['state'] = 'ongoing'
        run = self.o._start(self.o.agents['Linus'], 'TASK: build it', 'task', t['id'])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (run['status'] in ('queued', 'running') or self.o.agents['Linus']['busy']): time.sleep(.005)
        self.assertEqual((run['status'], model.calls), ('completed', 2), run.get('error'))
        kinds = [e['kind'] for e in run['trace']]; self.assertIn('outage_wait', kinds); self.assertIn('outage_end', kinds)
        power_events = [e['text'] for e in self.o.events if e['kind'] == 'power']
        self.assertEqual([e[:9] for e in power_events], ['No power:', 'Power is ']); self.assertIn('answers but serves no model', power_events[0])
        self.assertEqual(served, []); self.assertEqual(set(models), {run['configuration']['model']})
        self.assertNotIn('orchestration_recovery', t)   # no recovery attempt spent on the outage


class TimeoutRoom(unittest.TestCase):
    """The inferencer's machine shut down while requests were in flight: they end in a read timeout, not a refused
    connection. The probe that follows finds no server, so the room goes dark and the run waits instead of failing."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_a_timeout_from_a_server_that_went_away_holds_the_run_in_the_dark(self):
        model = Model(RuntimeError('openai-compatible API error: timed out'))
        self.o = Office(self.tmp.name, llm=model); self.o.new_project('Game')
        probes = [False, False, True]
        self.o.power = Power(probe=lambda url, headers: probes.pop(0), probe_every=.02)
        t = self.o.create_task('Build it', owner='Linus', state='backlog'); t['state'] = 'ongoing'
        run = self.o._start(self.o.agents['Linus'], 'TASK: build it', 'task', t['id'])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and (run['status'] in ('queued', 'running') or self.o.agents['Linus']['busy']): time.sleep(.005)
        self.assertEqual((run['status'], model.calls), ('completed', 2), run.get('error'))
        self.assertEqual([e['text'][:9] for e in self.o.events if e['kind'] == 'power'], ['No power:', 'Power is '])
        self.assertNotIn('orchestration_recovery', t)
