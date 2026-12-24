"""Previews run with their own origin; nothing they do may hijack or lock out the office."""
import sys
import tempfile
import threading
import unittest
from functools import partial
from pathlib import Path
from urllib.request import Request, urlopen
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.server import Handler, OfficeHTTPServer, HERE
from theoffice.engine import OfficeRooms


class OfficeIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = OfficeRooms(self.tmp.name)
        self.manager.create('Isolated')
        handler = type('IsolatedHandler', (Handler,), {'manager': self.manager})
        self.server = OfficeHTTPServer(('127.0.0.1', 0), partial(handler, directory=str(HERE)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.manager.shutdown(); self.tmp.cleanup()

    def test_office_refuses_to_be_framed(self):
        for path in ('/', '/api/state', '/static/app.js'):
            with self.subTest(path=path), urlopen(self.base + path, timeout=5) as r:
                self.assertEqual(r.headers['X-Frame-Options'], 'DENY')
                self.assertIn("frame-ancestors 'none'", r.headers['Content-Security-Policy'])

    def test_a_full_cookie_jar_from_previews_cannot_lock_out_the_office(self):
        # Cookies are per host, not per port: a preview on 127.0.0.1 can fill the jar the
        # browser then sends to the office (Chrome keeps ~180 cookies x 4 KB per host).
        jar = '; '.join(f'c{i}=' + 'x' * 4000 for i in range(180))
        for path in ('/', '/api/state'):
            with self.subTest(path=path), urlopen(Request(self.base + path, headers={'Cookie': jar}), timeout=5) as r:
                self.assertEqual(r.status, 200)


if __name__ == '__main__':
    unittest.main()
