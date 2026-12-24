"""Durable per-project inference token reservations, independent of context limits.

A reservation is charged before a request starts. Settlement replaces it with
provider-reported usage; absent/invalid usage or an abandoned request retains
its full reservation. The caller must use defensible request bounds and enforce
its output cap on the provider. This is not a dollar, daily or endpoint budget.

The JSONL ledger contains only limits, numeric counters, timestamps and random
call IDs. Every mutation is serialized across threads and processes and fsynced.
"""
import contextlib
import fcntl
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


class BudgetExhausted(Exception):
    """The request cannot reserve its bounds; park the run before inference."""


class BudgetUsageUnknown(BudgetExhausted):
    """A completed request lacked usage; explicit acknowledgement is required."""


class BudgetLedgerError(Exception):
    """The durable ledger cannot be trusted; fail closed."""


_REGISTRY_LOCK = threading.Lock()
_LOCKS = {}
_INSTANCES = {}


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _get(value, field):
    return value.get(field) if isinstance(value, dict) else getattr(value, field, None)


def _first(value, *names):
    for name in names:
        n = _count(_get(value, name))
        if n is not None: return n
    return None


def _usage(usage):
    """None for missing/invalid fields; zero is valid. Cache is never a discount."""
    inp = _first(usage, 'input_tokens', 'prompt_tokens')
    out = _first(usage, 'output_tokens', 'completion_tokens')
    cached = _first(usage, 'cached_input_tokens', 'cache_read_input_tokens', 'cached_tokens')
    if cached is None:
        details = _get(usage, 'input_tokens_details') or _get(usage, 'prompt_tokens_details')
        cached = _first(details, 'cached_tokens', 'cache_read_tokens')
    cache_write = _first(usage, 'cache_creation_input_tokens', 'cache_write_input_tokens')
    return inp, out, cached, cache_write



def _metadata(values):
    if values is None: return {}
    if not isinstance(values, dict) or not set(values) <= {'run_id','endpoint','endpoint_id','model','purpose','task_id'}:
        raise ValueError('Invalid reservation metadata fields')
    clean = {}
    for key, value in values.items():
        if value is None: continue
        if key == 'task_id':
            if type(value) is not int or value < 0: raise ValueError('Invalid task identifier')
        elif not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,128}', value) or '://' in value:
            raise ValueError('Metadata must contain identifiers, never URLs or free text')
        clean[key] = value
    return clean

def _now():
    return datetime.now(timezone.utc).isoformat()


