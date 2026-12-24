"""Cancelled browser responses are quiet; unrelated server failures stay visible."""
import socket
import struct
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

from theoffice.server import Handler, OfficeHTTPServer


class BrowserDisconnects(unittest.TestCase):
    def test_only_expected_disconnect_errors_are_suppressed(self):
        handler=object.__new__(Handler)
        for error in (BrokenPipeError(),ConnectionResetError()):
            with patch.object(SimpleHTTPRequestHandler,'handle',side_effect=error):
                handler.handle()
            self.assertTrue(handler.close_connection)
        with patch.object(SimpleHTTPRequestHandler,'handle',side_effect=ValueError('bug')):
            with self.assertRaisesRegex(ValueError,'bug'):
                handler.handle()

    def test_cancelled_static_transfer_does_not_break_subsequent_requests(self):
        started=threading.Event();release=threading.Event();done=threading.Event();disconnected=threading.Event()
        errors=[]
        class TestHandler(Handler):
            office=None
            manager=None
            def handle(self):
                try: super().handle()
                finally: done.set()
            def copyfile(self,source,output):
                started.set();release.wait(3)
                try: return super().copyfile(source,output)
                except (BrokenPipeError,ConnectionResetError):
                    disconnected.set()
                    raise
        class TestServer(OfficeHTTPServer):
            def handle_error(self,*args): errors.append(args)
        with tempfile.TemporaryDirectory() as tmp:
            static=Path(tmp)/'static';static.mkdir()
            (static/'large.bin').write_bytes(b'x'*2_000_000)
            (static/'small.txt').write_text('still serving')
            server=TestServer(('127.0.0.1',0),partial(TestHandler,directory=tmp))
            threading.Thread(target=server.serve_forever,daemon=True).start()
            client=socket.create_connection(server.server_address)
            try:
                client.sendall(b'GET /static/large.bin HTTP/1.0\r\nHost: localhost\r\n\r\n')
                self.assertTrue(started.wait(2))
                client.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
                client.close();release.set()
                self.assertTrue(done.wait(3))
                self.assertTrue(disconnected.is_set())
                self.assertEqual(errors,[])
                with urlopen(f'http://127.0.0.1:{server.server_port}/static/small.txt',timeout=3) as response:
                    self.assertEqual(response.read(),b'still serving')
            finally:
                client.close();release.set();server.shutdown();server.server_close()


if __name__=='__main__': unittest.main()
