"""Capture real provider payloads locally; never invoke an external model."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from theoffice.engine import Office


class ProviderControlsAdversarialTests(unittest.TestCase):
    def test_local_qwen_reasoning_off_is_an_actual_transport_control(self):
        captured = []
        class Capture(BaseHTTPRequestHandler):
            def do_POST(self):
                captured.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                body = json.dumps({'id': 'local-capture', 'object': 'chat.completion', 'created': 0,
                    'model': 'qwen/qwen3.8-27b', 'choices': [{'index': 0, 'message': {
                    'role': 'assistant', 'content': 'Ready'}, 'finish_reason': 'stop'}],
                    'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *args):
                pass
        server = HTTPServer(('127.0.0.1', 0), Capture)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as root:
                office = Office(root)
                try:
                    office.new_project('Actual off control')
                    office.configure(dict(base_url=f'http://127.0.0.1:{server.server_port}/v1',
                                          model='qwen/qwen3.8-27b', reasoning='off'))
                    client = office.client()
                    client.generate('Reply Ready', thinking=False)
                    self.assertIs(captured[0].get('chat_template_kwargs', {}).get('enable_thinking'), False)
                    self.assertNotIn('max_tokens', captured[0])
                    self.assertNotIn('max_completion_tokens', captured[0])
                    self.assertIsNone(client.client.timeout.read)
                    self.assertIsNone(client.client.timeout.connect)
                    self.assertFalse(any('/no_think' in str(m.get('content')) for m in captured[0]['messages']))
                    browser_tool = office.tools_for(office.agents['Riley'], {'kind': 'review'})['browser_test']
                    client.generate('Describe available browser actions', tools=[browser_tool], execute_tools=False, thinking=False)
                    advertised = captured[-1]['tools'][0]['function']['parameters']['properties']['actions']
                    self.assertEqual(advertised['type'], 'array')
                    self.assertEqual(advertised['items']['type'], 'object')
                    self.assertIn('action', advertised['items']['required'])
                    self.assertIn('assert', advertised['items']['properties']['action']['enum'])
                    info_tool = office.tools_for(office.agents['Theo'], {})['project_info']
                    client.generate('Describe saved evidence access', tools=[info_tool], execute_tools=False, thinking=False)
                    info = captured[-1]['tools'][0]['function']['parameters']
                    self.assertEqual(info['properties']['run_id']['type'], 'string')
                    self.assertEqual(info['properties']['trace_index']['type'], 'integer')
                    self.assertEqual(info['properties']['include_trace']['type'], 'boolean')
                    self.assertNotIn('run_id', info.get('required', []))
                    self.assertNotIn('trace_index', info.get('required', []))
                    self.assertNotIn('include_trace', info.get('required', []))
                    office.configure(dict(model='gpt-5.4'))
                    self.assertFalse(office.client()._supports_chat_template_kwargs)
                    office.configure(dict(base_url='https://public-provider.invalid/v1', model='qwen/qwen3.8-27b'))
                    self.assertFalse(office.client()._supports_chat_template_kwargs)
                finally:
                    office.pool.shutdown(wait=True)
        finally:
            server.shutdown()
            server.server_close()