class ProjectTokenBudget:
    """One durable budget per workspace. Instances of the same path share a lock."""
    def __init__(self, workspace):
        self.workspace = Path(workspace).resolve()
        self.directory = self.workspace / '.inference-spend'
        self.ledger = self.directory / 'ledger.jsonl'
        self.lock_file = self.directory / 'ledger.lock'
        with _REGISTRY_LOCK:
            self._lock = _LOCKS.setdefault(str(self.ledger), threading.RLock())

    @classmethod
    def for_project(cls, workspace):
        key = str(Path(workspace).resolve())
        with _REGISTRY_LOCK:
            instance = _INSTANCES.get(key)
        if instance is None:
            candidate = cls(key)
            with _REGISTRY_LOCK:
                instance = _INSTANCES.setdefault(key, candidate)
        return instance

    @contextlib.contextmanager
    def _locked(self):
        with self._lock:
            self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            fd = os.open(self.lock_file, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)

    def _read(self):
        if not self.ledger.exists(): return []
        try:
            with self.ledger.open('rb') as f:
                records = []
                for line in f:
                    if not line.endswith(b'\n'): raise ValueError('partial ledger record')
                    record = json.loads(line)
                    if not isinstance(record, dict): raise ValueError('ledger record is not an object')
                    records.append(record)
                return records
        except (OSError, ValueError, UnicodeError) as exc:
            raise BudgetLedgerError('Inference spend ledger is unreadable or incomplete') from exc

    def _append(self, record):
        data = (json.dumps(record, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')
        fd = os.open(self.ledger, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            view = memoryview(data)
            while view:
                n = os.write(fd, view)
                if n <= 0: raise OSError('short ledger write')
                view = view[n:]
            os.fsync(fd)
        finally: os.close(fd)
        # Persist creation of the ledger directory entry as well as its contents.
        directory_fd = os.open(self.directory, os.O_RDONLY)
        try: os.fsync(directory_fd)
        finally: os.close(directory_fd)

    @staticmethod
    def _state(records):
        limits = {'input_tokens':None, 'output_tokens':None}
        calls = {}
        usage_hold = False
        overrun_hold = False
        for r in records:
            kind = r.get('kind')
            if kind == 'limit':
                for key in limits:
                    value = r.get(key)
                    if value is not None and _count(value) is None: raise BudgetLedgerError('Invalid budget limit record')
                    limits[key] = value
            elif kind == 'reserve':
                cid = r.get('call_id')
                if not isinstance(cid, str) or cid in calls or any(_count(r.get(k)) is None for k in limits):
                    raise BudgetLedgerError('Invalid reservation record')
                calls[cid] = {'reserved_input_tokens':r['input_tokens'], 'reserved_output_tokens':r['output_tokens'], 'settled':False}
            elif kind == 'settle':
                cid = r.get('call_id'); call = calls.get(cid)
                if not call or call['settled'] or any(_count(r.get(k)) is None for k in limits):
                    raise BudgetLedgerError('Invalid settlement record')
                if r.get('input_usage_known') is not True or r.get('output_usage_known') is not True: usage_hold = True
                if r['input_tokens'] > call['reserved_input_tokens'] or r['output_tokens'] > call['reserved_output_tokens']: overrun_hold = True
                call.update(settled=True, input_tokens=r['input_tokens'], output_tokens=r['output_tokens'],
                            input_usage_known=r.get('input_usage_known') is True, output_usage_known=r.get('output_usage_known') is True,
                            cached_input_tokens=r.get('cached_input_tokens'), cache_write_input_tokens=r.get('cache_write_input_tokens'))
            elif kind == 'acknowledge_unknown_usage': usage_hold = False
            elif kind == 'acknowledge_provider_overrun': overrun_hold = False
            else: raise BudgetLedgerError('Unknown inference spend ledger record')
        used = {'input_tokens':0, 'output_tokens':0}; reserved = {'input_tokens':0, 'output_tokens':0}
        cached = 0; cache_write = 0; missing = 0
        for call in calls.values():
            if call['settled']:
                for k in used: used[k] += call[k]
                cached += _count(call.get('cached_input_tokens')) or 0
                cache_write += _count(call.get('cache_write_input_tokens')) or 0
                if not call['input_usage_known'] or not call['output_usage_known']: missing += 1
            else:
                for k in reserved: reserved[k] += call['reserved_'+k]
        return dict(limits=limits, charged=used, outstanding=reserved, calls=calls, cached_input_tokens=cached, cache_write_input_tokens=cache_write, missing_usage_calls=missing, usage_hold=usage_hold, overrun_hold=overrun_hold)

    def set_limit(self, *, input_tokens, output_tokens):
        """Set both cumulative limits; None is unlimited and zero disallows spend."""
        for value in (input_tokens, output_tokens):
            if value is not None and _count(value) is None: raise ValueError('Limits must be nonnegative integers or None')
        with self._locked():
            self._state(self._read())
            self._append(dict(kind='limit', time=_now(), input_tokens=input_tokens, output_tokens=output_tokens))
        return self.snapshot()

    def snapshot(self):
        with self._locked(): state = self._state(self._read())
        remaining = {k:None if state['limits'][k] is None else max(0, state['limits'][k]-state['charged'][k]-state['outstanding'][k]) for k in state['limits']}
        hold = 'unknown_usage' if state['usage_hold'] else ('provider_exceeded_reservation' if state['overrun_hold'] else ('budget_exhausted' if any(v == 0 for v in remaining.values()) else None))
        return {k:v for k,v in state.items() if k not in ('calls','usage_hold','overrun_hold')} | {'reserved':dict(state['outstanding']), 'remaining':remaining, 'hold_reason':hold, 'outstanding_calls':sum(not x['settled'] for x in state['calls'].values())}

    def acknowledge_unknown_usage(self):
        """Release the unknown-usage hold without changing any charged tokens."""
        with self._locked():
            self._state(self._read())
            self._append(dict(kind='acknowledge_unknown_usage', time=_now()))
        return self.snapshot()

    def acknowledge_provider_overrun(self):
        """Release a provider-overrun hold without changing any charged tokens."""
        with self._locked():
            self._state(self._read())
            self._append(dict(kind='acknowledge_provider_overrun', time=_now()))
        return self.snapshot()

    def reserve(self, *, input_tokens, output_tokens, metadata=None):
        """Atomically reserve bounds before inference. Returns a context-managed ticket."""
        if any(_count(n) is None or n == 0 for n in (input_tokens, output_tokens)):
            raise ValueError('Reservations must be positive integers')
        safe_metadata = _metadata(metadata)
        with self._locked():
            state = self._state(self._read())
            if state['usage_hold']: raise BudgetUsageUnknown('A previous request had unknown provider usage; explicit acknowledgement is required')
            if state['overrun_hold']: raise BudgetExhausted('A provider exceeded a reservation; explicit acknowledgement is required')
            for key, amount in (('input_tokens',input_tokens), ('output_tokens',output_tokens)):
                limit = state['limits'][key]
                if limit is not None and state['charged'][key] + state['outstanding'][key] + amount > limit:
                    raise BudgetExhausted('Project inference token allowance cannot reserve the next request')
            cid = uuid.uuid4().hex
            self._append(dict(kind='reserve', time=_now(), call_id=cid, input_tokens=input_tokens, output_tokens=output_tokens, metadata=safe_metadata))
        return Reservation(self, cid)

    def _settle(self, call_id, usage):
        with self._locked():
            state = self._state(self._read()); call = state['calls'].get(call_id)
            if not call or call['settled']: raise BudgetLedgerError('Reservation is missing or already settled')
            inp, out, cached, cache_write = _usage(usage)
            self._append(dict(kind='settle', time=_now(), call_id=call_id,
                              input_tokens=call['reserved_input_tokens'] if inp is None else inp,
                              output_tokens=call['reserved_output_tokens'] if out is None else out,
                              input_usage_known=inp is not None, output_usage_known=out is not None,
                              reservation_exceeded=(inp is not None and inp > call['reserved_input_tokens']) or (out is not None and out > call['reserved_output_tokens']),
                              cached_input_tokens=cached, cache_write_input_tokens=cache_write))


class Reservation:
    def __init__(self, budget, call_id): self.budget, self.call_id, self.done = budget, call_id, False
    def __enter__(self): return self
    def settle(self, usage):
        if self.done: raise BudgetLedgerError('Reservation is already settled')
        self.budget._settle(self.call_id, usage); self.done = True
    def __exit__(self, exc_type, exc, tb):
        if not self.done: self.settle(None)
        return False
