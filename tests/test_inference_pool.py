"""A local server's context window is shared by its parallel slots; the office schedules it instead of letting runs fail."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.inference_pool import SharedContext, Pools
from theoffice.model_context import native_capacities, context_config
from theoffice.collaboration_policy import prune_repeated_failures


class Pool(unittest.TestCase):
    def test_an_oversized_request_is_rejected_even_when_alone(self):
        pool = SharedContext(1000, 4)
        with self.assertRaisesRegex(ValueError,'shared context budget'):
            with pool.reserve(5000):pass
        with pool.reserve(1000) as waited:self.assertFalse(waited)

    def test_the_sum_of_concurrent_requests_stays_inside_the_window(self):
        pool = SharedContext(1000, 4); order = []; waits = []
        with pool.reserve(700, label='Riley'):
            def second():
                with pool.reserve(400, label='Linus', on_wait=lambda holders: waits.append(holders), poll=.01) as waited:
                    order.append(('Linus', waited))
            t = threading.Thread(target=second); t.start(); time.sleep(.05)
            self.assertEqual(order, [])            # 700 + 400 > 1000: Linus waits
            order.append(('Riley', 'done'))
        t.join(1)
        self.assertEqual(order, [('Riley', 'done'), ('Linus', True)])
        self.assertEqual(waits, [[dict(label='Riley', tokens=700)]])

    def test_slots_bound_concurrency_even_when_tokens_fit(self):
        pool = SharedContext(10000, 1)
        with pool.reserve(10):
            self.assertFalse(pool._fits(10))
        self.assertTrue(pool._fits(10))

    def test_a_request_that_asks_for_the_server_alone_waits_for_the_others_and_nothing_starts_beside_it(self):
        # A local server short of memory rejects a long request while another long one is in it, and answers it once that one has finished.
        pool = SharedContext(0, 2); order = []
        first = pool.reserve(0, label='Linus'); first.__enter__()
        def retry():
            with pool.reserve(0, label='Ada', alone=True, poll=.01) as waited:
                order.append(('Ada alone', waited)); time.sleep(.1); order.append(('Ada done', len(pool._held)))
        def third():
            with pool.reserve(0, label='Riley', poll=.01): order.append(('Riley', len(pool._held)))
        a = threading.Thread(target=retry); a.start(); time.sleep(.05)
        self.assertEqual(order, [], 'a slot is free, and the retry still waits: it wants the server to itself')
        b = threading.Thread(target=third); b.start(); time.sleep(.05)
        self.assertEqual(order, [], 'the one behind it waits its turn')
        first.__exit__(None, None, None); a.join(2); b.join(2)
        self.assertEqual(order, [('Ada alone', True), ('Ada done', 1), ('Riley', 1)], 'nothing ran beside it, and the next starts when it has finished')
        with pool.reserve(0), pool.reserve(0): self.assertEqual(len(pool._held), 2)       # afterwards two run together again

    def test_a_request_refused_while_alone_continues_with_a_smaller_context(self):
        from theoffice.context_budget import Budgets
        from theoffice.engine import MEMORY_INFERRED
        with tempfile.TemporaryDirectory() as tmp:
            budgets = Budgets(tmp); cfg = dict(base_url='http://127.0.0.1:8008/v1', model='local', input_context_tokens=243616, response_headroom_tokens=16384)
            self.assertIsNone(budgets.reject(cfg, RuntimeError('returned an empty completion'), 190000), 'an empty answer by itself is not a capacity error')
            smaller = budgets.reject(cfg, RuntimeError(MEMORY_INFERRED + 'returned an empty completion'), 190000)
            self.assertEqual(smaller['input_context_tokens'], 95000); self.assertEqual(budgets.learned(cfg)['reason'], 'Memory pressure')

    def test_two_long_calls_never_run_together_on_an_endpoint_with_a_limit_on_their_combined_input(self):
        # Two calls of 190k and 105k tokens were in a local server at once: its memory went over its limit and it advanced 32 tokens every few minutes.
        pools = Pools(); cfg = dict(endpoint_id='local', base_url='http://127.0.0.1:8008/v1', server_slots=2, server_tokens=243616)
        pools.configure_endpoint(cfg); server = pools.server_for_config(cfg); order = []
        self.assertEqual((server.capacity, server.slots), (243616, 2))
        with server.reserve(190000, label='Ada'):
            def second(tokens, name):
                with server.reserve(tokens, label=name, poll=.01) as waited: order.append((name, waited))
            long = threading.Thread(target=second, args=(105000, 'Linus')); long.start(); time.sleep(.05)
            self.assertEqual(order, [], '190k + 105k is over the limit: the second waits')
            self.assertEqual(pools.endpoint_state(cfg), dict(active=1, queued=1, limit=2, token_limit=243616, tokens=190000))
        long.join(1); self.assertEqual(order, [('Linus', True)])
        with server.reserve(100000), server.reserve(100000) as waited: self.assertFalse(waited, 'two calls that fit run together')
        pools.configure_endpoint(dict(cfg, server_tokens=None)); self.assertEqual(pools.server_for_config(dict(cfg, server_tokens=None)).capacity, 0, 'null: the size is left to the endpoint')
        with self.assertRaisesRegex(ValueError, 'positive number of tokens'): pools.configure_endpoint(dict(cfg, server_tokens=0))

    def test_a_stopped_run_stops_waiting(self):
        pool = SharedContext(100, 2)
        with pool.reserve(100):
            with self.assertRaises(InterruptedError):
                with pool.reserve(10, should_stop=lambda: True, poll=.01): pass

    def test_need_adds_the_estimate_margin_and_the_output_reserve(self):
        self.assertEqual(SharedContext(1, 1).need(1000, 500), 1500)

    def test_pools_exist_only_for_servers_that_report_parallel_slots(self):
        pools = Pools()
        self.assertIsNone(pools.for_config(dict(base_url='u', model='m', context_tokens=100)))
        pool = pools.for_config(dict(base_url='u', model='m', context_tokens=100, shared_slots=4))
        self.assertIs(pool, pools.for_config(dict(base_url='u', model='m', context_tokens=100, shared_slots=4)))
        self.assertIs(pool, pools.for_config(dict(base_url='u', model='m', context_tokens=200, shared_slots=4)))
        self.assertEqual(pool.capacity,200)
        first=pools.server_for_config(dict(base_url='http://host:8100/v1',model='a'))
        self.assertIs(first,pools.server_for_config(dict(base_url='http://host:8100/v1',model='b')))
        with first.reserve(0):self.assertTrue(first._fits(0))  # unspecified: endpoint manages concurrency


class Discovery(unittest.TestCase):
    def test_parallel_slots_come_from_the_loaded_instance(self):
        native = dict(models=[dict(type='llm', key='qwen', max_context_length=262144,
                                   loaded_instances=[dict(id='qwen', config=dict(context_length=118016, parallel=4))])])
        caps = native_capacities(native, {'qwen'})
        self.assertEqual(caps['qwen'], dict(tokens=118016, source='loaded instance', parallel=4))
        cfg = context_config(dict(model_context_capacities=caps), 'qwen')
        self.assertEqual((cfg['context_tokens'], cfg['shared_slots']), (118016, 4))
        self.assertNotIn('shared_slots', context_config(dict(model_context_capacities={'qwen': dict(tokens=1, source='model maximum')}), 'qwen'))


class Pruning(unittest.TestCase):
    def turn(self, i, key):
        return [{'role': 'assistant', 'content': f'Running clean assertions, batch {i}.', 'tool_calls': [{'id': f'c{i}', 'type': 'function', 'function': {'name': 'browser_test', 'arguments': '{"actions":[{"action":"assert","' + key + '":"x"}]}'}}]},
                {'role': 'tool', 'name': 'browser_test', 'tool_call_id': f'c{i}', 'content': f'ERROR: assert requires expected (you sent {key}: rename it to expected)' if key != 'expected' else '{"passed":true}'}]

    def test_only_the_latest_copy_of_a_repeated_failure_stays(self):
        history = [{'role': 'user', 'content': 'QA this'}] + self.turn(1, 'expected_value_is') + self.turn(2, 'expected_value_is') + self.turn(3, 'expected_value_is')
        self.assertEqual(prune_repeated_failures(history), 2)
        self.assertEqual([m.get('tool_call_id') or m['role'] for m in history], ['user', 'assistant', 'c3'])

    def test_different_errors_and_successes_are_kept(self):
        history = self.turn(1, 'expected_value_is') + self.turn(2, 'expected') + self.turn(3, 'expected_is')
        self.assertEqual(prune_repeated_failures(history), 0)
        self.assertEqual(len(history), 6)


class Scheduling(unittest.TestCase):
    """Two owner runs on a pooled server: the second waits for the first instead of failing."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        test = self
        class Slow:
            def generate(self, *args, **kwargs):
                time.sleep(.3); return SimpleNamespace(content='', tool_calls=[dict(name='report_progress',arguments=dict(status='ready',summary='Task completed.',next_step='Review the task.'),call_id='ready')], finish_reason='stop', metadata={})
        self.o = Office(self.tmp.name, llm=Slow()); self.o.new_project('Game')
        endpoint = next(e for e in self.o.config['endpoints'] if e['id'] == self.o.effective_config()['endpoint_id'])
        endpoint['model_context_capacities'] = {self.o.effective_config()['model']: dict(tokens=40000, source='loaded instance', parallel=4)}

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_the_second_run_waits_for_room(self):
        tasks = [self.o.create_task(f'Part {i}', owner=owner, state='backlog') for i, owner in enumerate(('Linus', 'Mara'))]
        with self.o.lock:   # dispatch happens under the office lock, as the board does it
            runs = [self.o._start(self.o.agents[t['owner']], 'TASK: build it', 'task', t['id']) for t in tasks]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and any(r['status'] in ('queued', 'running') for r in runs): time.sleep(.01)
        self.assertEqual([r['status'] for r in runs], ['completed', 'completed'], [r.get('error') for r in runs])
        waits = [e for r in runs for e in r['trace'] if e['kind'] == 'capacity_wait']
        self.assertEqual(len(waits), 1); self.assertIn('held by', waits[0]['text'])


if __name__ == '__main__':
    unittest.main()
