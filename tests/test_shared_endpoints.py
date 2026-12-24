"""Shared connection edits stay independent of every room's lifecycle."""
import copy
import json
import tempfile
import threading
import unittest
from functools import partial
from types import SimpleNamespace
from urllib.request import Request, urlopen

from theoffice.engine import OfficeRooms
from theoffice.server import Handler, HERE, OfficeHTTPServer


class SharedEndpoints(unittest.TestCase):
    def test_http_pool_edits_while_rooms_work_and_after_pause(self):
        entered=threading.Event()
        release=threading.Event()

        class Model:
            def generate(self, *args, **kwargs):
                entered.set()
                release.wait(10)
                return SimpleNamespace(content='Done.',tool_calls=[],finish_reason='stop',metadata={})

        with tempfile.TemporaryDirectory() as tmp:
            rooms=OfficeRooms(tmp,llm=Model())
            previous=Handler.manager
            server=None
            try:
                first=rooms.create('First','one',defer_kickoff=True)['id']
                a=rooms.room(first)
                run=a.start_chat('Theo','Work')
                self.assertTrue(entered.wait(2))
                first_config=copy.deepcopy(a.project['model_config'])
                Handler.manager=rooms
                server=OfficeHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(HERE)))
                threading.Thread(target=server.serve_forever,daemon=True).start()
                def save(data):
                    request=Request(f'http://127.0.0.1:{server.server_port}/api/endpoint',
                                    data=json.dumps(data).encode(),headers={'Content-Type':'application/json'})
                    with urlopen(request,timeout=3) as response:
                        body=json.load(response)
                    self.assertTrue(body['ok'],body)
                    return body['result']
                added=save({'name':'Shared provider','base_url':'http://provider.local/v1'})
                self.assertTrue(a.agents['Theo']['busy'])
                self.assertEqual(a.runs[run]['status'],'running')
                second=rooms.create('Second','two',defer_kickoff=True)['id']
                b=rooms.room(second)
                self.assertIn(added['id'],[e['id'] for e in b.public_config()['endpoints']])
                second_config=copy.deepcopy(b.project['model_config'])
                rooms.select(first)
                edited=save({'id':added['id'],'name':'Renamed shared provider'})
                self.assertEqual(edited['name'],'Renamed shared provider')
                self.assertEqual(next(e for e in b.public_config()['endpoints'] if e['id']==added['id'])['name'],edited['name'])
                a.pause_project()
                another=save({'name':'Another provider','base_url':'http://another.local/v1'})
                self.assertTrue(a.paused())
                self.assertIn(another['id'],[e['id'] for e in b.public_config()['endpoints']])
                self.assertEqual(a.project['model_config'],first_config)
                self.assertEqual(b.project['model_config'],second_config)
                saved=json.loads((rooms.root/'.settings.json').read_text())
                self.assertIn(another['id'],[e['id'] for e in saved['endpoints']])
            finally:
                release.set()
                if server:
                    server.shutdown()
                    server.server_close()
                Handler.manager=previous
                rooms.shutdown()


if __name__=='__main__':
    unittest.main()
