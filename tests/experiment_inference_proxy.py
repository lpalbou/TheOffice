"""Temporary, credential-in-memory gateway for generated applications.

No request/response bodies or credentials are logged. Only chat completions are
supported. A failed/unknown-usage request holds the shared experiment gate.
"""
import json
import secrets
import threading
from time import monotonic
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Proxy:
    def __init__(self, base_url, credential, gate, observer=None, port=0, token=None, failure_observer=None):
        self.base_url, self.credential, self.gate = base_url.rstrip('/'), credential, gate
        self.observer = observer
        self.failure_observer = failure_observer
        self.token = token if token is not None else secrets.token_urlsafe(32)
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def send_json(self, status, body):
                raw = json.dumps(body).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)
            def observe_failure(self, stage, exc, streamed, status=None, received=0):
                if proxy.failure_observer is None: return
                kinds=('HTTPError','URLError','TimeoutError','BrokenPipeError','ConnectionResetError','JSONDecodeError','OSError','ValueError')
                name=type(exc).__name__ if type(exc).__name__ in kinds else 'other'
                item={'event':'proxy_failure','stage':stage,'error_type':name,'streamed':bool(streamed),
                      'upstream_http_status':status if type(status) is int and 100<=status<=599 else None,'response_bytes_received':received}
                try: proxy.failure_observer(item)
                except Exception: pass  # Instrumentation must not change accounting or the response.
            def do_POST(self):
                if self.path != '/v1/chat/completions' or self.headers.get('Authorization') != 'Bearer ' + proxy.token:
                    self.send_json(403, {'error':'forbidden'}); return
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    # Bound even worst-case byte-per-token prompts and leave room for
                    # provider message framing inside the gate's input reservation.
                    if not 0 < length <= proxy.gate.reserve_input // 2: raise ValueError()
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict) or body.get('model') != 'gpt-6-luna': raise ValueError()
                    if body.get('n', 1) != 1 or body.get('best_of', 1) != 1: raise ValueError()
                    if 'stream' in body and not isinstance(body['stream'], bool): raise ValueError()
                    if body.get('stream'):
                        options = body.get('stream_options') or {}
                        if not isinstance(options, dict): raise ValueError()
                        body['stream_options'] = dict(options, include_usage=True)
                    limits = [proxy.gate.reserve_output]
                    for key in ('max_tokens', 'max_completion_tokens', 'max_output_tokens'):
                        if key not in body: continue
                        value = body.pop(key)
                        if value is None: continue
                        if type(value) is not int or value <= 0: raise ValueError()
                        limits.append(value)
                    body['max_tokens'] = min(limits)
                except (ValueError, TypeError, json.JSONDecodeError):
                    self.send_json(400, {'error':'invalid request or model'}); return
                try:
                    while not proxy.gate.begin():
                        threading.Event().wait(.1)
                except Exception as exc:
                    self.observe_failure('reservation',exc,body.get('stream',False))
                    self.send_json(429, {'error':'experiment held'}); return
                settlement_attempted = False
                headers_sent = False
                stage='upstream_open'; received=0; status=None
                try:
                    request = urllib.request.Request(proxy.base_url + '/chat/completions', data=json.dumps(body).encode(),
                        headers={'Content-Type':'application/json', 'Authorization':'Bearer ' + proxy.credential}, method='POST')
                    with urllib.request.urlopen(request, timeout=120) as response:
                        status=getattr(response,'status',None)
                        content_type = response.headers.get('Content-Type', 'application/json')
                        if body.get('stream'):
                            # HTTP/1.0 close-delimited SSE: flush each available upstream
                            # chunk, without waiting for a token, line, or full response.
                            stage='downstream_headers'
                            self.send_response(200)
                            self.send_header('Content-Type', content_type)
                            self.send_header('Cache-Control', 'no-store')
                            self.send_header('Connection', 'close')
                            self.end_headers()
                            headers_sent = True
                            self.close_connection = True
                            chunks = []
                            size = 0
                            downstream_connected = True
                            # urllib's 120-second socket timeout is per read. Check
                            # an overall deadline too; an already-blocked read can
                            # extend it by at most one additional socket timeout.
                            stream_deadline = monotonic() + 120
                            while True:
                                stage='upstream_read'
                                if monotonic() >= stream_deadline:
                                    raise TimeoutError('stream deadline exceeded')
                                chunk = response.read1(65536)
                                if not chunk: break
                                size += len(chunk); received=size
                                if size > 20_000_000: raise ValueError('response too large')
                                chunks.append(chunk)
                                if downstream_connected:
                                    stage='downstream_write'
                                    try:
                                        self.wfile.write(chunk)
                                        self.wfile.flush()
                                    except (BrokenPipeError, ConnectionResetError) as exc:
                                        # The client may quit after displaying the answer,
                                        # before the provider sends its final usage event.
                                        # Continue the bounded upstream read for accounting.
                                        self.observe_failure(stage,exc,True,status,received)
                                        downstream_connected = False
                            data = b''.join(chunks)
                        else:
                            stage='upstream_read'
                            data = response.read(20_000_001); received=len(data)
                    stage='response_parse'
                    if len(data) > 20_000_000: raise ValueError('response too large')
                    usage = None
                    if body.get('stream'):
                        done = False
                        for line in data.splitlines():
                            if not line.startswith(b'data:'): continue
                            payload = line[5:].strip()
                            if payload == b'[DONE]':
                                done = True
                                continue
                            obj = json.loads(payload)
                            if isinstance(obj, dict) and obj.get('usage'): usage = obj['usage']
                        if not done:
                            stage='incomplete_stream'
                            raise ValueError('incomplete event stream')
                    else:
                        usage = json.loads(data).get('usage')
                    if proxy.observer is not None:
                        stage='observer'
                        proxy.observer(body, data, bool(body.get('stream')))
                    # A failed settlement must not try to settle the same ticket
                    # twice. The gate owns conservative unknown-usage accounting.
                    settlement_attempted = True
                    stage='settlement'
                    proxy.gate.finish(usage, source='application')
                    if usage is None: self.observe_failure('missing_usage',ValueError(),body.get('stream',False),status,received)
                    if not headers_sent:
                        stage='downstream_write'
                        self.send_response(200); self.send_header('Content-Type', content_type)
                        self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
                except Exception as exc:
                    if isinstance(exc,urllib.error.HTTPError): status=exc.code
                    self.observe_failure(stage,exc,body.get('stream',False),status,received)
                    if not settlement_attempted:
                        settlement_attempted = True
                        proxy.gate.finish(None, failed=True, source='application')
                    # Never append a JSON error to an already-started SSE stream.
                    # Closing it exposes an incomplete stream to the consumer.
                    self.close_connection = True
                    if not headers_sent:
                        try: self.send_json(502, {'error':'upstream request failed; experiment held'})
                        except (BrokenPipeError, ConnectionResetError, OSError): pass
            def do_GET(self): self.send_json(403, {'error':'forbidden'})

        self.server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
    @property
    def url(self): return 'http://127.0.0.1:%d/v1' % self.server.server_port
    def close(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
