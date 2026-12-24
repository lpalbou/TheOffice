"""Endpoint keys survive restarts without entering public or project state."""
import json
import os
import stat
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from theoffice.endpoint_credentials import FILENAME, load_keys
from theoffice.engine import Office, OfficeRooms


class EndpointCredentials(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.offices=[]

    def tearDown(self):
        for office in self.offices:
            office.pool.shutdown(wait=True)
            office.preview_sites.shutdown()
        self.tmp.cleanup()

    def load(self):
        office=Office(self.root,llm=object())
        self.offices.append(office)
        return office

    def test_restart_restores_keys_and_authenticates_each_endpoint(self):
        seen=[]
        class Provider(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.headers.get('Authorization'))
                data=json.dumps({'data':[{'id':'test-model'}]}).encode()
                self.send_response(200);self.end_headers();self.wfile.write(data)
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Provider)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            url=f'http://127.0.0.1:{server.server_port}/v1'
            office=self.load()
            a=office.save_endpoint({'name':'A','base_url':url,'api_key':'secret-a'})
            b=office.save_endpoint({'name':'B','base_url':url,'api_key':'secret-b'})
            restored=self.load()
            for endpoint,key in ((a,'secret-a'),(b,'secret-b')):
                restored.discover_models(endpoint['id'])
                self.assertEqual(seen[-1],'Bearer '+key)
                cfg={'endpoint_id':endpoint['id'],'base_url':url}
                self.assertEqual(restored.credential(cfg),key)
            self.assertEqual(stat.S_IMODE((self.root/FILENAME).stat().st_mode),0o600)
            public=json.dumps(restored.public_config())
            for key in ('secret-a','secret-b'):
                self.assertNotIn(key,public)
                self.assertNotIn(key,(self.root/'.settings.json').read_text())
        finally: server.shutdown();server.server_close()

    def test_rename_rotation_clear_and_url_binding_survive_restart(self):
        office=self.load()
        original='http://original.local/v1'
        endpoint=office.save_endpoint({'name':'A','base_url':original,'api_key':'first'})
        cfg={'endpoint_id':endpoint['id'],'base_url':original}
        office.save_endpoint({'id':endpoint['id'],'name':'Renamed'})
        self.assertEqual(self.load().credential(cfg),'first')
        office.save_endpoint({'id':endpoint['id'],'api_key':'rotated'})
        self.assertEqual(self.load().credential(cfg),'rotated')
        office.save_endpoint({'id':endpoint['id'],'base_url':'http://different.local/v1'})
        restored=self.load()
        self.assertEqual(restored.credential(dict(cfg,base_url='http://different.local/v1')),'')
        self.assertEqual(restored.credential(cfg),'rotated')
        office.save_endpoint({'id':endpoint['id'],'base_url':original,'api_key':''})
        self.assertEqual(self.load().credential(cfg),'')

    def test_credentials_are_shared_across_rooms_and_restored_before_loading_rooms(self):
        rooms=OfficeRooms(self.root,llm=object())
        try:
            first=rooms.create('First','',defer_kickoff=True)['id']
            endpoint=rooms.room(first).save_endpoint({'base_url':'http://shared.local/v1','api_key':'shared-secret'})
            second=rooms.create('Second','',defer_kickoff=True)['id']
            cfg={'endpoint_id':endpoint['id'],'base_url':endpoint['base_url']}
            self.assertEqual(rooms.room(second).credential(cfg),'shared-secret')
            rooms.room(second).configure(dict(endpoint_id=endpoint['id'],api_key='updated-secret'))
            self.assertEqual(rooms.room(first).credential(cfg),'updated-secret')
        finally: rooms.shutdown()
        restored=OfficeRooms(self.root,llm=object())
        try:
            for pid in (first,second):
                self.assertEqual(restored.room(pid).credential(cfg),'updated-secret')
                self.assertNotIn('updated-secret',json.dumps(restored.room(pid).snapshot()))
                self.assertNotIn('updated-secret',(self.root/pid/'.office.json').read_text())
        finally: restored.shutdown()

    def test_failed_storage_write_preserves_previous_key(self):
        office=self.load()
        endpoint=office.save_endpoint({'base_url':'http://provider.local/v1','api_key':'original'})
        cfg={'endpoint_id':endpoint['id'],'base_url':endpoint['base_url']}
        with patch('theoffice.endpoint_credentials.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):
                office.save_endpoint({'id':endpoint['id'],'api_key':'replacement'})
        self.assertEqual(office.credential(cfg),'original')
        self.assertEqual(self.load().credential(cfg),'original')
        self.assertEqual(list(self.root.glob('.endpoint-keys-*.tmp')),[])

    def test_initial_project_key_is_restored_without_entering_project_state(self):
        office=self.load()
        office.new_project('Initial key',model_config={'api_key':'initial-secret'})
        cfg=office.run_config()
        self.assertEqual(self.load().credential(cfg),'initial-secret')
        self.assertNotIn('initial-secret',(office.workspace/'.office.json').read_text())

    def test_invalid_store_reports_no_secret_content(self):
        (self.root/FILENAME).write_text('invalid secret contents')
        with self.assertRaisesRegex(ValueError,'credential store is invalid') as raised:
            load_keys(self.root)
        self.assertNotIn('secret contents',str(raised.exception))


if __name__=='__main__': unittest.main()
