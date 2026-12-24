import json
import urllib.error
import urllib.request

from experiment_inference_proxy import Proxy


class Gate:
    reserve_input = 1024
    reserve_output = 64
    def begin(self): raise AssertionError('invalid request reached the gate')


def test_proxy_rejects_oversized_prompt_before_inference():
    proxy=Proxy('http://127.0.0.1:1/v1','secret',Gate())
    try:
        body=json.dumps({'model':'gpt-6-luna','messages':[{'role':'user','content':'x'*1024}]}).encode()
        request=urllib.request.Request(proxy.url+'/chat/completions',data=body,headers={'Authorization':'Bearer '+proxy.token},method='POST')
        try:
            urllib.request.urlopen(request,timeout=2)
            assert False, 'oversized request was accepted'
        except urllib.error.HTTPError as exc:
            assert exc.code==400
    finally: proxy.close()


def test_proxy_rejects_multiple_completions_before_inference():
    proxy=Proxy('http://127.0.0.1:1/v1','secret',Gate())
    try:
        body=json.dumps({'model':'gpt-6-luna','n':2,'messages':[]}).encode()
        request=urllib.request.Request(proxy.url+'/chat/completions',data=body,headers={'Authorization':'Bearer '+proxy.token},method='POST')
        try:
            urllib.request.urlopen(request,timeout=2)
            assert False, 'multiple completions were accepted'
        except urllib.error.HTTPError as exc:
            assert exc.code==400
    finally: proxy.close()


import socket
import struct
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import experiment_inference_proxy


class RecordingGate:
    reserve_input=200_000
    reserve_output=256
    def __init__(self):
        self.begins=0;self.finished=[];self.settled=threading.Event()
    def begin(self):self.begins+=1;return True
    def finish(self,usage,failed=False,source='application'):
        self.finished.append((usage,failed,source));self.settled.set()


@contextmanager
def upstream(callback):
    received=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            try:callback(self)
            except (BrokenPipeError,ConnectionResetError):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield 'http://127.0.0.1:%d/v1'%server.server_port,received
    finally:server.shutdown();server.server_close();thread.join()


def call(proxy,**extra):
    body=json.dumps(dict(model='gpt-6-luna',messages=[],**extra)).encode()
    return urllib.request.Request(proxy.url+'/chat/completions',data=body,
        headers={'Authorization':'Bearer '+proxy.token,'Content-Type':'application/json'},method='POST')


def json_response(handler):
    body=json.dumps({'choices':[{'message':{'content':'OK'}}],
                     'usage':{'prompt_tokens':10,'completion_tokens':2}}).encode()
    handler.send_response(200);handler.send_header('Content-Length',str(len(body)))
    handler.end_headers();handler.wfile.write(body)


def test_stream_first_delta_reaches_client_before_upstream_completion_and_settles_once():
    release=threading.Event();first_sent=threading.Event()
    first=b'data: {"choices":[{"delta":{"content":"first"}}]}\n\n'
    tail=b'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":2}}\n\ndata: [DONE]\n\n'
    def serve(handler):
        handler.send_response(200);handler.send_header('Content-Type','text/event-stream');handler.end_headers()
        handler.wfile.write(first);handler.wfile.flush();first_sent.set()
        assert release.wait(3)
        handler.wfile.write(tail);handler.wfile.flush()
    gate=RecordingGate();observations=[]
    with upstream(serve) as (url,received):
        proxy=Proxy(url,'upstream-secret',gate,observer=lambda *args:observations.append(args))
        try:
            with urllib.request.urlopen(call(proxy,stream=True,max_completion_tokens=12),timeout=2) as response:
                assert first_sent.wait(1)
                assert response.readline()==first.splitlines(keepends=True)[0]
                assert not gate.finished and not observations
                release.set()
                data=first.splitlines(keepends=True)[0]+response.read()
                assert data==first+tail
            assert gate.settled.wait(1)
            assert gate.begins==1 and len(gate.finished)==1
            assert gate.finished[0]==({'prompt_tokens':10,'completion_tokens':2},False,'application')
            assert observations[0][1:]==(first+tail,True)
            assert received[0]['max_tokens']==12
            assert received[0]['stream_options']['include_usage'] is True
        finally:release.set();proxy.close()


@pytest.mark.parametrize('requested,expected', [({'max_tokens':7},7),({'max_completion_tokens':9},9),
    ({'max_output_tokens':11},11),({'max_tokens':5000},256),({'max_tokens':12,'max_completion_tokens':6},6),
    ({'max_tokens':None},256),({},256)])
def test_output_limit_honors_smaller_request_and_bounds_larger_one(requested,expected):
    gate=RecordingGate()
    with upstream(json_response) as (url,received):
        proxy=Proxy(url,'secret',gate)
        try:
            with urllib.request.urlopen(call(proxy,**requested),timeout=2) as response:json.load(response)
            assert received[0]['max_tokens']==expected
            assert 'max_completion_tokens' not in received[0] and 'max_output_tokens' not in received[0]
            assert gate.finished==[({'prompt_tokens':10,'completion_tokens':2},False,'application')]
        finally:proxy.close()


