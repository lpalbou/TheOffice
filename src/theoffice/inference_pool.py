"""Independent endpoint concurrency queues and reported model context reservations.

Endpoint limits come from the owner's configuration; unset delegates concurrency
management to the provider. Reported shared model windows remain separate limits.
Reservations coordinate Office's own calls, not unrelated endpoint clients.
"""
import math
import threading
import time
from contextlib import contextmanager

ESTIMATE_MARGIN = 1.0   # request_metrics already uses a conservative two characters per token


class SharedContext:
    """Token reservations against one server's context window, at most `slots` at a time."""

    def __init__(self, capacity, slots):
        self.capacity, self.slots = int(capacity), None if slots is None else max(1, int(slots))
        self._cond = threading.Condition()
        self._waiting = []
        self._held = {}   # reservation id -> (tokens, label)
        self._alone = None   # the reservation that holds the server by itself, if any

    def need(self, estimated_input, headroom):
        """Tokens one request should reserve: its input with a margin, plus its output reserve."""
        return math.ceil(estimated_input * ESTIMATE_MARGIN) + int(headroom or 0)

    def _fits(self, tokens, alone=False):
        if alone or self._alone is not None: return not self._held   # a request that asked for the server alone starts when nothing else runs, and nothing starts beside it
        return (self.slots is None or len(self._held) < self.slots) and (not self.capacity or sum(t for t, _ in self._held.values()) + tokens <= self.capacity)

    def holders(self):
        with self._cond: return [dict(label=label, tokens=tokens) for tokens, label in self._held.values()]

    @contextmanager
    def reserve(self, tokens, label='', should_stop=lambda: False, on_wait=None, poll=0.5, alone=False):
        """Hold `tokens` of the window for the duration of the block, waiting while others hold too much.
        `on_wait(holders)` is called once when the request has to wait; `should_stop()` ends the wait early.
        With `alone` the request waits until nothing else is held and nothing else starts while it runs: a server
        that had no memory for it beside the others gets it by itself."""
        if self.capacity and tokens > self.capacity:
            raise ValueError("Request reservation exceeds the shared context budget; continue with indexed history.")
        key = object(); waited = False
        with self._cond: self._waiting.append(key)
        try:
            while True:
                notify = None
                with self._cond:
                    if should_stop(): raise InterruptedError('Stopped while waiting for inference capacity.')
                    if self.capacity and tokens>self.capacity:raise ValueError('Request reservation exceeds the shared context budget; continue with indexed history.')
                    if self._waiting[0] is key and self._fits(tokens, alone):
                        self._held[key] = (tokens, label)
                        if alone: self._alone = key
                        break
                    if not waited:
                        waited = True
                        notify = [dict(label=l, tokens=t) for t, l in self._held.values()]
                    else:
                        self._cond.wait(poll)
                # The callback may take the room lock. Never retain the pool
                # lock here: saving a limit takes room -> pool in that order.
                if notify is not None and on_wait: on_wait(notify)
        finally:
            with self._cond:
                self._waiting.remove(key);self._cond.notify_all()
        try:
            yield waited
        finally:
            with self._cond:
                self._held.pop(key, None)
                if self._alone is key: self._alone = None
                self._cond.notify_all()


class Pools:
    """Independent endpoint call limits plus reported per-model context reservations."""

    def __init__(self):
        self._lock = threading.Lock(); self._pools = {}; self._servers = {}; self._limits = {}; self._budgets = {}

    @staticmethod
    def endpoint_key(cfg):
        if cfg.get('endpoint_id'): return ('endpoint',cfg['endpoint_id'])
        # Legacy runs without an id still share by complete endpoint URL, not
        # merely host/port: gateways can expose different routes on one server.
        return ('url',str(cfg.get('base_url') or '').rstrip('/'))

    def configure_endpoint(self,cfg):
        key=self.endpoint_key(cfg);slots=cfg.get('server_slots')
        if slots is not None and (type(slots) is not int or slots<1): raise ValueError('Simultaneous model calls must be a positive integer or null for endpoint-managed concurrency.')
        # The combined input of the calls an endpoint has at one time (server_tokens): a local server keeps every call's context in
        # memory, and two long ones together stalled it. None leaves the size to the endpoint.
        budget=cfg.get('server_tokens')
        if budget is not None and (type(budget) is not int or budget<1): raise ValueError('The combined input of simultaneous model calls must be a positive number of tokens, or null for no limit.')
        with self._lock:
            self._limits[key]=slots; self._budgets[key]=budget
            pool=self._servers.get(key)
            if pool:
                with pool._cond:
                    pool.slots=slots;pool.capacity=int(budget or 0);pool._cond.notify_all()

    def server_for_config(self, cfg):
        key=self.endpoint_key(cfg)
        with self._lock:
            slots=self._limits.get(key,cfg.get('server_slots')); budget=int(self._budgets.get(key,cfg.get('server_tokens')) or 0)
            if key not in self._servers:self._servers[key]=SharedContext(budget,slots)
            pool=self._servers[key]
            with pool._cond:
                pool.slots=slots;pool.capacity=budget;pool._cond.notify_all()
            return pool

    def endpoint_state(self,cfg):
        key=self.endpoint_key(cfg)
        with self._lock:
            pool=self._servers.get(key)
            budget=self._budgets.get(key,cfg.get('server_tokens'))
            if pool is None:return dict(active=0,queued=0,limit=self._limits.get(key,cfg.get('server_slots')),**(dict(token_limit=budget,tokens=0) if budget else {}))
            # The token figures are given only for an endpoint that has a limit on them.
            with pool._cond:return dict(active=len(pool._held),queued=len(pool._waiting),limit=pool.slots,**(dict(token_limit=pool.capacity,tokens=sum(t for t,_ in pool._held.values())) if pool.capacity else {}))

    def for_config(self, cfg):
        slots, capacity = cfg.get('shared_slots'), cfg.get('context_tokens')
        if not slots or not capacity: return None
        key = (cfg.get('base_url'), cfg.get('model'))
        with self._lock:
            pool = self._pools.get(key)
            if pool is None or (pool.capacity, pool.slots) != (int(capacity), int(slots)):

                if pool is None: pool = self._pools[key] = SharedContext(capacity, slots)
                else:
                    with pool._cond:
                        pool.capacity, pool.slots = int(capacity), int(slots);pool._cond.notify_all()
            return pool
