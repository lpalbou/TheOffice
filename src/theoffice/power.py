"""Power: is the model service there at all?

A room goes dark when the AI inferencers its team uses cannot be reached: not when
a request is slow, times out once, is rate-limited or rejected, but when the
connection itself fails and a probe of the endpoint confirms it. While an endpoint
is down, runs that need it wait for the power to come back instead of failing (no
recovery attempt is spent on an outage), the office probes the endpoint on a short
interval, and the customer can ask for a probe now or pick another endpoint.
"""
import json
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PROBE_EVERY = 20          # seconds between probes while an endpoint is down
PROBE_TIMEOUT = 4         # seconds a probe waits for the server to answer
SERVE_PROBE_TIMEOUT = 15  # seconds a one-token request may take to come back from a model that serves again
# Connection-level failures: the server did not answer at all. Apart from a server that says it cannot serve
# (UNAVAILABLE below), anything the server answered (a 4xx/5xx, a slow generation, a refused tool) is not an outage.
OUTAGE_NEEDLES = ('network is unreachable', 'host is down', 'connection refused', 'no route to host', 'name or service not known',
                  'nodename nor servname', 'temporary failure in name resolution', 'failed to establish a new connection',
                  'max retries exceeded', 'connection reset by peer', 'connection aborted', 'cannot connect to host',
                  'connecterror', 'connection error', 'errno 51', 'errno 61', 'errno 111', 'errno 113', 'errno 8', 'errno -2')


# The server answered, but says no model serves behind it: 503 Service Unavailable, as a routing proxy (Strata) answers
# in front of a stopped inferencer. Its model listing and health check can still answer, so the connection probe cannot
# see the outage: only a request to the model itself says when it serves again. A 502 is not this: gateways (AIRelays)
# answer 502 for an upstream's ordinary refusals, such as a tool it did not define.
UNAVAILABLE = re.compile(r'\b(?:error|status|http)[^\d\n]{0,12}\(?503\b|\bservice unavailable\b', re.I)


def is_unavailable_error(error):
    """True when the server answered that it cannot serve a model now (HTTP 503)."""
    return bool(UNAVAILABLE.search(str(error or '')))


BROWNOUT = re.compile(r'request \((\d+) tokens\) exceeds the available context size \((\d+) tokens\)')
OWN_CHECK = re.compile(r'estimated input (\d+) (?:tokens )?exceeds the (\d+)-token input budget')
WINDOW_MIN = 32768        # a loaded window below this cannot hold one of the team's turns plus its output reserve
BUDGET_MIN = WINDOW_MIN - 16384


def is_brownout_error(error):
    """(needed, available) when the server answered that its loaded context window is smaller than the request
    (LM Studio's exceed_context_size_error), else None. The office's own capacity check is not this: that one never sent anything."""
    m = BROWNOUT.search(str(error or ''))
    return (int(m.group(1)), int(m.group(2))) if m else None


def is_small_window_error(error):
    """(needed, budget) when the office's own capacity check refused a request because the configured input
    budget is tiny — the server was loaded with a window below WINDOW_MIN — else None. A run that outgrew a
    normal budget is not this."""
    m = OWN_CHECK.search(str(error or ''))
    if not m: return None
    needed, budget = int(m.group(1)), int(m.group(2))
    return (needed, budget) if budget < BUDGET_MIN else None


def is_power_error(error):
    return (is_outage_error(error) or is_unavailable_error(error) or is_brownout_error(error) is not None
            or is_small_window_error(error) is not None)


def lmstudio_capacity(base_url, headers, timeout=PROBE_TIMEOUT):
    """The loaded context window of the server's loaded model(s) from LM Studio's native listing, or None when
    the server has no such listing (another OpenAI-compatible server)."""
    url = base_url.rstrip('/')
    if not url.endswith('/v1'): return None
    try:
        with urlopen(Request(url[:-3] + '/api/v1/models', headers=headers), timeout=timeout) as r: data = json.load(r)
    except (HTTPError, URLError, OSError, ValueError):
        return None
    sizes = [x.get('config', {}).get('context_length') for m in data.get('models', []) if isinstance(m, dict) for x in (m.get('loaded_instances') or [])]
    sizes = [x for x in sizes if isinstance(x, int) and x > 0]
    return max(sizes) if sizes else None