def test_truncated_stream_is_charged_unknown_and_does_not_append_json_error():
    first=b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
    def serve(handler):
        handler.send_response(200);handler.send_header('Content-Type','text/event-stream');handler.end_headers()
        handler.wfile.write(first)
    gate=RecordingGate();observed=[];failures=[]
    with upstream(serve) as (url,_):
        proxy=Proxy(url,'secret',gate,observer=lambda *args:observed.append(args),failure_observer=failures.append)
        try:
            with urllib.request.urlopen(call(proxy,stream=True),timeout=2) as response:assert response.read()==first
            assert gate.settled.wait(1)
            assert gate.finished==[(None,True,'application')] and not observed
            assert failures[0]['stage']=='incomplete_stream' and failures[0]['upstream_http_status']==200
        finally:proxy.close()


def test_trickling_stream_hits_total_deadline_and_settles_unknown_once(monkeypatch):
    ticks=iter([0, 0, 121])
    monkeypatch.setattr(experiment_inference_proxy,'monotonic',lambda: next(ticks))
    first=b'data: {"choices":[]}\n\n'
    def serve(handler):
        handler.send_response(200);handler.send_header('Content-Type','text/event-stream');handler.end_headers()
        handler.wfile.write(first);handler.wfile.flush()
    gate=RecordingGate();failures=[]
    with upstream(serve) as (url,_):
        proxy=Proxy(url,'secret',gate,failure_observer=failures.append)
        try:
            with urllib.request.urlopen(call(proxy,stream=True),timeout=2) as response:
                assert response.read()==first
            assert gate.settled.wait(1)
            assert gate.finished==[(None,True,'application')]
            assert failures[0]['stage']=='upstream_read' and failures[0]['error_type']=='TimeoutError'
        finally:proxy.close()


@pytest.mark.parametrize('complete',[True,False])
def test_stream_disconnect_drains_and_settles_final_usage_once(complete):
    release=threading.Event();failures=[]
    def serve(handler):
        handler.send_response(200);handler.send_header('Content-Type','text/event-stream');handler.end_headers()
        handler.wfile.write(b'data: {"choices":[]}\n\n');handler.wfile.flush()
        release.wait(3)
        handler.wfile.write(b'data: {"padding":"'+b'x'*500000+b'"}\n\n');handler.wfile.flush()
        if complete:
            handler.wfile.write(b'data: {"usage":{"prompt_tokens":10,"completion_tokens":2}}\n\ndata: [DONE]\n\n');handler.wfile.flush()
    gate=RecordingGate()
    with upstream(serve) as (url,_):
        proxy=Proxy(url,'secret',gate,failure_observer=failures.append)
        sock=None
        try:
            sock=socket.create_connection(proxy.server.server_address,timeout=2)
            body=json.dumps({'model':'gpt-6-luna','messages':[],'stream':True}).encode()
            headers=('POST /v1/chat/completions HTTP/1.0\r\nAuthorization: Bearer '+proxy.token+
                     '\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body))+'\r\n\r\n').encode()
            sock.sendall(headers+body)
            response=b''
            while b'data:' not in response:response+=sock.recv(4096)
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0));sock.close();sock=None
            release.set()
            assert gate.settled.wait(3)
            assert gate.finished==[({'prompt_tokens':10,'completion_tokens':2},False,'application') if complete else (None,True,'application')]
            assert failures[0]['stage']=='downstream_write'
            if not complete: assert failures[1]['stage']=='incomplete_stream'
        finally:
            if sock:sock.close()
            release.set();proxy.close()


def test_valid_stream_without_usage_passes_unknown_usage_to_gate_once():
    data=b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
    def serve(handler):
        handler.send_response(200);handler.send_header('Content-Type','text/event-stream');handler.end_headers()
        handler.wfile.write(data)
    gate=RecordingGate()
    with upstream(serve) as (url,_):
        proxy=Proxy(url,'secret',gate)
        try:
            with urllib.request.urlopen(call(proxy,stream=True),timeout=2) as response:assert response.read()==data
            assert gate.settled.wait(1) and gate.finished==[(None,False,'application')]
        finally:proxy.close()


def test_upstream_http_failure_records_only_safe_status_and_stage():
    def serve(handler):
        handler.send_response(429);handler.end_headers();handler.wfile.write(b'private upstream detail')
    gate=RecordingGate();failures=[]
    with upstream(serve) as (url,_):
        proxy=Proxy(url,'upstream-secret',gate,failure_observer=failures.append)
        try:
            with pytest.raises(urllib.error.HTTPError):urllib.request.urlopen(call(proxy),timeout=2)
            assert gate.settled.wait(1) and gate.finished==[(None,True,'application')]
            assert failures[0]['stage']=='upstream_open' and failures[0]['upstream_http_status']==429
            assert failures[0]['error_type']=='HTTPError'
            assert 'private upstream detail' not in json.dumps(failures) and 'upstream-secret' not in json.dumps(failures)
        finally:proxy.close()


def test_upstream_transport_failure_is_distinct_from_http_error():
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
    gate=RecordingGate();failures=[];proxy=Proxy('http://127.0.0.1:%d/v1'%port,'secret',gate,failure_observer=failures.append)
    try:
        with pytest.raises(urllib.error.HTTPError):urllib.request.urlopen(call(proxy),timeout=2)
        assert gate.settled.wait(1) and failures[0]['stage']=='upstream_open'
        assert failures[0]['error_type']=='URLError' and failures[0]['upstream_http_status'] is None
        assert gate.finished==[(None,True,'application')]
    finally:proxy.close()
