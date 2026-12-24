"""Reasoning is settable on local and self-hosted OpenAI-compatible servers (oMLX, Strata, LM Studio), whose
model ids are file names, and the chosen level reaches the wire."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from theoffice.engine import Office
from theoffice.reasoning_control import reasoning_choices, reasoning_kwargs


def test_file_style_names_resolve_to_their_family():
    for name in ('Jundot--Qwen3.8-27B-oQ4e-mtp', 'mlx-community--Qwen3.8-27B-4bit', 'qwen3.8-flash-next-iq3_s', 'qwen3.8-27b@iq4_xs'):
        assert reasoning_choices(name) == dict(reasoning_levels=['low', 'medium', 'xhigh', 'off'], reasoning_source='model'), name
    assert reasoning_choices('mlx-community--Qwen3.6-27B-4bit') == dict(reasoning_levels=['on', 'off'], reasoning_source='model')
    assert reasoning_choices('google/gemma-4-e4b')['reasoning_levels'] == ['on', 'off']


def test_unknown_names_offer_the_standard_levels_with_off_first():
    # off first: picking the model alone keeps sending nothing, as before; a level is an explicit choice.
    assert reasoning_choices('iq3_s') == dict(reasoning_levels=['off', 'low', 'medium', 'high'], reasoning_source='standard')


def test_families_known_not_to_reason_stay_unavailable_and_server_lists_win():
    assert reasoning_choices('AbstractFramework--kev-4b-mlx-4bit') == dict(reasoning_levels=[], reasoning_source='none')
    assert reasoning_choices('iq3_s', ['low', 'high']) == dict(reasoning_levels=['low', 'high', 'off'], reasoning_source='endpoint')
    assert 'off' not in reasoning_choices('gpt-5.6-luna')['reasoning_levels']   # its `none` already is off


def test_choice_to_generate_keywords():
    assert reasoning_kwargs('iq3_s', 'off') == dict(thinking=False)
    assert reasoning_kwargs('mlx-community--Qwen3.6-27B-4bit', 'on') == dict(thinking=True)
    assert reasoning_kwargs('Jundot--Qwen3.8-27B-oQ4e-mtp', 'low') == dict(thinking='low')
    assert reasoning_kwargs('iq3_s', 'high') == dict(reasoning_effort='high')


def test_office_accepts_levels_for_discovered_local_models(tmp_path):
    o = Office(tmp_path); o.new_project('Local')
    e = o.save_endpoint({'id': 'omlx', 'base_url': 'http://127.0.0.1:8100/v1'})
    entry = next(x for x in o.config['endpoints'] if x['id'] == e['id'])
    entry.update(models=['Jundot--Qwen3.8-27B-oQ4e-mtp', 'mlx-community--Qwen3.6-27B-4bit', 'iq3_s', 'AbstractFramework--kev-4b-mlx-4bit'])
    caps = o.public_config()['model_capabilities']['omlx']
    assert caps['Jundot--Qwen3.8-27B-oQ4e-mtp']['reasoning_levels'] == ['low', 'medium', 'xhigh', 'off']
    o.set_agent('Ada', endpoint_id='omlx', model='Jundot--Qwen3.8-27B-oQ4e-mtp', reasoning='xhigh')
    o.set_agent('Ada', endpoint_id='omlx', model='mlx-community--Qwen3.6-27B-4bit', reasoning='on')
    o.set_agent('Ada', endpoint_id='omlx', model='iq3_s', reasoning='high')
    assert o.run_config(o.agents['Ada'])['reasoning'] == 'high'
    with pytest.raises(ValueError): o.set_agent('Ada', endpoint_id='omlx', model='Jundot--Qwen3.8-27B-oQ4e-mtp', reasoning='high')
    with pytest.raises(ValueError): o.set_agent('Ada', endpoint_id='omlx', model='AbstractFramework--kev-4b-mlx-4bit', reasoning='low')
    o.pool.shutdown()


@pytest.fixture
def capture():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length']))); seen.append(body)
            out = json.dumps({'id': 'x', 'object': 'chat.completion', 'model': body['model'], 'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'ok'}, 'finish_reason': 'stop'}],
                              'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)

    server = HTTPServer(('127.0.0.1', 0), Handler); threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}/v1', seen
    server.shutdown()


@pytest.mark.parametrize('model,effort,field,value', [
    ('iq3_s', 'high', 'reasoning_effort', 'high'),
    ('Jundot--Qwen3.8-27B-oQ4e-mtp', 'low', 'chat_template_kwargs', {'enable_thinking': True, 'enableThinking': True, 'reasoning_effort': 'low'}),
    ('mlx-community--Qwen3.6-27B-4bit', 'on', 'chat_template_kwargs', {'enable_thinking': True, 'enableThinking': True}),
    ('google/gemma-4-e4b', 'off', 'chat_template_kwargs', {'enable_thinking': False, 'enableThinking': False}),
])
def test_the_choice_reaches_the_local_server(tmp_path, capture, model, effort, field, value):
    url, seen = capture
    o = Office(tmp_path)
    try:
        o.client(dict(base_url=url, endpoint_id='', model=model, reasoning=effort, turn_limit=5)).generate('hi', **reasoning_kwargs(model, effort))
        assert seen[-1].get(field) == value
    finally: o.pool.shutdown()