def is_outage_error(error):
    """True for an error that says the server could not be reached (never for a slow or rejected request)."""
    text = str(error or '').lower()
    if 'timed out' in text or 'timeout' in text: return 'connect' in text   # a connect timeout is no answer; a read timeout is a slow answer
    return any(n in text for n in OUTAGE_NEEDLES)


def is_timeout_error(error):
    """True for a request that got no answer in time. Ambiguous: a slow server, or one that went away while the request
    was in flight (the inferencer stopped, its machine shut down). A probe tells which."""
    text = str(error or '').lower()
    return ('timed out' in text or 'timeout' in text) and not is_outage_error(text)


def http_probe(base_url, headers, timeout=PROBE_TIMEOUT):
    """True when the server answers at all (any HTTP status), False when the connection fails."""
    try:
        with urlopen(Request(base_url.rstrip('/') + '/models', headers=headers), timeout=timeout): return True
    except HTTPError:
        return True          # the server is there: it answered, even to say no
    except (URLError, OSError, ValueError):
        return False


def serve_probe(base_url, headers, model, timeout=SERVE_PROBE_TIMEOUT):
    """True when the model serves a one-token chat request; False while the server says it cannot (503), the
    connection fails, or no answer comes in time. Another refusal (400, 401, 502…) means the model service is there."""
    body = json.dumps(dict(model=model, messages=[dict(role='user', content='ping')], max_tokens=1, stream=False)).encode()
    request = Request(base_url.rstrip('/') + '/chat/completions', data=body, headers={**headers, 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=timeout): return True
    except HTTPError as e:
        return e.code != 503
    except (URLError, OSError, ValueError):
        return False


class Power:
    """Endpoint reachability shared by every room of the office."""

    def __init__(self, probe=http_probe, probe_every=PROBE_EVERY, capacity=lmstudio_capacity, serve=serve_probe):
        self.probe_fn, self.probe_every, self.capacity_fn, self.serve_fn = probe, probe_every, capacity, serve
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self.endpoints = {}   # base_url -> dict(status, name, since, error, probed_at, restored_at)

    def _now(self):
        return time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime())

    def is_down(self, base_url):
        with self._lock: return self.endpoints.get(base_url, {}).get('status') in ('down', 'low')

    def record(self, base_url):
        with self._lock: return dict(self.endpoints.get(base_url, {}))

    def probe(self, base_url, name='', headers=None, manual=False):
        """Probe now; returns True when the endpoint is up. Transitions are recorded and waiters woken.
        A low-power endpoint (context window too small) is up again when its loaded window covers the need;
        a server that cannot report its window is retried only on a manual probe (the Restart button).
        An endpoint that said it cannot serve is probed with a one-token request to its model; the runs waiting on it
        share one such probe per interval rather than each sending its own."""
        with self._lock:
            rec = self.endpoints.get(base_url, {})
            model = rec.get('model') if rec.get('status') == 'down' and rec.get('unavailable') else None
            if model and not manual and time.monotonic() - rec.get('served_at', -1e9) < self.probe_every / 2: return False
            if model: rec['served_at'] = time.monotonic()
        up = bool(self.serve_fn(base_url, dict(headers or {}), model) if model else self.probe_fn(base_url, dict(headers or {})))
        with self._lock:
            rec = self.endpoints.setdefault(base_url, dict(status='up', name=name or base_url, since=None, error='', probed_at=None, restored_at=None))
            if name: rec['name'] = name
            rec['probed_at'] = self._now(); low = rec['status'] == 'low'
        if up and low:
            window = self.capacity_fn(base_url, dict(headers or {}))
            with self._lock:
                rec = self.endpoints[base_url]
                if window: rec['context_tokens'] = window
                up = bool(window and window >= rec.get('needed_tokens', 0)) or (window is None and manual)
        with self._lock:
            rec = self.endpoints[base_url]
            if up and rec['status'] in ('down', 'low'):
                rec.update(status='up', restored_at=rec['probed_at']); rec.pop('unavailable', None); self._cond.notify_all()
            elif not up and rec['status'] == 'up':
                rec.update(status='down', since=rec['probed_at'])
            return up

    def report_failure(self, base_url, name, error, headers=None, model=None):
        """A run's request failed. True when the run must wait for power: an outage (connection failure confirmed
        by a probe, or the server saying it cannot serve `model`) or a brownout (the server answered that its loaded
        context window is smaller than the request)."""
        brownout = is_brownout_error(error)
        if brownout:
            needed, available = brownout
            return self.report_low(base_url, name, needed, available, error)
        if is_unavailable_error(error):
            # The server itself says so: no probe is needed to confirm it (and its listing would answer anyway).
            with self._lock:
                rec = self.endpoints.setdefault(base_url, dict(status='up', name=name or base_url, since=None, error='', probed_at=None, restored_at=None))
                if rec['status'] != 'down': rec.update(status='down', since=self._now(), probed_at=self._now(), served_at=time.monotonic())
                rec.update(name=name or rec['name'], error=str(error)[:300], unavailable=True, model=model or rec.get('model'))
            return True
        # A connection failure is confirmed by a probe; so is a timeout, which is an outage only when the server no longer
        # answers at all (a slow answer from a server that is there stays an ordinary failure).
        if not (is_outage_error(error) or is_timeout_error(error)): return False
        with self._lock:
            rec = self.endpoints.get(base_url)
            if rec and rec['status'] == 'down': rec['error'] = str(error)[:300]; return True
        up = self.probe(base_url, name, headers)
        if not up:
            with self._lock: self.endpoints[base_url]['error'] = str(error)[:300]
        return not up

    def report_low(self, base_url, name, needed, available, error=''):
        """The server's loaded context window (`available`) is smaller than a request (`needed`): low power."""
        with self._lock:
            rec = self.endpoints.setdefault(base_url, dict(status='up', name=name or base_url, since=None, error='', probed_at=None, restored_at=None))
            if rec['status'] != 'low': rec.update(status='low', since=self._now())
            rec.update(name=name or rec['name'], error=str(error)[:300], context_tokens=available, needed_tokens=max(rec.get('needed_tokens', 0), needed))
        return True

    def wait(self, base_url, name='', headers=None, should_stop=lambda: False, on_probe=None):
        """Block until the endpoint answers again, probing every `probe_every` seconds. Raises
        InterruptedError when `should_stop()` says the run was stopped. Returns the seconds waited."""
        started = time.monotonic()
        while self.is_down(base_url):
            if should_stop(): raise InterruptedError('Stopped while the model service was unreachable.')
            with self._cond: self._cond.wait(self.probe_every)
            if should_stop(): raise InterruptedError('Stopped while the model service was unreachable.')
            if self.is_down(base_url):
                up = self.probe(base_url, name, headers)
                if on_probe: on_probe(up)
        return time.monotonic() - started

    def next_probe_in(self, base_url):
        rec = self.record(base_url)
        if rec.get('status') not in ('down', 'low') or not rec.get('probed_at'): return None
        probed = time.mktime(time.strptime(rec['probed_at'][:19], '%Y-%m-%dT%H:%M:%S')) - time.timezone
        return max(0, int(self.probe_every - (time.time() - probed)))

    def status(self, endpoints):
        """The power state for a room: `endpoints` is [(base_url, name, [agent names])]. Dark when any is down."""
        down = [(url, name, agents) for url, name, agents in endpoints if self.is_down(url)]
        if not down: return dict(dark=False, kind=None, since=None, reason='', endpoint=None, affected=[], probed_at=None, next_probe_in=None, context_tokens=None, needed_tokens=None)
        url, name, agents = down[0]; rec = self.record(url)
        if rec.get('status') == 'low':
            reason = (f'The model service at {url} ({name}) answers, but its loaded context window is {rec.get("context_tokens", 0):,} tokens '
                      f'and the team\'s requests need about {rec.get("needed_tokens", 0):,} (input plus the output reserve). Reload the model with a larger context window, or pick another endpoint.')
        elif rec.get('unavailable'): reason = f'The model service at {url} ({name}) answers but serves no model: {rec.get("error") or "unavailable"}.'
        else: reason = f'The model service at {url} ({name}) cannot be reached: {rec.get("error") or "no answer"}.'
        return dict(dark=True, kind='brownout' if rec.get('status') == 'low' else 'outage', since=rec.get('since'), endpoint=dict(name=name, base_url=url),
                    affected=sorted(set(agents)), reason=reason, probed_at=rec.get('probed_at'), next_probe_in=self.next_probe_in(url),
                    context_tokens=rec.get('context_tokens'), needed_tokens=rec.get('needed_tokens'))
